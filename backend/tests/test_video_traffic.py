"""Video traffic: what nginx logged, added up once, priced, and shown to the right admins."""
import gzip
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app import create_app
from app.api.v1.local_hls import issue_token
from app.config import BaseConfig
from app.extensions import db
from app.models import Lesson, Setting, User, VideoTrafficDay
from app.security import hash_password
from app.services import video_traffic

GIB = 2 ** 30


@pytest.fixture
def app(tmp_path):
    config = type("TrafficConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'traffic.sqlite'}",
        "LOCAL_VIDEO_DIR": str(tmp_path / "videos"), "TESTING": True,
        "VIDEO_TRAFFIC_PERCENT": "50", "VIDEO_TRAFFIC_OWNERS": [1],
    })
    application = create_app(config)
    with application.app_context():
        db.create_all()
        for i, role in ((1, "admin"), (2, "admin"), (3, "student")):
            db.session.add(User(id=i, name=f"U{i}", email=f"u{i}@t.test", phone=f"+20100000000{i}",
                                password_hash=hash_password("secret12"), role=role))
        db.session.add(Setting(key="usd_rate_manual", value="50"))
        db.session.add(Lesson(id=7, title="Lecture", source="local"))
        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


def line(sent, day="01/Jan/2027", lesson=7, user=3, status=200, token=None, file="720p/seg_0001.ts"):
    token = token or issue_token(lesson, user, str(uuid.uuid4()))
    return (f'41.1.2.3 - - [{day}:10:00:00 +0200] "GET /api/v1/video/hls/{lesson}/{file}?t={token} '
            f'HTTP/2.0" {status} {sent} "https://baytara.app/" "Mozilla/5.0"\n')


def stored():
    return {(r.day, r.lesson_id, r.user_id): r.bytes for r in VideoTrafficDay.query}


def test_adds_up_days_and_reading_again_changes_nothing(app, tmp_path):
    (tmp_path / "access.log").write_text(line(100) + line(50) + line(9, user=2) + line(4, status=403))
    with gzip.open(tmp_path / "access.log.2.gz", "wt") as old:
        old.write(line(30, day="30/Dec/2026"))
    expected = {(date(2027, 1, 1), 7, 3): 150, (date(2027, 1, 1), 7, 2): 9, (date(2026, 12, 30), 7, 3): 30}
    assert video_traffic.read_nginx(tmp_path) == 2  # the first run reads every kept log
    assert stored() == expected
    assert video_traffic.read_nginx(tmp_path) == 0
    assert stored() == expected


def test_only_a_token_we_signed_counts(app, tmp_path):
    good = issue_token(7, 3, str(uuid.uuid4()))
    (tmp_path / "access.log").write_text(
        line(100, token=good) + line(10 ** 12, token=good[:-1] + ("0" if good[-1] != "0" else "1"))
        + line(10 ** 12, lesson=8, token=good)
        + f'1.1.1.1 - - [01/Jan/2027:10:00:00 +0200] "GET / HTTP/2.0" 200 {10 ** 12} '
          f'"/api/v1/video/hls/7/720p/seg_0001.ts?t={good}" "x"\n')
    video_traffic.read_nginx(tmp_path)
    assert list(stored().values()) == [100]


