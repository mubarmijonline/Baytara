"""A lecture watched anywhere counts as finished (milestone 53).

The app never told the server a lecture was finished, so a course studied on a phone stayed
at 0% and its exam never opened. The server now decides from the playback events.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.api.v1 import video as video_api
from app.config import BaseConfig
from app.extensions import db
from app.models import (Category, Certificate, Course, CourseVideo, Enrollment, Lesson, User,
                        UserDevice, VideoPlaybackSession)
from app.security import hash_password
from app.services.lesson_completion import backfill


@pytest.fixture
def app(tmp_path):
    app = create_app(type("C", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'done.sqlite'}", "TESTING": True}))
    with app.app_context():
        db.create_all()
        user = User(name="S", email="s@example.test", phone="+201000000009",
                    password_hash=hash_password("secret12"), role="student")
        cat = Category(name="C", slug="c-done")
        db.session.add_all([user, cat])
        db.session.flush()
        course = Course(title="Course", slug="course-done", category_id=cat.id, instructor_id=user.id,
                        access_type="free", status="published", has_certificate=True)
        lessons = [Lesson(title=f"L{i}", status="published", access_type="free",
                          category_id=cat.id, vdocipher_video_id=f"v{i}") for i in range(2)]
        db.session.add_all([course, *lessons])
        db.session.flush()
        db.session.add_all([CourseVideo(course_id=course.id, video_id=x.id, position=i)
                            for i, x in enumerate(lessons)])
        db.session.add_all([Enrollment(user_id=user.id, course_id=course.id, status="active"),
                            UserDevice(user_id=user.id, device_id="phone")])
        db.session.commit()
        app.config["IDS"] = (user.id, course.id, [x.id for x in lessons])
        yield app
        db.session.remove()


def session(app, lesson=0, minutes_ago=30, **kw):
    user_id, course_id, lessons = app.config["IDS"]
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    row = VideoPlaybackSession(
        public_id=str(uuid.uuid4()), user_id=user_id, course_id=course_id, video_id=lessons[lesson],
        video_title="v", device_id="phone", status="playing", started_at=when, first_played_at=when,
        last_event_at=when, duration_seconds=100, **kw)
    db.session.add(row)
    db.session.commit()
    return row.public_id


def send(app, public_id, kind, position, covered):
    client = app.test_client()
    token = client.post("/api/v1/auth/login", json={
        "email": "s@example.test", "password": "secret12", "device_id": "phone"}).get_json()["access_token"]
    return client.post(f"/api/v1/video/playback-sessions/{public_id}/events",
                       headers={"Authorization": f"Bearer {token}", "X-Baytara-Device-ID": "phone",
                                "User-Agent": "BaytaraApp/1"},
                       json={"event_id": str(uuid.uuid4()), "type": kind, "position_seconds": position,
                             "watched_seconds": covered, "covered_seconds": covered, "duration_seconds": 100})


def completed(app):
    db.session.expire_all()
    return Enrollment.query.one().completion()[1]


def test_watching_to_the_end_in_the_app_finishes_the_lecture(app):
    assert send(app, session(app), "ended", 100, 97).status_code == 200
    assert completed(app) == 1


def test_a_lecture_seen_in_two_sittings_counts(app):
    session(app, minutes_ago=300, covered_seconds=50, max_position_seconds=50)
    send(app, session(app), "pause", 95, 45)
    assert completed(app) == 1


def test_skipping_to_the_end_does_not_count(app):
    send(app, session(app), "ended", 100, 4)
    assert completed(app) == 0


def test_the_last_lecture_earns_the_certificate(app):
    send(app, session(app, 0), "ended", 100, 100)
    assert Certificate.query.count() == 0
    send(app, session(app, 1), "ended", 100, 100)
    assert Enrollment.query.one().completion() == (100, 2, 2)
    assert Certificate.query.count() == 1


def test_an_expired_course_is_left_alone(app):
    Enrollment.query.one().expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.session.commit()
    send(app, session(app), "ended", 100, 100)
    assert completed(app) == 0


def test_lectures_watched_before_this_are_counted_once(app):
    session(app, covered_seconds=98, max_position_seconds=100)
    assert backfill() == 1
    db.session.commit()
    assert completed(app) == 1
    assert backfill() == 0


def test_the_shape_of_a_video_is_asked_once_and_forgotten_with_the_video(app, monkeypatch):
    asked = []

    class Provider:
        def aspect_ratio(self, video_id):
            asked.append(video_id)
            return None if video_id == "v1" else 0.5625

    monkeypatch.setattr(video_api, "provider", Provider())
    monkeypatch.setattr(video_api, "_ASPECT_RETRY", {})
    first, second = (db.session.get(Lesson, i) for i in app.config["IDS"][2])
    assert [video_api._video_aspect(first) for _ in range(2)] == [0.5625, 0.5625]
    # Unknown is not asked again at once: it would slow every play by the timeout.
    assert [video_api._video_aspect(second) for _ in range(2)] == [None, None]
    assert asked == ["v0", "v1"]
    first.vdocipher_video_id = "another"
    assert first.video_aspect is None
