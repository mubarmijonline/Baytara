"""Public standalone-video catalog and free playback coverage."""

from datetime import datetime, timezone

import pytest

from app import create_app
from app.config import BaseConfig
from app.extensions import db
from app.models import Category, Lesson, User, UserDevice, VideoEntitlement, VideoPlaybackSession
from app.security import hash_password


@pytest.fixture
def public_video_app(tmp_path, monkeypatch):
    config = type("PublicVideoConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'public-videos.sqlite'}",
        "TESTING": True,
    })
    app = create_app(config)

    captured = {}

    class FakeProvider:
        def issue_otp(self, video_id, annotate=None, ttl=300, ip_address=None, whitelist_href=None):
            captured["video_id"] = video_id
            captured["annotate"] = annotate
            captured["ip_address"] = ip_address
            captured["whitelist_href"] = whitelist_href
            return {
                "otp": f"otp-{video_id}",
                "playbackInfo": "public-playback-info",
            }

    import app.api.v1.video as video_api
    monkeypatch.setattr(video_api, "provider", FakeProvider())
    app.extensions["otp_captured"] = captured

    with app.app_context():
        db.create_all()
        student = User(
            name="Student", email="public-video-student@example.test",
            phone="+201000000002", password_hash=hash_password("secret12"), role="student",
        )
        large = Category(
            name="الحيوانات الكبيرة - الأبقار والأغنام",
            name_en="Large animals - Cattle & Sheep",
            slug="large-animals",
        )
        equine = Category(name="الخيول", name_en="Equine", slug="equine")
        db.session.add_all([student, large, equine])
        db.session.flush()
        rows = [
            Lesson(
                title="مقدمة", title_en="Introduction", description="وصف المقدمة",
                category_id=large.id, access_type="free", status="published",
                poster="https://cdn.example.test/introduction.jpg", duration_minutes=5,
                vdocipher_video_id="public-introduction",
            ),
            Lesson(
                title="خاص بالأطباء", category_id=equine.id, access_type="vet_free",
                status="published", vdocipher_video_id="vet-only-video",
            ),
            Lesson(
                title="مسودة", category_id=large.id, access_type="free", status="draft",
                vdocipher_video_id="draft-video",
            ),
            Lesson(
                title="مدفوع", category_id=large.id, access_type="general", status="published",
                price=100, duration_minutes=45, vdocipher_video_id="paid-video",
            ),
        ]
        db.session.add_all(rows)
        db.session.commit()
        ids = {row.title_en or row.title: row.id for row in rows}
        app.config["PLAYBACK_CAPTURED"] = captured
        yield app, ids
        db.session.remove()
        db.drop_all()


def test_anonymous_video_catalog_is_published_category_aware_and_localized(public_video_app):
    app, _ = public_video_app
    response = app.test_client().get(
        "/api/v1/videos?category=large-animals&access_type=free&lang=en",
    )

    assert response.status_code == 200
    body = response.get_json()
    assert body["total"] == 1
    assert body["videos"] == [{
        **body["videos"][0],
        "title": "Introduction",
        "description": "وصف المقدمة",
        "poster": "https://cdn.example.test/introduction.jpg",
        "access_type": "free",
        "status": "published",
        "category": {
            "id": body["videos"][0]["category"]["id"],
            "name": "Large animals - Cattle & Sheep",
            "name_en": "Large animals - Cattle & Sheep",
            "slug": "large-animals",
        },
    }]
    assert "vdocipher_video_id" not in body["videos"][0]


def test_anonymous_video_detail_shows_restricted_but_hides_draft_rows(public_video_app):
    app, ids = public_video_app
    client = app.test_client()

    visible = client.get(f"/api/v1/videos/{ids['Introduction']}?lang=en")
    assert visible.status_code == 200
    assert visible.get_json()["video"]["title"] == "Introduction"
    assert visible.get_json()["video"]["can_play"] is False
    assert visible.get_json()["video"]["requires_auth"] is True
    paid = client.get(f"/api/v1/videos/{ids['مدفوع']}")
    assert paid.status_code == 200
    assert paid.get_json()["video"]["can_play"] is False
    # Vet-only is listed to everyone since 2026-09-17 (locked, not hidden); drafts stay unpublished.
    vet_only = client.get(f"/api/v1/videos/{ids['خاص بالأطباء']}")
    assert vet_only.status_code == 200
    assert vet_only.get_json()["video"]["can_play"] is False
    assert client.get(f"/api/v1/videos/{ids['مسودة']}").status_code == 404