def test_an_expired_token_still_counts_but_still_serves_nothing(app, tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.v1.local_hls.TOKEN_TTL_SECONDS", -60)
    token = issue_token(7, 3, str(uuid.uuid4()))
    (tmp_path / "access.log").write_text(line(100, token=token))
    video_traffic.read_nginx(tmp_path)
    assert list(stored().values()) == [100]
    assert app.test_client().get(f"/api/v1/video/hls/7/720p/seg_0001.ts?t={token}").status_code == 403


def test_a_day_grows_as_its_log_does(app, tmp_path):
    (tmp_path / "access.log").write_text(line(100))
    video_traffic.read_nginx(tmp_path)
    (tmp_path / "access.log").write_text(line(100) + line(50) + line(9, user=2))
    assert video_traffic.read_nginx(tmp_path) == 1
    assert stored() == {(date(2027, 1, 1), 7, 3): 150, (date(2027, 1, 1), 7, 2): 9}


def test_part_of_a_day_never_replaces_more_of_it(app, tmp_path):
    (tmp_path / "access.log").write_text(line(100) + line(50))
    video_traffic.read_nginx(tmp_path)
    (tmp_path / "access.log").write_text(line(20))
    video_traffic.read_nginx(tmp_path)
    assert list(stored().values()) == [150]


def test_a_log_seen_under_two_names_counts_once(app, tmp_path):
    (tmp_path / "access.log").write_text(line(100))
    (tmp_path / "access.log.1").hardlink_to(tmp_path / "access.log")
    video_traffic.read_nginx(tmp_path)
    assert list(stored().values()) == [100]


def test_after_a_gap_every_kept_log_is_read(app, tmp_path):
    (tmp_path / "access.log").write_text("")
    now = datetime.now(timezone.utc)
    video_traffic.read_nginx(tmp_path, now=now - timedelta(days=3))
    (tmp_path / "access.log.2.gz").write_bytes(gzip.compress(line(30, day="30/Dec/2026").encode()))
    assert video_traffic.read_nginx(tmp_path, now=now) == 1


def test_a_missing_log_is_an_error_not_a_quiet_zero(app, tmp_path):
    with pytest.raises(OSError):
        video_traffic.read_nginx(tmp_path)


def test_history_uses_file_sizes_and_leaves_measured_days_alone(app, tmp_path):
    (tmp_path / "access.log").write_text(line(100))
    video_traffic.read_nginx(tmp_path)
    folder = tmp_path / "videos" / "7" / "720p"
    folder.mkdir(parents=True)
    (folder / "seg_0001.ts").write_bytes(b"x" * 500)
    (tmp_path / "gunicorn.log").write_text(
        line(0, day="05/Sep/2026") + line(0, day="05/Sep/2026", file="720p/seg_0099.ts")  # deleted since
        + line(0, day="05/Sep/2026", file="720p/index.m3u8") + line(0))
    assert video_traffic.read_history(str(tmp_path / "gunicorn.log")) == 1
    assert stored() == {(date(2027, 1, 1), 7, 3): 100, (date(2026, 9, 5), 7, 3): 1000}
    assert [(m["month"], m["estimated"]) for m in video_traffic.report()["months"]] == [
        ("2027-01", False), ("2026-09", True)]


@pytest.mark.parametrize("gib, dollars", [
    (0, 0), (1, 0.12), (1024, 122.88), (1025, 122.99), (10240, 1136.64), (10241, 1136.725)])
def test_google_bands(gib, dollars):
    assert video_traffic.google_cost(gib * GIB) == pytest.approx(dollars)


def _report(app, user, query=""):
    client = app.test_client()
    token = client.post("/api/v1/auth/login", json={
        "email": f"u{user}@t.test", "password": "secret12"}).get_json()["access_token"]
    return client.get(f"/api/v1/admin/video-reports/traffic{query}",
                      headers={"Authorization": f"Bearer {token}"})


def _sent(*rows):
    db.session.add_all(VideoTrafficDay(day=d, lesson_id=l, user_id=u, bytes=n) for d, l, u, n in rows)
    db.session.commit()


def test_amount_is_google_plus_percent_and_the_shares_add_up(app):
    _sent((date(2027, 1, 1), 7, 3, 6 * GIB), (date(2027, 1, 2), 8, 2, 4 * GIB),
          (date(2026, 12, 1), 7, 3, GIB))
    body = _report(app, 1).get_json()
    assert (body["month"], body["bytes"], body["viewers"]) == ("2027-01", 10 * GIB, 2)
    assert body["google_usd"] == pytest.approx(1.2)
    assert body["charge_usd"] == pytest.approx(1.8)      # 1.20 + 50%
    assert body["charge_egp"] == pytest.approx(90)       # at 50 pounds
    assert body["percent"] == 50
    for part in ("videos", "students"):
        assert sum(r["charge_usd"] for r in body[part]) == pytest.approx(1.8)
    assert body["videos"][1]["title"] is None            # a deleted video is still billed
    assert _report(app, 1, "?month=2026-12").get_json()["bytes"] == GIB
    assert _report(app, 1, "?month=x").status_code == 422


def test_another_admin_gets_the_amount_without_its_parts(app):
    _sent((date(2027, 1, 1), 7, 3, 10 * GIB))
    response = _report(app, 2)
    assert response.get_json()["charge_usd"] == pytest.approx(1.8)
    assert "percent" not in response.get_json() and "google_usd" not in response.get_data(as_text=True)
    assert _report(app, 3).status_code == 403


def test_without_a_percent_no_amount_is_shown(app):
    app.config["VIDEO_TRAFFIC_PERCENT"] = ""
    _sent((date(2027, 1, 1), 7, 3, GIB))
    body = _report(app, 1).get_json()
    assert body["bytes"] == GIB and body["charge_usd"] is None
