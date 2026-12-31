"""Draws the certificates' fixed artwork into app/assets/certificate/ (milestone 61).

    python tools/certificate_art.py --chromium <headless chromium>

Run by hand when the design changes; the server only ever reads the finished picture and
writes the learner's details on it (app/services/certificate_sheet.py).

A4 at 300 dpi. The ornament is guilloche, the woven linework of banknotes and share
certificates, plotted from its equations rather than drawn, in flat colour: no gradients, no
shadows, no metal effects.

Two sheets, so nobody has to read one to know which it is. Passing the exam is the navy sheet
with a gold woven border. Finishing a course is the light one, ruled in blue with a single
running wave.
"""
import argparse
import base64
import io
import math
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parents[1] / "app" / "assets" / "certificate"
ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "brand_identity" / "Logo " / "PNG"
WEB = ROOT / "frontend" / "web" / "public" / "brand" / "certificate"
W, H = 2480, 3508
GOLD = "#D6B25E"
THEMES = {
    "achievement": {"ground": "#131D45", "line": GOLD, "logo": "#FFFFFF", "ring": "#5B74C9", "ring_opacity": 0.34},
    "completion": {"ground": "#FBFAF6", "line": "#3048A0", "logo": "#3048A0", "ring": "#3048A0", "ring_opacity": 0.15},
}
TAU = 2 * math.pi


def path(points, close=False):
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return d + ("Z" if close else "")


def ring(cx, cy, radius, depth, waves, strands, colour, width, opacity, scallops=0):
    """A woven ring: one wave repeated at even phases, so it is the same all the way round.
    `scallops` swells it into petals."""
    out = []
    for s in range(strands):
        pts = []
        for i in range(2881):
            t = TAU * i / 2880
            swell = 0.55 + 0.45 * math.cos(scallops * t) if scallops else 1
            r = radius + depth * swell * math.cos(waves * t + TAU * s / strands)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        out.append(f'<path d="{path(pts, True)}"/>')
    return f'<g fill="none" stroke="{colour}" stroke-width="{width}" opacity="{opacity}">{"".join(out)}</g>'


def band(x, y, length, depth, periods, vertical=False):
    """One side of the border: two families of sines crossing, so the weave has eyes."""
    out = []
    for family in (1, -1):
        for s in range(5):
            pts = []
            for i in range(int(length / 4) + 1):
                u = i * 4 / length
                a = depth / 2 * (0.62 + 0.38 * math.cos(TAU * periods * u / 2))
                v = family * a * math.sin(TAU * periods * u + s * math.pi / 5)
                p = (x + u * length, y + v)
                pts.append((y + v, x + u * length) if vertical else p)
            out.append(f'<path d="{path(pts)}"/>')
    return "".join(out)


def rules(insets):
    return "".join(f'<rect x="{m}" y="{m}" width="{W - 2 * m}" height="{H - 2 * m}" stroke-width="{w}"/>'
                   for m, w in insets)


def woven_frame(ground, line):
    o, i = 118, 214           # outer and inner rule, from the edge of the sheet
    mid, depth = (o + i) / 2, i - o - 26
    weave = "".join([band(i, y, W - 2 * i, depth, 26) for y in (mid, H - mid)]
                    + [band(i, x, H - 2 * i, depth, 38, vertical=True) for x in (mid, W - mid)])
    corners = []
    half = (i - o) / 2
    for x in (mid, W - mid):
        for y in (mid, H - mid):
            corners.append(f'<rect x="{x - half}" y="{y - half}" width="{2 * half}" height="{2 * half}" '
                           f'fill="{ground}" stroke="{line}" stroke-width="5"/>')
            corners.append(ring(x, y, half - 20, 11, 9, 4, line, 1.6, 1))
    return (f'<g fill="none" stroke="{line}">{rules(((o - 16, 2), (o, 5), (i, 5), (i + 16, 2)))}</g>'
            f'<g fill="none" stroke="{line}" stroke-width="1.7" opacity=".8">{weave}</g>{"".join(corners)}')


