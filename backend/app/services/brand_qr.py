"""A QR code in Baytara's own look: the mark in the middle, soft modules, the brand navy.

The mark covers under a tenth of the code. The highest error correction (H) can rebuild
almost a third, so it still reads through a crease or a poor print. The three corner eyes stay
square: they are what a camera finds first, and rounding them stopped one of two decoders
reading the code at all, while the mark and the soft modules cost nothing (tested 2026-12-31).
"""
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw

MARK = Path(__file__).resolve().parents[1] / "assets" / "certificate" / "mark.png"
NAVY, BLUE, WHITE = "#131D45", "#3048A0", "#FFFFFF"


def draw(url, side, quiet=0):
    """A square picture `side` pixels wide, `quiet` modules of white all round included."""
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, border=0)
    code.add_data(url)
    code.make(fit=True)
    grid = code.get_matrix()
    n = len(grid)
    u = 24  # pixels per module while drawing; shrunk once at the end
    image = Image.new("RGB", ((n + 2 * quiet) * u,) * 2, WHITE)
    d = ImageDraw.Draw(image)
    at = lambda k: (k + quiet) * u  # noqa: E731

    eyes = ((0, 0), (0, n - 7), (n - 7, 0))
    in_eye = lambda r, c: any(a <= r < a + 7 and b <= c < b + 7 for a, b in eyes)  # noqa: E731
    dark = lambda r, c: 0 <= r < n and 0 <= c < n and grid[r][c] and not in_eye(r, c)  # noqa: E731
    for r in range(n):
        for c in range(n):
            if not dark(r, c):
                continue
            x, y = at(c), at(r)
            # Rounded where it stands free, square where it meets a neighbour.
            up, down, left, right = dark(r - 1, c), dark(r + 1, c), dark(r, c - 1), dark(r, c + 1)
            d.rounded_rectangle((x, y, x + u - 1, y + u - 1), radius=u * 0.42, fill=NAVY, corners=(
                not (up or left), not (up or right), not (down or right), not (down or left)))
    for a, b in eyes:
        x, y = at(b), at(a)
        d.rectangle((x, y, x + 7 * u - 1, y + 7 * u - 1), fill=NAVY)
        d.rectangle((x + u, y + u, x + 6 * u - 1, y + 6 * u - 1), fill=WHITE)
        d.rectangle((x + 2 * u, y + 2 * u, x + 5 * u - 1, y + 5 * u - 1), fill=BLUE)

    # The mark, on a clear patch that ends on whole modules so none is left half covered.
    patch = max(7, round(n * 0.28)) | 1
    start = at((n - patch) // 2)
    d.rounded_rectangle((start, start, start + patch * u - 1, start + patch * u - 1), radius=u, fill=WHITE)
    with Image.open(MARK) as mark:
        mark = mark.convert("RGBA")
        w = round((patch - 1.2) * u)
        h = round(w * mark.height / mark.width)
        mark = mark.resize((w, h), Image.LANCZOS)
        middle = start + patch * u // 2
        image.paste(mark, (middle - w // 2, middle - h // 2), mark)
    return image.resize((side, side), Image.LANCZOS)
