"""The certificate as a picture and as a PDF (milestone 61).

One drawing for everything: what the website shows, what «تحميل PDF» saves, what the app
shows and what gets posted on Facebook are the same sheet. It is drawn here rather than
printed by the browser because phones print a web page badly or not at all.

Two sheets that cannot be mistaken for each other, navy and gold for passing the exam, light
and blue for finishing the course, and each in two versions, one mainly Arabic and one mainly
English. The ornament is a finished picture (tools/certificate_art.py); this writes the
learner's details on it. Arabic is shaped by Raqm, which Pillow's Linux wheels carry.
"""
import io
import re
import threading
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import brand_qr

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "certificate"
# The brand kit itself, not a copy: the typeface's licence does not allow spreading its files.
REPO = Path(__file__).resolve().parents[3]
FONT_KIT = REPO / "brand_identity" / "Fonts" / "Arabic" / "Thmanyah.zip"
LATIN_FONT = REPO / "frontend" / "web" / "public" / "fonts" / "stolzl_medium.otf"
W, H = 2480, 3508  # A4 at 300 dpi
TEXT_WIDTH = 1780
ARABIC = re.compile(r"[ء-ي]")
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر",
          "أكتوبر", "نوفمبر", "ديسمبر")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December")
LOOKS = {  # by whether an exam was passed
    True: {"art": "achievement.png", "title": "#D6B25E", "name": "#FFFFFF", "soft": "#C9D1EC", "course": "#D6B25E"},
    False: {"art": "completion.png", "title": "#3048A0", "name": "#1E2A5E", "soft": "#5A6180", "course": "#3048A0"},
}
WORDS = {
    "ar": {True: ("شهادة اجتياز", "لاجتياز اختبار دورة"), False: ("شهادة إتمام", "لإتمام دورة"),
           "to": "تُمنح هذه الشهادة إلى", "teacher": "المحاضر", "date": "تاريخ الإصدار", "serial": "رقم الشهادة", "basis": "أساس المنح",
           # What it was given for, said as a fact beside the date rather than as a footnote.
           "more": "و{n} مهارات أخرى مذكورة في صفحة التحقق",
           "given": {True: "اجتياز الاختبار النهائي", False: "حضور جميع المحاضرات"},
           "skills": "المهارات الإكلينيكية المكتسبة", "scan": "امسح الرمز للتأكد من صحة الشهادة"},
    "en": {True: ("Certificate of Achievement", "for passing the final exam of"),
           False: ("Certificate of Completion", "for completing the course"),
           "to": "This certificate is awarded to", "teacher": "Instructor", "date": "Date of issue", "serial": "Certificate No.", "basis": "Awarded for",
           "more": "and {n} more, listed on the verification page",
           "given": {True: "Passing the final exam", False: "Full course attendance"},
           "skills": "Acquired Clinical Competencies", "scan": "Scan to verify this certificate"},
}
_EASTERN = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

# One sheet at a time: each is 26 MB while it is being drawn.
_drawing = threading.Lock()


@lru_cache(maxsize=None)
def _font_file(family, weight):
    with zipfile.ZipFile(FONT_KIT) as kit:
        return kit.read(f"thmanyah typeface/{family}/otf/{family}-{weight}.otf")


@lru_cache(maxsize=64)
def _font(family, weight, size):
    return ImageFont.truetype(io.BytesIO(_font_file(family, weight)), size, layout_engine=ImageFont.Layout.RAQM)


@lru_cache(maxsize=16)
def _latin(size):
    return ImageFont.truetype(str(LATIN_FONT), size, layout_engine=ImageFont.Layout.BASIC)


def arabic_date(moment):
    # An en space before the year: the typeface sets the figures tight against the month.
    return f"{moment.day} {MONTHS[moment.month - 1]}\u2002{moment.year}".translate(_EASTERN)