def waved_frame(ground, line):
    """A heavy rule, and inside it one wave of fine lines with round turns at the corners."""
    m, radius, amp, lines = 186, 210, 11, 7
    # Walk the rounded rectangle once, so the wave runs through the corners without a seam.
    sides = [(W - 2 * m - 2 * radius), (H - 2 * m - 2 * radius)]
    arc = math.pi * radius / 2
    total = 2 * sum(sides) + 4 * arc
    waves = round(total / 104)

    def at(u):
        d = u * total
        for k, (x, y, dx, dy, length) in enumerate((
                (m + radius, m, 1, 0, sides[0]), (W - m, m + radius, 0, 1, sides[1]),
                (W - m - radius, H - m, -1, 0, sides[0]), (m, H - m - radius, 0, -1, sides[1]))):
            if d <= length:
                return x + dx * d, y + dy * d, dy, -dx
            d -= length
            if d <= arc:
                cx, cy = ((W - m - radius, m + radius), (W - m - radius, H - m - radius),
                          (m + radius, H - m - radius), (m + radius, m + radius))[k]
                a = -math.pi / 2 + k * math.pi / 2 + d / radius
                return cx + radius * math.cos(a), cy + radius * math.sin(a), math.cos(a), math.sin(a)
            d -= arc
        return at(0)

    out = []
    for s in range(lines):
        pts = []
        for k in range(6000):
            u = k / 6000
            x, y, nx, ny = at(u)
            v = (s - (lines - 1) / 2) * 5.2 + amp * math.sin(TAU * waves * u)
            pts.append((x + nx * v, y + ny * v))
        out.append(f'<path d="{path(pts, True)}"/>')
    return (f'<g fill="none" stroke="{line}">{rules(((100, 14), (126, 2)))}</g>'
            f'<g fill="none" stroke="{line}" stroke-width="1.8" opacity=".62">{"".join(out)}</g>')


def ring_text(cx, cy, r, text, size, colour, top=True, spacing=10):
    rid = f"r{int(cx)}{int(cy)}{int(top)}"
    sweep, y0 = (1, cy) if top else (0, cy)
    return (f'<path id="{rid}" fill="none" d="M{cx - r} {y0}A{r} {r} 0 0 {sweep} {cx + r} {y0}"/>'
            f'<text font-family="BaytaraLatin" font-size="{size}" letter-spacing="{spacing}" fill="{colour}" text-anchor="middle">'
            f'<textPath href="#{rid}" startOffset="50%">{text}</textPath></text>')


def seal(cx, cy, inside, ground, line):
    """Both seals are the same instrument; only what is written in them differs."""
    R = 208
    edge = [(cx + (R + 7 * math.cos(72 * t)) * math.cos(t), cy + (R + 7 * math.cos(72 * t)) * math.sin(t))
            for t in (TAU * k / 2160 for k in range(2160))]
    return (f'<path d="{path(edge, True)}" fill="{ground}" stroke="{line}" stroke-width="4"/>'
            f'<g fill="none" stroke="{line}"><circle cx="{cx}" cy="{cy}" r="{R - 20}" stroke-width="2"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{R - 72}" stroke-width="2"/></g>{inside}')


def data_uri(image):
    out = io.BytesIO()
    image.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def tint(image, colour):
    """The mark as one flat colour, from its own transparency."""
    alpha = image.convert("RGBA").getchannel("A")
    flat = Image.new("RGBA", image.size, colour)
    flat.putalpha(alpha)
    return flat.crop(alpha.getbbox())


def mark():
    return Image.open(ROOT / "mobile_app/assets/brand/icon_adaptive_foreground.png")