def test_anonymous_free_playback_is_denied_and_audited(public_video_app):
    app, ids = public_video_app
    client = app.test_client()

    response = client.post(
        "/api/v1/video/playback", json={"lesson_id": ids["Introduction"]},
    )
    assert response.status_code == 401
    assert response.get_json() == {"error": "authentication_required"}
    with app.app_context():
        session = VideoPlaybackSession.query.one()
        assert session.video_id == ids["Introduction"]
        assert session.status == "denied"
        assert session.reason == "authentication_required"
        assert session.user_id is None
        assert session.events[0].event_type == "denied"


def _viewer_headers(client, device_id="public-browser-1"):
    login = client.post("/api/v1/auth/login", json={
        "email": "public-video-student@example.test", "password": "secret12", "device_id": device_id,
    })
    assert login.status_code == 200
    return {
        "Authorization": f"Bearer {login.get_json()['access_token']}",
        "X-Baytara-Device-ID": device_id,
        "X-Real-IP": "203.0.113.9",
    }


def test_signed_in_free_playback_uses_identity_device_watermark_and_session(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    response = client.post(
        "/api/v1/video/playback", headers=_viewer_headers(client),
        json={"lesson_id": ids["Introduction"]},
    )
    assert response.status_code == 200
    assert response.get_json()["otp"] == "otp-public-introduction"
    assert response.get_json()["playbackInfo"] == "public-playback-info"
    assert response.get_json()["session_id"]

    with app.app_context():
        session = VideoPlaybackSession.query.filter_by(public_id=response.get_json()["session_id"]).one()
        assert session.status == "issued"
        assert session.device_id == "public-browser-1"
        assert session.ip_address == "203.0.113.9"
        assert session.events[0].event_type == "otp_issued"
        watermark_text = " ".join(row["text"] for row in app.config["PLAYBACK_CAPTURED"]["annotate"])
        assert "public-video-student@example.test" in watermark_text
        assert "+201000000002" in watermark_text
        assert "203.0.113.9" in watermark_text
        assert session.public_id[:8] in watermark_text


def test_playback_response_resumes_from_latest_unfinished_position(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "resume-browser")

    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        video = db.session.get(Lesson, ids["Introduction"])
        db.session.add(VideoPlaybackSession(
            public_id="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            user_id=student.id,
            video_id=video.id,
            video_title=video.title_en,
            category_slug=video.category.slug,
            access_type=video.access_type,
            viewer_email=student.email,
            viewer_phone=student.phone,
            device_id="resume-browser",
            status="paused",
            current_position_seconds=126,
            max_position_seconds=126,
            duration_seconds=300,
            watched_seconds=130,
            covered_seconds=126,
            completion_percent=42,
            started_at=datetime(2026, 8, 5, 9, 0, tzinfo=timezone.utc),
            last_event_at=datetime(2026, 8, 5, 9, 10, tzinfo=timezone.utc),
        ))
        db.session.commit()

    response = client.post(
        "/api/v1/video/playback", headers=headers,
        json={"lesson_id": ids["Introduction"]},
    )

    assert response.status_code == 200
    assert response.get_json()["resume_position_seconds"] == 126


def test_student_video_progress_lists_latest_standalone_watch_sessions(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "progress-browser")

    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        video = db.session.get(Lesson, ids["Introduction"])
        session = VideoPlaybackSession(
            public_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            user_id=student.id,
            video_id=video.id,
            video_title=video.title_en,
            category_slug=video.category.slug,
            access_type=video.access_type,
            viewer_email=student.email,
            viewer_phone=student.phone,
            device_id="progress-browser",
            status="playing",
            duration_seconds=300,
            watched_seconds=198,
            covered_seconds=198,
            completion_percent=66,
            started_at=datetime(2026, 8, 5, 10, 0, tzinfo=timezone.utc),
            last_event_at=datetime(2026, 8, 5, 10, 12, tzinfo=timezone.utc),
        )
        db.session.add(session)
        db.session.commit()

    response = client.get("/api/v1/video/my-progress?lang=en", headers=headers)

    assert response.status_code == 200
    body = response.get_json()
    assert body["videos"] == [{
        **body["videos"][0],
        "id": ids["Introduction"],
        "title": "Introduction",
        "category": "large-animals",
        "access_type": "free",
        "status": "playing",
        "completion_percent": 66,
        "watched_seconds": 198,
        "duration_seconds": 300,
    }]


def test_paid_video_playback_uses_same_identity_device_watermark_and_session(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        db.session.add(VideoEntitlement(user_id=student.id, video_id=ids["مدفوع"], source="purchase"))
        db.session.commit()

    response = client.post(
        "/api/v1/video/playback", headers=_viewer_headers(client, "paid-browser"),
        json={"lesson_id": ids["مدفوع"]},
    )
    assert response.status_code == 200
    assert response.get_json()["otp"] == "otp-paid-video"
    assert response.get_json()["session_id"]

    with app.app_context():
        session = VideoPlaybackSession.query.filter_by(public_id=response.get_json()["session_id"]).one()
        assert session.status == "issued"
        assert session.device_id == "paid-browser"
        assert session.video_id == ids["مدفوع"]
        watermark_text = " ".join(row["text"] for row in app.config["PLAYBACK_CAPTURED"]["annotate"])
        assert "public-video-student@example.test" in watermark_text
        assert "+201000000002" in watermark_text
        assert "203.0.113.9" in watermark_text
        assert session.public_id[:8] in watermark_text


def test_playback_allows_missing_phone_and_rejects_mismatched_or_removed_device(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "security-browser")

    mismatched = client.post(
        "/api/v1/video/playback", headers={**headers, "X-Baytara-Device-ID": "different-browser"},
        json={"lesson_id": ids["Introduction"]},
    )
    assert mismatched.status_code == 403
    assert mismatched.get_json() == {"error": "device_mismatch"}

    with app.app_context():
        UserDevice.query.filter_by(device_id="security-browser").delete()
        db.session.commit()
    removed = client.post(
        "/api/v1/video/playback", headers=headers, json={"lesson_id": ids["Introduction"]},
    )
    assert removed.status_code == 403
    assert removed.get_json() == {"error": "device_not_registered"}

    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        student.phone = None
        student_id = student.id
        db.session.add(UserDevice(user_id=student.id, device_id="security-browser"))
        db.session.commit()
    no_phone = client.post(
        "/api/v1/video/playback", headers=headers, json={"lesson_id": ids["Introduction"]},
    )
    # The phone is optional (App Store Guideline 5.1.1(v)). The watermark still names the
    # viewer by email and account id, and shows no "None" where the number would be.
    assert no_phone.status_code == 200, no_phone.get_json()
    watermark_text = " ".join(row["text"] for row in app.config["PLAYBACK_CAPTURED"]["annotate"])
    assert "public-video-student@example.test" in watermark_text
    assert f"ID {student_id}" in watermark_text
    assert "None" not in watermark_text


def test_signed_in_student_cannot_play_an_unpublished_free_video(public_video_app):
    app, ids = public_video_app
    client = app.test_client()
    login = client.post("/api/v1/auth/login", json={
        "email": "public-video-student@example.test", "password": "secret12", "device_id": "draft-browser",
    })
    response = client.post(
        "/api/v1/video/playback",
        headers={
            "Authorization": f"Bearer {login.get_json()['access_token']}",
            "X-Baytara-Device-ID": "draft-browser",
        },
        json={"lesson_id": ids["مسودة"]},
    )
    assert response.status_code == 403
    assert response.get_json() == {"error": "not_entitled"}


def test_video_catalog_filters_by_access_length_and_sort(public_video_app):
    """The library's filter bar: every control maps to a real query param."""
    app, _ = public_video_app
    client = app.test_client()

    def titles(query=""):
        return [v["title"] for v in client.get(f"/api/v1/videos{query}").get_json()["videos"]]

    # anonymous sees every published row, vet-only included (locked, not hidden)
    assert set(titles()) == {"مقدمة", "مدفوع", "خاص بالأطباء"}

    # access
    assert titles("?access_type=free") == ["مقدمة"]
    assert titles("?access_type=general") == ["مدفوع"]

    # length bands
    assert titles("?duration=short") == ["مقدمة"]        # 5 minutes
    assert titles("?duration=long") == ["مدفوع"]         # 45 minutes
    assert titles("?duration=medium") == []

    # sort: longest first puts the 45-minute row ahead of the 5-minute one
    assert titles("?sort=longest")[0] == "مدفوع"
    assert titles("?sort=shortest")[0] == "مقدمة"

    # an unknown sort falls back to newest rather than erroring
    assert client.get("/api/v1/videos?sort=nonsense").status_code == 200


def test_categories_carry_published_video_counts(public_video_app):
    """The filter chips show a number, so it has to come from the same rows the
    listing would return — published, with a provider id."""
    app, _ = public_video_app
    client = app.test_client()

    counts = {c["slug"]: c["video_count"] for c in client.get("/api/v1/categories").get_json()["categories"]}
    # large-animals holds the free row, the paid row and a draft; the draft must not count
    assert counts["large-animals"] == 2, counts
    assert counts["equine"] == 1, counts


def test_otp_is_pinned_to_the_viewer_ip_and_to_our_site(public_video_app):
    """VdoCipher recommends pinning the OTP to the requesting IP; the page hostname rule
    stops a copied OTP being embedded elsewhere. Both are the server's call per mint."""
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "pin-browser")

    response = client.post(
        "/api/v1/video/playback", headers=headers,
        json={"lesson_id": ids["Introduction"]},
        environ_base={"REMOTE_ADDR": "203.0.113.9"},
    )
    assert response.status_code == 200, response.get_json()
    captured = app.extensions["otp_captured"]
    assert captured["ip_address"] == "203.0.113.9"
    # SITE_URL defaults to https://baytara.app; the rule is the bare hostname.
    assert captured["whitelist_href"] == "baytara.app"


def test_app_mint_carries_no_hostname_rule(public_video_app):
    """The native app sends no referrer, so a hostname rule would refuse every play."""
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "pin-app")
    response = client.post(
        "/api/v1/video/playback", headers={**headers, "User-Agent": "BaytaraApp/1 Android"},
        json={"lesson_id": ids["Introduction"]},
        environ_base={"REMOTE_ADDR": "203.0.113.9"},
    )
    assert response.status_code == 200, response.get_json()
    captured = app.extensions["otp_captured"]
    assert captured["whitelist_href"] is None
    assert captured["ip_address"] == "203.0.113.9"


