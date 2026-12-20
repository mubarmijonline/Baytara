"""The bar on a video's thumbnail: where the viewer stopped, which is where it resumes."""
from datetime import datetime, timedelta, timezone

import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.api.v1.video import _resume_position_seconds
from app.config import BaseConfig
from app.extensions import db
from app.models import Lesson, User, VideoPlaybackSession

START = datetime(2026, 12, 17, tzinfo=timezone.utc)


@pytest.fixture
def env(tmp_path):
    config = type("ProgressConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'p.sqlite'}", "TESTING": True})
    app = create_app(config)
    with app.app_context():
        db.create_all()
        me, other = (User(name=n, email=f"{n}@example.test", role="student") for n in ("me", "other"))
        video = Lesson(title="v", access_type="free", status="published", vdocipher_video_id="x")
        db.session.add_all([me, other, video])
        db.session.commit()
        client, minute = app.test_client(), iter(range(1000))

        def watched(position, duration=600, status="paused", user=me, covered=0):
            db.session.add(VideoPlaybackSession(
                public_id=f"s{next(minute)}", user_id=user.id, video_id=video.id, status=status,
                current_position_seconds=position, duration_seconds=duration,
                completion_percent=covered, last_event_at=START + timedelta(minutes=next(minute))))
            db.session.commit()

        def bar(user=me):
            token = create_access_token(identity=str(user.id))
            r = client.get("/api/v1/video/progress", headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 200
            return r.get_json()["progress"].get(str(video.id))

        yield watched, bar, other, lambda: _resume_position_seconds(me, video), client
        db.session.remove()


def test_it_shows_where_the_viewer_stopped_and_resumes_there(env):
    watched, bar, _, resume, _ = env
    assert bar() is None
    watched(150)
    assert (bar(), resume()) == (25, 150)
    watched(300)
    assert (bar(), resume()) == (50, 300)


def test_the_latest_viewing_counts_not_the_furthest(env):
    watched, bar, *_ = env
    watched(500)
    watched(60)
    assert bar() == 10


@pytest.mark.parametrize("position,status", [(600, "completed"), (597, "paused"), (400, "completed")])
def test_a_finished_video_is_full(env, position, status):
    watched, bar, *_ = env
    watched(position, status=status, covered=95)
    assert bar() == 100


def test_a_few_seconds_still_show_and_near_the_end_is_not_full(env):
    watched, bar, *_ = env
    watched(2)
    assert bar() == 1
    watched(594)
    assert bar() == 99


def test_opening_without_playing_or_being_refused_changes_nothing(env):
    watched, bar, *_ = env
    watched(300)
    watched(0)
    watched(500, status="denied")
    watched(500, duration=None)
    assert bar() == 50


def test_it_is_each_viewers_own(env):
    watched, bar, other, _, client = env
    watched(300)
    assert bar(other) is None
    assert client.get("/api/v1/video/progress").status_code == 401