def svg(theme):
    ground, line = theme["ground"], theme["line"]
    face = lambda name, data: (  # noqa: E731
        f'@font-face{{font-family:"{name}";src:url(data:font/otf;base64,{base64.b64encode(data).decode()})}}')
    # Read from the brand kit: its licence does not allow more copies of the font files.
    with zipfile.ZipFile(ROOT / "brand_identity/Fonts/Arabic/Thmanyah.zip") as kit:
        serif = kit.read("thmanyah typeface/thmanyahserifdisplay/otf/thmanyahserifdisplay-Bold.otf")
    stolzl = (ROOT / "frontend/web/public/fonts/stolzl_medium.otf").read_bytes()
    logo = tint(Image.open(BRAND / "White.png"), theme["logo"])
    fox = tint(mark(), line)
    lw = 720
    lh = lw * logo.height / logo.width
    cx, sy = W / 2, 2975
    left, right = 560, W - 560
    mw = 118
    mh = mw * fox.height / fox.width
    ar = lambda x, y, size, text, font="BaytaraSerif": (  # noqa: E731
        f'<text x="{x}" y="{y}" direction="rtl" text-anchor="middle" font-family="{font}" font-size="{size}" fill="{line}">{text}</text>')
    platform = (ring_text(left, sy, 152, "BAYTARA PLATFORM", 33, line, True, 7)
                + ring_text(left, sy, 176, "CERTIFIED", 33, line, False, 9)
                + ar(left, sy - 58, 40, "منصة بيطرة")
                + f'<image href="{data_uri(fox)}" x="{left - mw / 2}" y="{sy - 40}" width="{mw}" height="{mh}"/>'
                + ar(left, sy + 96, 36, "شهادة موثقة")
                + "".join(f'<circle cx="{left + d * 162}" cy="{sy + 8}" r="6" fill="{line}"/>' for d in (-1, 1)))
    verified = (ring(right, sy, 162, 22, 24, 6, line, 1.6, 0.9)
                + ar(right, sy + 14, 104, "موثق")
                + f'<text x="{right + 3}" y="{sy + 72}" text-anchor="middle" font-family="BaytaraLatin" font-size="32" letter-spacing="6" fill="{line}">VERIFIED</text>')
    if theme is THEMES["achievement"]:
        border = woven_frame(ground, line)
        behind = (ring(cx, 1610, 830, 118, 36, 8, theme["ring"], 1.6, theme["ring_opacity"], scallops=18)
                  + ring(cx, 1610, 640, 44, 60, 6, theme["ring"], 1.6, theme["ring_opacity"] * 0.65))
    else:
        border = waved_frame(ground, line)
        behind = ring(cx, 1610, 720, 210, 14, 16, theme["ring"], 1.6, theme["ring_opacity"])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<style>{face("BaytaraSerif", serif)}{face("BaytaraLatin", stolzl)}</style>
<rect width="{W}" height="{H}" fill="{ground}"/>
{behind}
{border}
<image href="{data_uri(logo)}" x="{cx - lw / 2}" y="356" width="{lw}" height="{lh}"/>
{seal(left, sy, platform, ground, line)}{seal(right, sy, verified, ground, line)}
</svg>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", required=True)
    args = parser.parse_args()
    # The mark on its own, for the middle of the QR code.
    fox = tint(mark(), "#131D45")
    fox.resize((400, round(400 * fox.height / fox.width)), Image.LANCZOS).save(HERE / "mark.png", optimize=True)
    for name, theme in THEMES.items():
        with tempfile.TemporaryDirectory() as tmp:
            page, shot = Path(tmp) / "art.html", Path(tmp) / "art.png"
            page.write_text(f"<!doctype html><meta charset=utf-8><style>*{{margin:0}}svg{{display:block}}</style>{svg(theme)}",
                            encoding="utf-8")
            subprocess.run([args.chromium, "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                            f"--window-size={W},{H}", "--virtual-time-budget=4000", f"--screenshot={shot}",
                            page.as_uri()], check=True, capture_output=True)
            # A handful of colours each; a palette keeps the file a fifth of the size.
            Image.open(shot).convert("RGB").quantize(64, dither=Image.Dither.NONE).save(HERE / f"{name}.png", optimize=True)
        print(name, (HERE / f"{name}.png").stat().st_size)
        # The verification page wears the same seal and the same border as the certificate.
        with Image.open(HERE / f"{name}.png") as sheet:
            x, y, r = W - 560, 2975, 222
            sheet.convert("RGB").crop((x - r, y - r, x + r, y + r)).quantize(64).save(WEB / f"seal-{name}.png", optimize=True)
    gold, blue = (THEMES[k]["line"] for k in ("achievement", "completion"))
    (WEB / "weave-achievement.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="36" viewBox="0 0 160 72"><g fill="none" stroke="{gold}" '
        f'stroke-width="1.8">{band(0, 36, 160, 66, 2)}</g></svg>')
    waves = "".join('<path d="' + path([(x, 36 + (s - 3) * 6 + 12 * math.sin(TAU * x / 104)) for x in range(0, 105, 2)]) + '"/>'
                    for s in range(7))
    (WEB / "weave-completion.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="52" height="36" viewBox="0 0 104 72"><g fill="none" stroke="{blue}" '
        f'stroke-width="2" opacity=".7">{waves}</g></svg>')


if __name__ == "__main__":
    main()
