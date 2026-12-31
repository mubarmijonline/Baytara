"""Self-hosted video: package an upload into AES-128 encrypted HLS on this machine.

Delivery differs from VdoCipher, the rules do not. A local video still passes through
`POST /api/v1/video/playback`, so enrollment, device binding, the concurrent-stream limit,
the browser policy and both watermarks apply exactly as before. What changes is that the
segments and the AES key come from this server, behind a short-lived signed token.

Honest limit, stated where the code lives: this is NOT DRM. The AES key reaches the browser
in the clear over HTTPS, so a determined viewer can decrypt the stream, and the picture is
capturable in every browser. It is a real barrier to casual copying and to hotlinking; it is
not a substitute for Widevine/FairPlay. See docs/SELF_HOSTED_VIDEO.md.
"""
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path

RENDITIONS = (
    # name, height, video bitrate, audio bitrate — 720p is the sweet spot for lectures
    ("480p", 480, "1200k", "96k"),
    ("720p", 720, "2500k", "128k"),
)


def video_root(app):
    return Path(app.config["LOCAL_VIDEO_DIR"])


def lesson_dir(app, lesson_id):
    return video_root(app) / str(lesson_id)


def packaged_duration_seconds(app, lesson_id):
    """The exact length of a packaged video, from its own playlist (the #EXTINF segment
    durations), or None when it is not packaged. Whole minutes are fine for a catalogue
    card, not for deciding where a video ends: a 47-second clip stored as "1 minute" could
    never be completed, and resumed itself at its own end (app report, 2026-12-08)."""
    for playlist in sorted(lesson_dir(app, lesson_id).glob("*/index.m3u8")):
        try:
            total = sum(float(line.split(":", 1)[1].split(",", 1)[0])
                        for line in playlist.read_text().splitlines() if line.startswith("#EXTINF:"))
        except (OSError, ValueError):
            continue
        if total > 0:
            return int(round(total))
    return None


