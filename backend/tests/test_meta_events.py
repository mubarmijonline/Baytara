"""What is sent to Meta, for whom, and when (milestone 54)."""
import hashlib
import importlib.util
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.extensions import db
from app.models import Lesson, Payment, Setting, User, UserDevice, VideoPlaybackSession
from app.services import meta_events

_spec = importlib.util.spec_from_file_location("_kashier_fixtures", Path(__file__).parent / "test_kashier.py")
_k = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_k)
kashier_app = _k.kashier_app

sha = lambda v: hashlib.sha256(v.encode()).hexdigest()  # noqa: E731
EMAIL = "kashier-student@example.test"


@pytest.fixture
def sent(kashier_app, monkeypatch):
    app, _ = kashier_app
    app.config.update(META_PIXEL_ID="123", META_CAPI_TOKEN="secret-token")
    out = []
    monkeypatch.setattr(meta_events, "_post", lambda url, payload: out.append((url, payload)))
    return out


def names(sent):
    return [p["data"][0]["event_name"] for _, p in sent]


def client_with(app, cookie):
    client = app.test_client()
    if cookie:
        client.set_cookie(meta_events.COOKIE, cookie)
        client.set_cookie("_fbp", "fb.1.1700000000000.1234567890")
        client.set_cookie("_fbc", "not-a-real-fbc")
    return client


def switch(value):
    db.session.merge(Setting(key="meta_tracking", value=value))
    db.session.commit()


def test_a_sale_is_told_once_and_only_after_it_is_confirmed(kashier_app, sent):
    app, ids = kashier_app
    _k._configure(live=True)
    switch("on")
    client = client_with(app, "on")
    headers = _k._headers(client)
    assert names(sent) == ["CompleteRegistration"]

    created = _k._checkout(client, headers, ids["course_id"]).get_json()
    pid = created["payment_id"]
    assert created["track"][0] | {} == {
        "name": "InitiateCheckout", "id": f"checkout-{pid}", "custom": False,
        "params": {"content_ids": [f"course-{ids['course_id']}"], "content_type": "product",
                   "value": 990.0, "currency": "EGP"}}
    assert "Purchase" not in names(sent)
    assert "track" not in client.get(f"/api/v1/payment/{pid}", headers=headers).get_json()

    # The gateway's own server, with none of the buyer's cookies, delivers it twice.
    gateway = app.test_client()
    for _ in range(2):
        assert _k._webhook(gateway, pid).status_code == 200
    assert names(sent) == ["CompleteRegistration", "InitiateCheckout", "Purchase"]

    url, payload = sent[-1]
    event = payload["data"][0]
    assert url == "https://graph.facebook.com/v27.0/123/events" and "secret-token" not in url
    assert "test_event_code" not in payload
    assert event["event_id"] == f"purchase-{pid}"
    assert event["custom_data"]["value"] == 990.0 and event["custom_data"]["currency"] == "EGP"
    user = event["user_data"]
    assert user["em"] == [sha(EMAIL)] and user["ph"] == [sha("201000000000")]
    assert user["fbp"].startswith("fb.1.") and "fbc" not in user   # a malformed cookie is dropped
    assert EMAIL not in str(payload) and "201000000000" not in str(payload)

    twin = client.get(f"/api/v1/payment/{pid}", headers=headers).get_json()["track"][0]
    assert (twin["name"], twin["id"]) == ("Purchase", f"purchase-{pid}")
    assert "ip" not in db.session.get(Payment, pid).meta_context   # forgotten once used


def test_practice_payments_are_not_sales_except_to_a_tester(kashier_app, sent):
    app, ids = kashier_app
    _k._configure(live=False)
    switch("on")
    for cookie, expected in (("on", False), ("TEST4242", True)):
        sent.clear()
        client = client_with(app, cookie)
        email = f"{cookie.lower()}@example.test"
        db.session.merge(Setting(key="kashier_testers", value=email))
        headers = _k._headers(client, email=email)
        user = User.query.filter_by(email=email).one()
        user.role = "admin"
        db.session.commit()
        headers = _k._headers(client, email=email, register=False)
        pid = _k._checkout(client, headers, ids["course_id"]).get_json()["payment_id"]
        assert _k._webhook(app.test_client(), pid, api_key=_k.TEST_API_KEY).status_code == 200
        assert ("Purchase" in names(sent)) is expected
        if expected:
            assert {p["test_event_code"] for _, p in sent} == {"TEST4242"}


