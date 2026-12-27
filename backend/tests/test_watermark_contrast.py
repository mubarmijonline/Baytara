"""The watermark reads on white slides and dark ones (client, 2026-12-27).

Two white lines vanished on white slides. One line is dark and one light, and each alone
identifies the account, so a recording of any slide still names the viewer.
"""
from types import SimpleNamespace

from app.services.video_provider import WATERMARK_DARK, WATERMARK_LIGHT, watermark_for


def test_one_dark_and_one_light_line_each_naming_the_account():
    user = SimpleNamespace(id=42, name="Viewer", email="v@example.test", phone="+201000000000")
    lines = watermark_for(user, "10.0.0.1", "abcdef123456")
    colours = {line["color"] for line in lines}
    assert colours == {WATERMARK_DARK, WATERMARK_LIGHT}
    assert all("ID 42" in line["text"] for line in lines)