def probe_duration_minutes(path):
    """Video length in whole minutes, or None when ffprobe cannot tell."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            check=True, capture_output=True, text=True, timeout=60,
        ).stdout.strip()
        return max(1, round(float(out) / 60))
    except Exception:  # noqa: BLE001 - duration is cosmetic, never fail the upload for it
        return None


def packaging_timeout(source_path):
    """Seconds ffmpeg may take before it is taken for stuck, never for slow.

    It was a flat hour, and this machine works at about the speed of the video, so every
    lecture over some 55 minutes failed at its sixtieth minute (2026-12-16). Six times the
    length leaves room for a busy day; a file that will not say its length gets twelve hours.
    """
    minutes = probe_duration_minutes(source_path)
    return max(60, minutes * 6) * 60 if minutes else 12 * 60 * 60


def package(source_path, target_dir):
    """Transcode to encrypted HLS. Returns the master playlist path.

    The key file stays on disk next to the segments but is NEVER served from disk — only
    `GET /api/v1/video/hls/<id>/key` hands it out, and only to an entitled session.
    """
    target = Path(target_dir)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    key = secrets.token_bytes(16)
    key_path = target / "enc.key"
    key_path.write_bytes(key)
    os.chmod(key_path, 0o600)

    # ffmpeg writes this URI into every playlist; the serving endpoint rewrites it to the
    # API path plus the caller's token, so a playlist on disk points nowhere useful.
    info_path = target / "enc.keyinfo"
    info_path.write_text(f"key\n{key_path}\n")
    os.chmod(info_path, 0o600)

    # One command, one decode, both renditions. Encoding them in separate runs read and
    # decoded the source twice, which on a two-core box shared with everything else on
    # this machine is the difference between minutes and hours.
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(source_path)]
    split = ["[0:v]split=%d%s" % (len(RENDITIONS), "".join(f"[v{i}]" for i in range(len(RENDITIONS))))]
    for i, (name, height, _v, _a) in enumerate(RENDITIONS):
        split.append(f"[v{i}]scale=-2:{height}[out{i}]")
    cmd += ["-filter_complex", ";".join(split)]

    master_lines = ["#EXTM3U", "#EXT-X-VERSION:3"]
    for i, (name, height, v_rate, a_rate) in enumerate(RENDITIONS):
        out_dir = target / name
        out_dir.mkdir(exist_ok=True)
        cmd += [
            "-map", f"[out{i}]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-b:v", v_rate,
            "-c:a", "aac", "-b:a", a_rate,
            "-hls_time", "6",
            "-hls_playlist_type", "vod",
            "-hls_key_info_file", str(info_path),
            "-hls_segment_filename", str(out_dir / "seg_%04d.ts"),
            str(out_dir / "index.m3u8"),
        ]
        bandwidth = int(v_rate.rstrip("k")) * 1000 + int(a_rate.rstrip("k")) * 1000
        # No RESOLUTION: it is optional, the width depends on the source, and Apple's player
        # refuses the whole playlist over a malformed one (see api/v1/local_hls.py).
        master_lines.append(f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth}")
        master_lines.append(f"{name}/index.m3u8")

    subprocess.run(cmd, check=True, capture_output=True, timeout=packaging_timeout(source_path))

    info_path.unlink(missing_ok=True)  # keeps the key path off disk in a readable file
    master = target / "master.m3u8"
    master.write_text("\n".join(master_lines) + "\n")
    return master


def read_key(app, lesson_id):
    path = lesson_dir(app, lesson_id) / "enc.key"
    return path.read_bytes() if path.exists() else None


def delete(app, lesson_id):
    shutil.rmtree(lesson_dir(app, lesson_id), ignore_errors=True)


def usage(app, lesson_ids=None):
    """How much disk the self-hosted videos take, per video and in total.

    Walks the packaged directories rather than trusting the database: what matters to an
    admin deciding whether to upload another lecture is what is actually on the disk,
    including any directory left behind by a failed packaging run.

    ponytail: os.walk on a few hundred directories, called from one admin screen. Cache
    it in Redis the day the dashboard feels slow, not before.
    """
    root = video_root(app)
    per_video, total = [], 0
    if root.exists():
        for entry in os.scandir(root):
            if not entry.is_dir():
                continue
            size = 0
            for base, _dirs, files in os.walk(entry.path):
                for name in files:
                    try:
                        size += os.path.getsize(os.path.join(base, name))
                    except OSError:  # vanished mid-walk (a delete racing this scan)
                        continue
            total += size
            try:
                lesson_id = int(entry.name)
            except ValueError:
                lesson_id = None  # not one of ours; still counted in the total
            per_video.append({"lesson_id": lesson_id, "bytes": size})

    # Disk figures come from the filesystem holding the videos, which may well be a
    # different mount from the one the database sits on.
    probe = root if root.exists() else root.parent
    try:
        disk = shutil.disk_usage(probe)
        disk_total, disk_free = disk.total, disk.free
    except OSError:
        disk_total = disk_free = None

    per_video.sort(key=lambda row: row["bytes"], reverse=True)
    return {
        "videos_bytes": total,
        "video_count": len(per_video),
        "largest": per_video[:10],
        "disk_total_bytes": disk_total,
        "disk_free_bytes": disk_free,
        "path": str(root),
    }


# Cards are 16:9 and a lot of lecture footage is shot portrait. Cropping to fill cuts
# the speaker's head off, so the frame is fitted whole and the gap filled with the brand
# navy — a letterboxed thumbnail beats a decapitated one.
POSTER_FILTER = (
    "scale=854:480:force_original_aspect_ratio=decrease,"
    "pad=854:480:(ow-iw)/2:(oh-ih)/2:color=0x141E42"
)


def is_upright(path):
    """Whether the picture is taller than it is wide, as it is shown: phones store an upright
    clip lying down with a note to turn it."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height:stream_side_data=rotation", "-of", "json", str(path)],
            check=True, capture_output=True, timeout=60).stdout
        stream = json.loads(out)["streams"][0]
        turned = any(abs(int(float(d.get("rotation", 0)))) % 180 == 90 for d in stream.get("side_data_list", []))
        return (stream["width"] > stream["height"]) if turned else (stream["height"] > stream["width"])
    except Exception:  # noqa: BLE001 - cosmetic, like the poster itself
        return False


def grab_tall_poster(source_path, target_dir, name):
    """The still of an upright video without the navy bars. None for a wide one."""
    if not is_upright(source_path):
        return None
    poster = Path(target_dir) / name
    for seek in (["-ss", "3"], []):
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", *seek, "-i", str(source_path), "-frames:v", "1",
                            "-vf", "scale=-2:'min(960,ih)'", "-q:v", "3", str(poster)],
                           check=True, capture_output=True, timeout=120)
        except Exception:  # noqa: BLE001
            continue
        if poster.exists() and poster.stat().st_size:
            return poster.name
    return None


def grab_poster(source_path, target_dir, name="poster.jpg"):
    """Pull a still out of the video to use as its thumbnail.

    Taken a few seconds in rather than at zero: the first frame of a lecture is very
    often a black fade or a title card mid-dissolve. Returns the file name, or None —
    a missing thumbnail is a cosmetic loss and must never fail an upload.
    """
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)
    poster = target / name
    try:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", str(source_path),
             "-frames:v", "1", "-vf", POSTER_FILTER, "-q:v", "3", str(poster)],
            check=True, capture_output=True, timeout=120,
        )
    except Exception:  # noqa: BLE001
        # A clip shorter than the seek point yields nothing; try the very first frame.
        try:
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-i", str(source_path),
                 "-frames:v", "1", "-vf", POSTER_FILTER, "-q:v", "3", str(poster)],
                check=True, capture_output=True, timeout=120,
            )
        except Exception:  # noqa: BLE001
            return None
    return poster.name if poster.exists() and poster.stat().st_size else None
