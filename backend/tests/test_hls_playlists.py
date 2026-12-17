"""The playlists of self-hosted videos, as Apple's player needs them.

On 2026-12-17 no self-hosted video played on an iPhone: the master playlist said
`RESOLUTION=x480`, and AVPlayer refuses a playlist with a malformed attribute.
"""
import re
import shutil
import subprocess

import pytest

from app import create_app
from app.api.v1.local_hls import issue_token
from app.config import BaseConfig
from app.services import local_video

# The attribute list of EXT-X-STREAM-INF, RFC 8216 4.2: a resolution is <width>x<height>.
STREAM_INF = re.compile(r"#EXT-X-STREAM-INF:BANDWIDTH=\d+(,RESOLUTION=\d+x\d+)?$")


@pytest.fixture
def app(tmp_path):
    config = type("HlsConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": "sqlite://", "TESTING": True,
        "LOCAL_VIDEO_DIR": str(tmp_path / "videos")})
    return create_app(config)


def _served(app, path="master.m3u8", lesson=7):
    with app.app_context():
        token = issue_token(lesson, 1, "session")
    response = app.test_client().get(f"/api/v1/video/hls/{lesson}/{path}?t={token}")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.apple.mpegurl"
    return response.get_data(as_text=True).splitlines()


def _well_formed(lines):
    variants = [l for l in lines if l.startswith("#EXT-X-STREAM-INF")]
    return len(variants) == 2 and all(STREAM_INF.match(l) for l in variants)


def test_a_video_packaged_before_the_fix_is_served_well_formed(app):
    with app.app_context():
        folder = local_video.lesson_dir(app, 7)
    folder.mkdir(parents=True)
    (folder / "master.m3u8").write_text(
        "#EXTM3U\n#EXT-X-VERSION:3\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=1296000,RESOLUTION=x480\n480p/index.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=2628000,RESOLUTION=x720\n720p/index.m3u8\n")
    lines = _served(app)
    assert _well_formed(lines), lines
    assert [l.split("?")[0] for l in lines if not l.startswith("#")] == [
        "/api/v1/video/hls/7/480p/index.m3u8", "/api/v1/video/hls/7/720p/index.m3u8"]


@pytest.mark.parametrize("minutes,hours", [(5, 1), (55, 5.5), (120, 12), (None, 12)])
def test_a_long_lecture_is_given_the_time_it_needs(monkeypatch, tmp_path, minutes, hours):
    monkeypatch.setattr(local_video, "probe_duration_minutes", lambda path: minutes)
    given = {}

    def run(cmd, **kwargs):
        given.update(kwargs)

    monkeypatch.setattr(local_video.subprocess, "run", run)
    local_video.package(tmp_path / "lecture.mp4", tmp_path / "out")
    assert given["timeout"] == hours * 3600


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_newly_packaged_video_is_well_formed_on_disk(app, tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=320x240:rate=15:duration=1", str(clip)], check=True)
    with app.app_context():
        master = local_video.package(clip, local_video.lesson_dir(app, 7))
    assert _well_formed(master.read_text().splitlines())
    assert "#EXT-X-ENDLIST" in _served(app, "480p/index.m3u8")