def test_watermark_names_the_account_id(public_video_app):
    """A name, email or phone can all change; the id is the one field that cannot."""
    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "wm-browser")
    response = client.post("/api/v1/video/playback", headers=headers,
                           json={"lesson_id": ids["Introduction"]})
    assert response.status_code == 200, response.get_json()
    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        student_id = student.id
    lines = [row["text"] for row in app.extensions["otp_captured"]["annotate"]]
    assert any(f"ID {student_id}" in line for line in lines), lines


def test_playback_says_whether_the_lesson_enforces_the_capture_rule(public_video_app):
    """The player runs its activity guard only when the answer is yes.

    On a free lesson it used to run anyway, reporting ordinary tab-switching as
    suspicious -- and three of those in fifteen minutes block the account from playback
    and notify every admin.
    """
    app, ids = public_video_app
    client = app.test_client()

    with app.app_context():
        lesson = db.session.get(Lesson, ids["Introduction"])
        # what production's free lessons look like
        assert lesson.is_protected is False, "a free lesson defaults to open"
    # One device throughout: two devices inside the two-minute grace is `already_playing`,
    # which is the concurrency rule doing its job rather than anything to do with capture.
    headers = _viewer_headers(client, "cap-browser")
    free = client.post("/api/v1/video/playback", headers=headers,
                       json={"lesson_id": ids["Introduction"]})
    assert free.status_code == 200, free.get_json()
    assert free.get_json()["capture_protected"] is False

    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        db.session.add(VideoEntitlement(user_id=student.id, video_id=ids["مدفوع"], source="purchase"))
        db.session.commit()
    paid = client.post("/api/v1/video/playback", headers=headers,
                       json={"lesson_id": ids["مدفوع"]})
    assert paid.status_code == 200, paid.get_json()
    assert paid.get_json()["capture_protected"] is True