@pytest.mark.parametrize("cookie,setting,agent", [
    (None, "on", "Mozilla/5.0"),          # no permission from the page
    ("on", "off", "Mozilla/5.0"),         # the switch is off, whatever the cookie says
    ("anything", "on", "Mozilla/5.0"),
    ("on", "on", "BaytaraApp/1"),         # the app is never tracked
])
def test_nobody_else_is_sent(kashier_app, sent, cookie, setting, agent):
    app, ids = kashier_app
    switch(setting)
    client = client_with(app, cookie)
    client.environ_base["HTTP_USER_AGENT"] = agent
    r = client.post("/api/v1/auth/register", json={"name": "S", "email": "n@example.test", "password": "secret12"})
    assert r.status_code == 201 and "track" not in r.get_json()
    assert client.post("/api/v1/meta/events", json={
        "name": "PageView", "id": "abcdef-123456", "url": "https://baytara.test/"}).status_code == 204
    assert sent == []


def test_the_browser_may_report_views_and_nothing_else(kashier_app, sent):
    app, ids = kashier_app
    switch("on")
    client = client_with(app, "on")
    post = lambda **b: client.post("/api/v1/meta/events", json={"id": "abcdef-123456", **b})  # noqa: E731
    assert post(name="Purchase").status_code == 422
    assert post(name="ViewContent", course_id=ids["course_id"],
                url="https://evil.example/x").status_code == 204
    event = sent[0][1]["data"][0]
    assert event["custom_data"]["value"] == 990.0
    assert event["event_source_url"].startswith("https://baytara.test/")
    for _ in range(70):
        post(name="PageView")
    assert len(sent) <= 60


def test_meta_being_down_never_breaks_a_sign_up(kashier_app, sent, monkeypatch):
    app, _ = kashier_app
    switch("on")

    def down(*_):
        raise OSError("no route")
    monkeypatch.setattr(meta_events, "_post", down)
    r = client_with(app, "on").post("/api/v1/auth/register", json={
        "name": "S", "email": "d@example.test", "password": "secret12"})
    assert r.status_code == 201 and r.get_json()["track"][0]["name"] == "CompleteRegistration"


def test_free_lessons_tell_the_first_start_and_five_minutes_once(kashier_app, sent):
    app, ids = kashier_app
    switch("on")
    client = client_with(app, "on")
    _k._headers(client)
    sent.clear()
    login = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "secret12", "device_id": "pc"})
    headers = {"Authorization": f"Bearer {login.get_json()['access_token']}", "X-Baytara-Device-ID": "pc"}
    user = User.query.filter_by(email=EMAIL).one()
    lesson = Lesson(title="Free", status="published", access_type="free")
    db.session.add(lesson)
    db.session.flush()

    def watch(access="free", course=ids["course_id"], covered=310):
        when = datetime.now(timezone.utc) - timedelta(minutes=30)
        row = VideoPlaybackSession(public_id=str(uuid.uuid4()), user_id=user.id, video_id=lesson.id,
                                   course_id=course, video_title="Free", access_type=access, device_id="pc",
                                   status="issued", started_at=when, duration_seconds=900)
        db.session.add(row)
        db.session.commit()
        got = []
        for kind, seconds in (("play", 0), ("heartbeat", 120), ("heartbeat", covered), ("pause", covered + 5)):
            r = client.post(f"/api/v1/video/playback-sessions/{row.public_id}/events", headers=headers, json={
                "event_id": str(uuid.uuid4()), "type": kind, "position_seconds": seconds,
                "watched_seconds": seconds, "covered_seconds": seconds, "duration_seconds": 900})
            assert r.status_code == 200, r.get_json()
            got += [t["name"] for t in r.get_json().get("track", [])]
        return got

    assert UserDevice.query.filter_by(user_id=user.id).count() == 1
    assert watch(access="baytarian") == []                       # paid lessons are not reported
    VideoPlaybackSession.query.delete()
    assert watch() == ["StartLesson", "LessonWatched5Min"]
    assert watch() == []                                         # watching again is not news
    assert names(sent) == ["StartLesson", "LessonWatched5Min"]


def test_the_session_is_locked_before_it_is_read(kashier_app, sent):
    """The player sent two events in one second and both announced the start (client's test,
    2026-12-30). SQLite has no row locks, so this checks the lock is asked for."""
    import inspect

    from app.api.v1 import video
    code = inspect.getsource(video.playback_event)
    assert code.index("with_for_update()") < code.index("started_before = ")
