"""A thumbnail chosen by hand (milestone 62)."""
import importlib.util
import io
from pathlib import Path

import pytest
from PIL import Image

from app.api.v1 import admin as admin_api
from app.extensions import db
from app.models import Lesson
from app.services import local_video, vdocipher_admin

_spec = importlib.util.spec_from_file_location("_pin_fixtures", Path(__file__).parent / "test_pinned_videos.py")
_p = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p)
app = _p.app


@pytest.fixture
def folder(app, tmp_path):
    app.config["UPLOAD_IMAGE_DIR"] = str(tmp_path / "up")
    return tmp_path / "up"


def picture(size, kind="JPEG", mode="RGB"):
    out = io.BytesIO()
    Image.new(mode, size, "red" if mode == "RGB" else (255, 0, 0, 0)).save(out, kind)
    out.seek(0)
    return out


def send(client, headers, stream, name="a.jpg"):
    return client.post("/api/v1/admin/uploads/poster", headers=headers, data={"file": (stream, name)},
                       content_type="multipart/form-data")


def saved(folder, url):
    return Image.open(folder / url.rsplit("/", 1)[1])


def test_a_wide_picture_fills_the_card(app, folder):
    client = app.test_client()
    body = send(client, _p._admin(client), picture((1920, 1080))).get_json()
    assert body["poster_tall"] is None
    image = saved(folder, body["poster"])
    assert image.size == (1280, 720) and image.getpixel((2, 360))[0] > 200


def test_an_upright_one_is_kept_whole_and_kept_tall(app, folder):
    client = app.test_client()
    body = send(client, _p._admin(client), picture((2160, 3840))).get_json()
    wide, tall = saved(folder, body["poster"]), saved(folder, body["poster_tall"])
    assert wide.size == (1280, 720) and tall.size == (720, 1280)
    assert wide.getpixel((10, 360))[2] > wide.getpixel((10, 360))[0]  # navy beside it
    assert wide.getpixel((640, 5))[0] > 200                          # and its top is still there


def test_a_see_through_picture_and_a_phone_photo_lying_down(app, folder):
    client = app.test_client()
    headers = _p._admin(client)
    assert send(client, headers, picture((800, 450), "PNG", "RGBA"), "a.png").status_code == 201
    turned = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (1600, 900), "red").save(turned, "JPEG", exif=exif)
    turned.seek(0)
    assert send(client, headers, turned).get_json()["poster_tall"]


@pytest.mark.parametrize("stream,status", [
    (io.BytesIO(b"<svg onload=alert(1)>"), 415), (io.BytesIO(b"GIF89a"), 415), (io.BytesIO(b""), 415)])
def test_what_is_not_a_picture_is_refused(app, folder, stream, status):
    client = app.test_client()
    assert send(client, _p._admin(client), stream).status_code == status


def test_only_an_admin(app, folder):
    assert send(app.test_client(), {}, picture((16, 9))).status_code == 401


def test_it_is_saved_on_the_video_and_shown_to_everyone(app):
    client = app.test_client()
    headers = _p._admin(client)
    chosen = {"poster": "/api/v1/uploads/thumb_1.jpg", "poster_tall": "/api/v1/uploads/thumb_1_tall.jpg"}
    vid = Lesson.query.first().id
    assert client.patch(f"/api/v1/admin/videos/{vid}", headers=headers, json=chosen).status_code == 200
    row = client.get(f"/api/v1/videos/{vid}").get_json()["video"]
    assert (row["poster"], row["poster_tall"]) == tuple(chosen.values())
    client.patch(f"/api/v1/admin/videos/{vid}", headers=headers, json={"poster": "/api/v1/uploads/thumb_2.jpg", "poster_tall": None})
    assert client.get(f"/api/v1/videos/{vid}").get_json()["video"]["poster_tall"] is None


def test_the_video_host_does_not_replace_a_chosen_picture(app, monkeypatch):
    monkeypatch.setattr(vdocipher_admin, "validate_video_id", lambda v: v)
    monkeypatch.setattr(vdocipher_admin, "get_video", lambda v: {"poster": "https://host.test/p.jpg", "duration_seconds": 60})
    monkeypatch.setattr(vdocipher_admin, "ensure_platform_folders", lambda *_: {"standalone": "x"})
    client = app.test_client()
    headers = _p._admin(client)
    def bring(video_id, **extra):
        return client.post("/api/v1/admin/vdocipher/import", headers=headers, json={
            "video_id": video_id, "title": "T", "access_type": "free", "status": "draft",
            "sync_provider_metadata": True, **extra}).get_json()["video"]
    assert bring("a" * 32, poster="/api/v1/uploads/thumb_1.jpg")["poster"] == "/api/v1/uploads/thumb_1.jpg"
    assert bring("b" * 32)["poster"] == "https://host.test/p.jpg"


@pytest.mark.parametrize("when", ["never", "while packaging", "while cutting"])
def test_a_picture_chosen_while_the_video_is_processed_stays(app, folder, monkeypatch, tmp_path, when):
    source = tmp_path / "in.mp4"
    source.write_bytes(b"x")
    vid = Lesson.query.first().id
    Lesson.query.filter_by(id=vid).update({"poster": None})
    db.session.commit()

    def choose():
        with db.engine.begin() as other:  # somebody else's request
            other.execute(db.update(Lesson).where(Lesson.id == vid).values(poster="/api/v1/uploads/mine.jpg"))

    monkeypatch.setattr(local_video, "package", lambda *_: choose() if when == "while packaging" else None)
    monkeypatch.setattr(local_video, "probe_duration_minutes", lambda *_: None)
    monkeypatch.setattr(local_video, "grab_poster", lambda s, d, name: (choose() if when == "while cutting" else None, name)[1])
    monkeypatch.setattr(local_video, "grab_tall_poster", lambda s, d, name: name)
    admin_api._package_local_video(app, vid, str(source))
    db.session.expire_all()
    row = db.session.get(Lesson, vid)
    assert row.local_status == "ready", row.local_error
    if when == "never":
        assert row.poster.startswith(f"/api/v1/uploads/video_{vid}_") and "/tall_video_" in row.poster_tall
    else:
        assert row.poster == "/api/v1/uploads/mine.jpg" and row.poster_tall is None