def _lines(draw, text, font, width):
    """Greedy wrap, then evened out: two lines of like length read as a title, a long line
    over one stray word does not."""
    words = text.split()
    fits = lambda items, limit: draw.textlength(" ".join(items), font=font) <= limit  # noqa: E731

    def wrap(limit):
        rows, row = [], []
        for word in words:
            if row and not fits(row + [word], limit):
                rows.append(row)
                row = []
            row.append(word)
        return rows + [row]

    rows = wrap(width)
    if len(rows) > 1:
        for limit in range(int(width * 0.5), int(width), 20):
            even = wrap(limit)
            if len(even) == len(rows) and all(fits(r, width) for r in even):
                return [" ".join(r) for r in even]
    return [" ".join(r) for r in rows]


def _block(draw, y, text, family, weight, size, fill, *, lead=1.24, max_lines=1, smallest=60):
    """Centred text from `y` down, made smaller until it fits. Returns where it ended."""
    while True:
        font = _font(family, weight, size)
        rows = _lines(draw, text, font, TEXT_WIDTH)
        if (len(rows) <= max_lines and all(draw.textlength(r, font=font) <= TEXT_WIDTH for r in rows)) or size <= smallest:
            break
        size -= 6
    direction = "rtl" if ARABIC.search(text) else "ltr"
    for row in rows:
        draw.text((W / 2, y + size * lead / 2), row, font=font, fill=fill, anchor="mm", direction=direction)
        y += size * lead
    return y


def english_date(moment):
    return f"{moment.day} {MONTHS_EN[moment.month - 1]} {moment.year}"


def skill_titles(competencies):
    """The name of each competency, without the explanation after the colon: a certificate has
    room for what was learned, and its verification page for the whole of it."""
    return [t for t in (str(c).split(":", 1)[0].strip().rstrip(".") for c in competencies or []) if t]


def _shortened(d, text, font, width):
    if d.textlength(text, font=font) <= width:
        return text
    words = text.split()
    while len(words) > 1 and d.textlength(" ".join(words) + "…", font=font) > width:
        words.pop()
    return " ".join(words).rstrip(" ,;&-") + "…"