def test_vet_only_content_is_listed_to_everyone_but_still_locked(public_video_app):
    """Client, 2026-09-17: show the whole catalogue to every visitor, signed in or not,
    so a doctor sees what verifying unlocks. Watching is still refused."""
    app, ids = public_video_app
    anon = app.test_client()

    listed = anon.get("/api/v1/videos").get_json()["videos"]
    vet_only = next((v for v in listed if v["id"] == ids["خاص بالأطباء"]), None)
    assert vet_only is not None, "vet-only video must be listed to an anonymous visitor"
    assert vet_only["can_play"] is False

    detail = anon.get(f"/api/v1/videos/{ids['خاص بالأطباء']}")
    assert detail.status_code == 200
    assert detail.get_json()["video"]["can_play"] is False

    # an unverified account sees it too, with the reason, and playback is refused
    headers = _viewer_headers(anon, "vet-only-browser")
    seen = anon.get(f"/api/v1/videos/{ids['خاص بالأطباء']}", headers=headers).get_json()["video"]
    assert seen["lock_reason"] == "needs_baytarian"
    refused = anon.post("/api/v1/video/playback", headers=headers,
                        json={"lesson_id": ids["خاص بالأطباء"]})
    assert refused.status_code == 403
    assert refused.get_json()["error"] == "needs_baytarian"


