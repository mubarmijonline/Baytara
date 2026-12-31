"""A thumbnail somebody chose, made to fit where thumbnails go (milestone 62).

Cards are 16:9 everywhere, and the home page's reels are upright. So an upright picture is kept
twice: whole on the wide card with the brand navy beside it, and at its own shape for the reel.
A wide one is cropped to 16:9 when little is lost, otherwise it is kept whole too.
"""
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

NAVY = "#141E42"
WIDE = (1280, 720)
TALL = (720, 1280)
MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 60_000_000
FORMATS = ("JPEG", "PNG", "WEBP")


class PosterError(ValueError):
    pass


def _save(image, folder, name):
    image.save(Path(folder) / name, "JPEG", quality=88, optimize=True, progressive=True)
    return f"/api/v1/uploads/{name}"


def store(stream, folder):
    """{"poster": url, "poster_tall": url or None} for an uploaded picture."""
    stream.seek(0, 2)
    if stream.tell() > MAX_BYTES:
        raise PosterError("file_too_large")
    stream.seek(0)
    try:
        # Judged by what it is, not by what its name or the browser says.
        with Image.open(stream, formats=FORMATS) as opened:
            if opened.width * opened.height > MAX_PIXELS:
                raise PosterError("file_too_large")
            image = ImageOps.exif_transpose(opened).convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PosterError("unsupported_media_type") from exc
    flat = Image.new("RGB", image.size, NAVY)
    flat.paste(image, mask=image.getchannel("A"))

    Path(folder).mkdir(parents=True, exist_ok=True)
    stem = f"thumb_{uuid.uuid4().hex[:12]}"
    upright = flat.height > flat.width
    if 1.6 <= flat.width / flat.height <= 2:
        wide = ImageOps.fit(flat, WIDE, Image.LANCZOS)
    else:
        wide = ImageOps.pad(flat, WIDE, Image.LANCZOS, color=NAVY)
    urls = {"poster": _save(wide, folder, f"{stem}.jpg"), "poster_tall": None}
    if upright:
        tall = flat if flat.height <= TALL[1] else ImageOps.contain(flat, TALL, Image.LANCZOS)
        urls["poster_tall"] = _save(tall, folder, f"{stem}_tall.jpg")
    return urls


def chosen(url):
    """Whether a poster is ours: picked by somebody, or cut from the video here. The video
    host's own picture never replaces one, and its links die when the video is moved."""
    return bool(url) and str(url).startswith("/api/v1/uploads/")
