"""The iOS app's catalogue: free content plus what the viewer owns, and nothing else.

App Store Guideline 3.1.3(a). A paid course the account does not own must not appear in any
list, count, facet or page the app can reach, and everything an owner bought must.
"""
from datetime import datetime, timedelta, timezone

import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.config import BaseConfig
from app.extensions import db
from app.models import Category, Course, CourseVideo, Enrollment, Lesson, User, VideoEntitlement
from app.security import hash_password

PAST = datetime.now(timezone.utc) - timedelta(days=1)
FUTURE = datetime.now(timezone.utc) + timedelta(days=30)


def _user(name, role="student", vet=True):
    return User(name=name, email=f"{name}@example.test", role=role, is_baytarian=vet,
                password_hash=hash_password("secret12"))


@pytest.fixture
def env(tmp_path):
    config = type("ReaderConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'reader.sqlite'}", "TESTING": True})
    app = create_app(config)
    with app.app_context():
        db.create_all()
        teacher = _user("teacher", role="instructor")
        users = {n: _user(n) for n in ("owner", "stranger", "lapsed", "cancelled")}
        cat = Category(name="Cattle", slug="cattle")
        db.session.add_all([teacher, cat, *users.values()])
        db.session.flush()

        def course(slug, access, price=0):
            c = Course(title=slug, slug=slug, access_type=access, price=price,
                       instructor_id=teacher.id, category_id=cat.id, status="published")
            db.session.add(c)
            return c

        def video(title, access, price=0, **kw):
            v = Lesson(title=title, access_type=access, price=price, status="published",
                       category_id=cat.id, vdocipher_video_id=f"v-{title}", **kw)
            db.session.add(v)
            return v

        free, bought, other = (course("free", "free"), course("bought", "baytarian", 990),
                               course("other", "baytarian", 590))
        db.session.flush()
        videos = {
            "free-clip": video("free-clip", "free"),
            "in-bought": video("in-bought", "baytarian", 990, course_id=bought.id),
            "assigned": video("assigned", "baytarian", 990),
            "single": video("single", "baytarian", 100),
            "other-paid": video("other-paid", "baytarian", 590, course_id=other.id),
        }
        db.session.flush()
        db.session.add_all([
            CourseVideo(course_id=bought.id, video_id=videos["assigned"].id),
            Enrollment(user_id=users["owner"].id, course_id=bought.id, source="purchase",
                       expires_at=FUTURE),
            Enrollment(user_id=users["lapsed"].id, course_id=bought.id, source="purchase",
                       expires_at=PAST),
            Enrollment(user_id=users["cancelled"].id, course_id=bought.id, source="purchase",
                       status="cancelled"),
            VideoEntitlement(user_id=users["owner"].id, video_id=videos["single"].id),
            VideoEntitlement(user_id=users["lapsed"].id, video_id=videos["single"].id,
                             expires_at=PAST),
        ])
        db.session.commit()
        tokens = {n: create_access_token(identity=str(u.id))
                  for n, u in {**users, "teacher": teacher}.items()}
        ids = {k: v.id for k, v in videos.items()}

    client = app.test_client()

    def get(path, who=None):
        headers = {"Authorization": f"Bearer {tokens[who]}"} if who else {}
        return client.get(f"/api/v1{path}", headers=headers)

    yield get, ids


def _slugs(response):
    return {c["slug"] for c in response.get_json()["courses"]}


def _titles(response):
    return {v["title"] for v in response.get_json()["videos"]}


@pytest.mark.parametrize("who", [None, "stranger", "lapsed", "cancelled"])
def test_paid_content_the_viewer_does_not_own_is_nowhere(env, who):
    get, ids = env
    listing = get("/courses?reader=1", who)
    assert _slugs(listing) == {"free"}
    assert listing.get_json()["total"] == 1
    assert listing.get_json()["facets"]["access_type"]["baytarian"] == 0
    assert _titles(get("/videos?reader=1", who)) == {"free-clip"}
    for slug in ("bought", "other"):
        assert get(f"/courses/{slug}?reader=1", who).status_code == 404
    for title in ("in-bought", "assigned", "single", "other-paid"):
        assert get(f"/videos/{ids[title]}?reader=1", who).status_code == 404


def test_an_owner_sees_what_they_bought_and_no_other_paid_item(env):
    get, ids = env
    listing = get("/courses?reader=1", "owner").get_json()["courses"]
    assert {c["slug"]: c["owned"] for c in listing} == {"free": False, "bought": True}
    assert _titles(get("/videos?reader=1", "owner")) == {
        "free-clip", "in-bought", "assigned", "single"}

    detail = get("/courses/bought?reader=1", "owner")
    assert detail.status_code == 200
    assert detail.get_json()["course"]["owned"] is True
    assert {v["title"] for v in detail.get_json()["course"]["videos"]} == {"in-bought", "assigned"}
    assert get("/courses/other?reader=1", "owner").status_code == 404
    single = get(f"/videos/{ids['single']}?reader=1", "owner")
    assert single.get_json()["video"]["can_play"] is True
    assert get(f"/videos/{ids['other-paid']}?reader=1", "owner").status_code == 404


def test_an_instructor_sees_their_own_courses(env):
    get, _ = env
    assert _slugs(get("/courses?reader=1", "teacher")) == {"free", "bought", "other"}


def test_shared_counts_cover_free_content_only(env):
    get, _ = env
    # Cached at the edge for everyone, so one viewer's purchases must not leak into them.
    assert get("/categories?reader=1", "owner").get_json()["categories"][0]["video_count"] == 1
    assert get("/instructors?reader=1", "owner").get_json()["instructors"][0]["courses"] == 1


def test_everyone_else_still_gets_the_whole_catalogue(env):
    get, ids = env
    listing = get("/courses", "stranger").get_json()
    assert {c["slug"] for c in listing["courses"]} == {"free", "bought", "other"}
    assert "owned" not in listing["courses"][0]
    assert len(_titles(get("/videos"))) == 5
    assert get("/courses/other").status_code == 200
    assert get(f"/videos/{ids['single']}").status_code == 200
    assert get("/categories").get_json()["categories"][0]["video_count"] == 5