def test_video_listing_filters_by_a_list_of_access_types(public_video_app):
    """The iOS app lists free content only (App Store Guideline 3.1.1): one request for
    `free,vet_free` returns both free tiers and no paid video."""
    app, _ = public_video_app
    body = app.test_client().get("/api/v1/videos?access_type=free,vet_free").get_json()
    titles = {video["title"] for video in body["videos"]}
    assert titles == {"مقدمة", "خاص بالأطباء"}, titles
    assert body["total"] == 2


def test_a_video_whose_last_session_ended_starts_again_from_the_beginning(public_video_app):
    """App report, 2026-12-08: a 47-second clip stored as "1 minute" was resumed at 47 s,
    its own end; the player finished at once, reported "ended", and the next open resumed
    at the end again, for ever. A session the player ended is never resumed."""
    from app.models import VideoPlaybackEvent

    app, ids = public_video_app
    client = app.test_client()
    headers = _viewer_headers(client, "ended-phone")
    with app.app_context():
        student = User.query.filter_by(email="public-video-student@example.test").one()
        video = db.session.get(Lesson, ids["Introduction"])
        session = VideoPlaybackSession(
            public_id="cccccccc-cccc-4ccc-8ccc-cccccccccccc", user_id=student.id, video_id=video.id,
            video_title=video.title_en, access_type=video.access_type, device_id="ended-phone",
            status="abandoned", current_position_seconds=47, max_position_seconds=47,
            duration_seconds=60, completion_percent=78,
            started_at=datetime(2026, 12, 8, 20, 56, tzinfo=timezone.utc),
            last_event_at=datetime(2026, 12, 8, 20, 56, 10, tzinfo=timezone.utc),
        )
        db.session.add(session)
        db.session.flush()
        db.session.add(VideoPlaybackEvent(session_id=session.id, event_type="ended",
                                          client_event_id="dddddddd-dddd-4ddd-8ddd-dddddddddddd"))
        db.session.commit()

    response = client.post("/api/v1/video/playback", headers=headers,
                           json={"lesson_id": ids["Introduction"]})
    assert response.status_code == 200
    assert response.get_json()["resume_position_seconds"] == 0


def test_a_self_hosted_video_is_timed_by_its_own_playlist(public_video_app, tmp_path):
    from app.services.local_video import packaged_duration_seconds
    from app.services.video_monitoring import _known_duration_seconds

    app, ids = public_video_app
    app.config["LOCAL_VIDEO_DIR"] = str(tmp_path / "videos")
    with app.app_context():
        video = db.session.get(Lesson, ids["Introduction"])
        video.source, video.duration_minutes = "local", 1
        rendition = tmp_path / "videos" / str(video.id) / "480p"
        rendition.mkdir(parents=True)
        rendition.joinpath("index.m3u8").write_text(
            "#EXTM3U\n" + "".join(f"#EXTINF:{d},\nseg_{i:04d}.ts\n" for i, d in enumerate([8, 8, 8, 8, 8, 7]))
            + "#EXT-X-ENDLIST\n")
        assert packaged_duration_seconds(app, video.id) == 47
        assert _known_duration_seconds(video) == 47          # not the 60 that "1 minute" says
        video.source = "vdocipher"
        assert _known_duration_seconds(video) == 60          # unchanged for hosted providers
