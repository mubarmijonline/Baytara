"""Questions for a course exam from a spreadsheet, all at once (client, 2026-12-27).

The examiner writes thirty questions elsewhere and exports them as CSV or Excel. One row per
question: the question, two or more options, the number of the right option, and the
explanation. Header names are matched loosely (case, spaces, underscores, and Arabic or
English), so the export the client sent works as it is:

    Question_No, Section, Question, Option_1..Option_N, Correct_Option_Number,
    Correct_Option_Text, Explanation_And_Source

When the sheet also gives the right option's text, it must match the option the number
points at: a sheet whose numbers drifted from its options would otherwise mark the wrong
answer as right, silently, for every student.

Nothing is saved unless every row is valid; the caller shows the errors and the author fixes
the sheet. Excel is read from the .xlsx zip directly (first sheet, shared strings and inline
strings), so no spreadsheet library is needed.
"""
import csv
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from ..extensions import db
from ..models.exam import MIN_OPTIONS_PER_QUESTION
from . import exam_authoring

MAX_ROWS = 500
MAX_BYTES = 2 * 1024 * 1024

_SPACES = re.compile(r"[\s_\-]+")


def _key(header):
    return _SPACES.sub(" ", str(header or "").strip().lower())


def _is_question(k):
    return k in {"question", "question text", "السؤال", "نص السؤال"}


def _option_number(k):
    m = re.fullmatch(r"(?:option|choice|answer|الاختيار|اختيار|الخيار|خيار)\s*(\d+)", k)
    return int(m.group(1)) if m else None


def _is_correct_number(k):
    return k in {"correct option number", "correct option", "correct", "correct answer number",
                 "رقم الإجابة الصحيحة", "الإجابة الصحيحة", "رقم الاختيار الصحيح"}


def _is_correct_text(k):
    return k in {"correct option text", "correct answer", "correct answer text", "نص الإجابة الصحيحة"}


def _is_explanation(k):
    return k.startswith("explanation") or k in {"rationale", "الشرح", "التبرير", "شرح الإجابة"}


class ImportError_(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _rows_from_csv(raw):
    for encoding in ("utf-8-sig", "cp1256"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ImportError_("unreadable_file")
    return [row for row in csv.reader(io.StringIO(text))]


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _rows_from_xlsx(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        if not sheets:
            raise ImportError_("unreadable_file")
        sheet = ET.fromstring(z.read(sheets[0]))
    except (zipfile.BadZipFile, ET.ParseError, KeyError):
        raise ImportError_("unreadable_file")
    rows = []
    for row in sheet.iter(f"{{{_NS['m']}}}row"):
        cells = {}
        for c in row.findall("m:c", _NS):
            kind = c.get("t")
            if kind == "inlineStr":
                value = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
            else:
                v = c.find("m:v", _NS)
                value = "" if v is None else (v.text or "")
                if kind == "s" and value.isdigit():
                    value = shared[int(value)] if int(value) < len(shared) else ""
                elif value.endswith(".0") and value[:-2].isdigit():
                    value = value[:-2]
            cells[_col_index(c.get("r", "A1"))] = value
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def parse(raw, filename=""):
    """(questions, errors). questions are create_question payloads; errors are
    {"row": n, "error": code} with n the spreadsheet row number (header is row 1)."""
    if not raw:
        raise ImportError_("empty_file")
    if len(raw) > MAX_BYTES:
        raise ImportError_("file_too_large")
    is_xlsx = filename.lower().endswith(".xlsx") or raw[:2] == b"PK"
    rows = _rows_from_xlsx(raw) if is_xlsx else _rows_from_csv(raw)
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        raise ImportError_("no_questions")
    header = [_key(h) for h in rows[0]]
    q_col = next((i for i, k in enumerate(header) if _is_question(k)), None)
    options = sorted((n, i) for i, k in enumerate(header) if (n := _option_number(k)) is not None)
    correct_col = next((i for i, k in enumerate(header) if _is_correct_number(k)), None)
    correct_text_col = next((i for i, k in enumerate(header) if _is_correct_text(k)), None)
    explain_col = next((i for i, k in enumerate(header) if _is_explanation(k)), None)
    if q_col is None or correct_col is None or len(options) < MIN_OPTIONS_PER_QUESTION:
        raise ImportError_("missing_columns")
    if len(rows) - 1 > MAX_ROWS:
        raise ImportError_("too_many_rows")

    def cell(row, i):
        return str(row[i]).strip() if i is not None and i < len(row) else ""

    questions, errors = [], []
    for n, row in enumerate(rows[1:], start=2):
        text = cell(row, q_col)
        opts = [cell(row, i) for _, i in options]
        opts = [o for o in opts if o]
        if not text:
            errors.append({"row": n, "error": "question_text_required"})
            continue
        if len(opts) < MIN_OPTIONS_PER_QUESTION:
            errors.append({"row": n, "error": "at_least_two_options_required"})
            continue
        raw_number = cell(row, correct_col)
        if not raw_number.isdigit() or not 1 <= int(raw_number) <= len(opts):
            errors.append({"row": n, "error": "correct_option_number_invalid"})
            continue
        right = int(raw_number) - 1
        stated = cell(row, correct_text_col)
        if stated and _key(stated) != _key(opts[right]):
            errors.append({"row": n, "error": "correct_option_text_mismatch"})
            continue
        questions.append({
            "text": text,
            "explanation": cell(row, explain_col) or None,
            "options": [{"text": o, "is_correct": i == right} for i, o in enumerate(opts)],
        })
    return questions, errors


def import_into(exam, questions, replace=False):
    """Add the questions to the exam (after its existing ones), or replace them all."""
    if replace:
        for q in list(exam.questions):
            db.session.delete(q)
        db.session.flush()
        db.session.expire(exam, ["questions"])
    start = len(exam.questions)
    for offset, payload in enumerate(questions):
        exam_authoring.create_question(exam, {**payload, "position": start + offset})
    db.session.flush()
    db.session.expire(exam, ["questions"])
    return exam