def _skills(d, top, bottom, words, items, look):
    """A ruled heading over the list. One column up to six, two up to twelve; past that the
    certificate says how many more there are, and its verification page lists every one."""
    more = 0
    if len(items) > 12:
        more = len(items) - 10
        items = items[:10]
    columns = 1 if len(items) <= 6 else 2
    rows = -(-len(items) // columns)
    room = bottom - top - 92 - (62 if more else 0)
    gutter, dot = 70, 52
    column = (1860 - gutter * (columns - 1)) / columns - dot
    size = 56 if columns == 1 else 46
    while True:
        font = _font("thmanyahsans", "Medium", size)
        step = size * 1.42
        widest = max(d.textlength(t, font=font) for t in items)
        if (widest <= column and step * rows <= room) or size <= 34:
            break
        size -= 2
    step = min(step, room / rows)
    items = [_shortened(d, t, font, column) for t in items]
    widest = max(d.textlength(t, font=font) for t in items)

    y = top + max(0, (room - step * rows) / 2) + 30
    heading = words["skills"]
    head = _font("thmanyahsans", "Medium", 54)
    half = d.textlength(heading, font=head) / 2 + 44
    d.text((W / 2, y), heading, font=head, fill=look["title"], anchor="mm", direction="rtl" if ARABIC.search(heading) else "ltr")
    for sign in (-1, 1):
        d.line((W / 2 + sign * half, y, W / 2 + sign * (half + 250), y), fill=look["title"], width=2)
    y += 62 + step / 2

    # One edge to a column, on the side the list is read from, and the whole block centred.
    # An Arabic list starts from the right: its dots, its text and its first column.
    arabic = all(ARABIC.search(t) for t in items)
    pitch = widest + dot + gutter
    x0 = W / 2 - (pitch * columns - gutter) / 2
    for k, item in enumerate(items):
        x, line = x0 + pitch * (k // rows), y + step * (k % rows)
        if arabic:
            x = W - x
            d.ellipse((x - 14, line - 7, x, line + 7), fill=look["title"])
            d.text((x - dot, line), item, font=font, fill=look["name"], anchor="rm", direction="rtl")
            continue
        d.ellipse((x, line - 7, x + 14, line + 7), fill=look["title"])
        d.text((x + dot, line), item, font=font, fill=look["name"], anchor="lm",
               direction="rtl" if ARABIC.search(item) and not re.search("[A-Za-z]", item) else "ltr")
    if more:
        text = words["more"].format(n=str(more).translate(_EASTERN) if words is WORDS["ar"] else more)
        if more > 10:  # Arabic counts eleven and up in the singular
            text = text.replace("مهارات أخرى", "مهارة أخرى")
        d.text((W / 2, y + step * rows + 14), text, font=_font("thmanyahsans", "Regular", 42), fill=look["soft"],
               anchor="mm", direction="rtl" if ARABIC.search(text) else "ltr")


def _teacher(d, y, caption, name, look, rtl, size):
    """«المحاضر: ...» on one centred line, the caption quieter than the name. Returns its end."""
    sans = "thmanyahsans"
    while True:
        quiet, strong = _font(sans, "Regular", size), _font(sans, "Bold", size)
        parts = d.textlength(caption, font=quiet), d.textlength(name, font=strong)
        if sum(parts) + 24 <= TEXT_WIDTH or size <= 40:
            break
        size -= 2
    name = _shortened(d, name, strong, TEXT_WIDTH - parts[0] - 24)
    half = (parts[0] + 24 + d.textlength(name, font=strong)) / 2
    line, side = y + size * 0.7, 1 if rtl else -1
    d.text((W / 2 + side * half, line), caption, font=quiet, fill=look["soft"], anchor="rm" if rtl else "lm",
           direction="rtl" if rtl else "ltr")
    d.text((W / 2 - side * half, line), name, font=strong, fill=look["name"], anchor="lm" if rtl else "rm",
           direction="rtl" if ARABIC.search(name) else "ltr")
    return y + size * 1.4


def _spaced(d, x, y, text, font, gap, fill):
    """Letter by letter, evenly let out: how a reference number is set."""
    width = sum(d.textlength(c, font=font) for c in text) + gap * (len(text) - 1)
    x -= width / 2
    for c in text:
        d.text((x, y), c, font=font, fill=fill, anchor="lm")
        x += d.textlength(c, font=font) + gap


def _record(d, y, cells, look, lang):
    """The certificate's particulars, as a register sets them: a caption over each, ruled off
    above and below, a hairline between. Read from the right in Arabic."""
    width = 1860
    each = width / len(cells)
    left = W / 2 - width / 2
    for line in (y - 92, y + 92):
        d.line((left, line, left + width, line), fill=look["title"], width=2)
    if lang == "ar":
        cells = cells[::-1]
    for k, (caption, value) in enumerate(cells):
        x = left + each * (k + 0.5)
        if k:
            d.line((left + each * k, y - 52, left + each * k, y + 52), fill=look["title"], width=2)
        d.text((x, y - 38), caption, font=_font("thmanyahsans", "Regular", 40), fill=look["soft"], anchor="mm",
               direction="rtl" if ARABIC.search(caption) else "ltr")
        if re.fullmatch(r"[A-Z0-9-]+", value):
            _spaced(d, x, y + 34, value, _latin(47), 3.5, look["name"])
            continue
        size = 54
        while d.textlength(value, font=_font("thmanyahsans", "Medium", size)) > each - 60:
            size -= 2
        d.text((x, y + 32), value, font=_font("thmanyahsans", "Medium", size), fill=look["name"], anchor="mm",
               direction="rtl" if ARABIC.search(value) else "ltr")


def draw(sheet, lang="ar"):
    """`sheet`: passed, names {ar, en}, course, course_ar, teacher {ar, en}, skills, serial, issued_at, url."""
    look, words, passed = LOOKS[bool(sheet["passed"])], WORDS[lang], bool(sheet["passed"])
    with Image.open(ASSETS / look["art"]) as art:
        image = art.convert("RGB")
    d = ImageDraw.Draw(image)
    serif, sans = "thmanyahserifdisplay", "thmanyahsans"
    title, action = words[passed]
    skills = skill_titles(sheet.get("skills"))
    # With a list to carry, everything above it sits closer; without one it can breathe.
    tight = bool(skills)

    _block(d, 652 if tight else 775, title, serif, "Bold", (196 if tight else 226) if lang == "ar" else (134 if tight else 142),
           look["title"], lead=1.24 if lang == "ar" else 1.9)
    y = _block(d, 932 if tight else 1104, words["to"], sans, "Regular", 60 if tight else 70, look["soft"])

    # The version's own language first; the other spelling, when there is one, beneath it.
    names = [n for n in (sheet["names"][lang], sheet["names"]["en" if lang == "ar" else "ar"]) if n]
    y += 6 if len(names) > 1 or tight else 70
    for i, name in enumerate(names):
        arabic = bool(ARABIC.search(name))
        size = (150 if arabic else 132) if i == 0 else (98 if lang == "ar" else 88)
        if not tight:
            size = round(size * 1.18)
        # Arabic letters hang lower than Latin ones, so the next line keeps further off.
        y = _block(d, y, name, serif, "Bold", size, look["name"], smallest=72, lead=1.5 if arabic else 1.3)

    y = _block(d, y + (22 if tight else 60), action, sans, "Regular", 60 if tight else 70, look["soft"])
    course, local = sheet["course"], sheet.get("course_ar")
    course = course if ARABIC.search(course) else course.upper()
    size = 108 if tight else 124
    if len(_lines(d, course, _font(serif, "Bold", size), TEXT_WIDTH)) > 2:
        size -= 14
    y = _block(d, y + 14, course, serif, "Bold", size, look["course"], lead=1.2, max_lines=3, smallest=66)
    if lang == "ar" and local and local != sheet["course"]:
        y = _block(d, y + 8, local, sans, "Medium", 58 if tight else 68, look["name"], lead=1.4, max_lines=2, smallest=46)
    teacher = (sheet.get("teacher") or {}).get(lang)
    if teacher:
        y = _teacher(d, y + 16, words["teacher"] + ":", teacher, look, lang == "ar", 58 if tight else 68)
    if skills:
        _skills(d, y + 26, 2385, words, skills, look)

    date = arabic_date(sheet["issued_at"]) if lang == "ar" else english_date(sheet["issued_at"])
    _record(d, 2500, [(words["date"], date), (words["basis"], words["given"][passed]),
                      (words["serial"], sheet["serial"])], look, lang)

    side, pad, cy = 372, 38, 2925
    x0, y0 = W // 2 - side // 2, cy - side // 2
    d.rounded_rectangle((x0 - pad, y0 - pad, x0 + side + pad, y0 + side + pad), radius=34, fill="white",
                        outline=None if passed else look["title"], width=0 if passed else 4)
    image.paste(brand_qr.draw(sheet["url"], side), (x0, y0))
    d.text((W / 2, cy + side / 2 + pad + 62), words["scan"], font=_font(sans, "Regular", 44),
           fill=look["soft"], anchor="mm", direction="rtl" if lang == "ar" else "ltr")
    return image


def render(sheet, kind, lang="ar"):
    """The finished file. `kind`: pdf (to print), png (to share) or jpg (for a screen)."""
    out = io.BytesIO()
    with _drawing:
        image = draw(sheet, lang)
        if kind == "pdf":
            image.save(out, "PDF", resolution=300, quality=94, title=sheet["serial"], author="Baytara")
        elif kind == "png":
            image.resize((1653, 2339), Image.LANCZOS).save(out, "PNG")
        else:
            image.resize((1240, 1754), Image.LANCZOS).save(out, "JPEG", quality=88)
    return out.getvalue()
