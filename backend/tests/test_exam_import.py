"""Exam questions from a spreadsheet, all at once (client, 2026-12-27).

The fixture copies the layout of the client's own export (same headers, quoted commas, a
right-answer text column) with made-up questions: the real ones are the courses' answer keys
and this repository is public.
"""
import io
import zipfile
from pathlib import Path

import pytest

from app.extensions import db
from app.models import CourseExam
from app.services import exam_import
import importlib.util

# The exam fixtures live in test_exam.py; this suite imports them by path (the project's
# pytest does not put tests/ on sys.path).
_spec = importlib.util.spec_from_file_location("_exam_fixtures", Path(__file__).parent / "test_exam.py")
_exam = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_exam)
admin_client = _exam.admin_client
exam_app = _exam.exam_app

FIXTURES = Path(__file__).parent / "fixtures"


def _upload(client, cid, raw, name, **form):
    data = {"file": (io.BytesIO(raw), name), **form}
    return client.post(f"/api/v1/admin/courses/{cid}/exam/import", data=data,
                       content_type="multipart/form-data")


@pytest.mark.parametrize("name", ["exam_import_sample.csv"])
def test_the_clients_layout_reads_as_thirty_marked_questions(name):
    questions, errors = exam_import.parse((FIXTURES / name).read_bytes(), name)
    assert errors == []
    assert len(questions) == 30
    for q in questions:
        assert len(q["options"]) == 3
        assert sum(o["is_correct"] for o in q["options"]) == 1
        assert q["explanation"]


def test_a_right_answer_text_that_disagrees_with_its_number_is_refused():
    raw = ("Question,Option_1,Option_2,Correct_Option_Number,Correct_Option_Text\n"
           "Q?,alpha,beta,1,beta\n").encode()
    questions, errors = exam_import.parse(raw, "x.csv")
    assert questions == [] and errors == [{"row": 2, "error": "correct_option_text_mismatch"}]


def _xlsx(rows):
    def cell(ref, v):
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
    body = "".join(
        f'<row r="{r + 1}">' + "".join(cell(f"{chr(65 + c)}{r + 1}", v) for c, v in enumerate(row)) + "</row>"
        for r, row in enumerate(rows))
    sheet = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f"<sheetData>{body}</sheetData></worksheet>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_an_excel_sheet_reads_the_same_way_with_arabic_headers():
    raw = _xlsx([["السؤال", "الاختيار 1", "الاختيار 2", "رقم الإجابة الصحيحة", "الشرح"],
                 ["كم؟", "واحد", "اثنان", "2", "لأن"]])
    questions, errors = exam_import.parse(raw, "q.xlsx")
    assert errors == []
    assert questions[0]["options"][1] == {"text": "اثنان", "is_correct": True}
    assert questions[0]["explanation"] == "لأن"


def test_preview_saves_nothing_then_import_appends_or_replaces(exam_app):  # noqa: F811
    client = admin_client(exam_app)
    cid = exam_app.config["IDS"]["course"]
    raw = (FIXTURES / "exam_import_sample.csv").read_bytes()

    preview = _upload(client, cid, raw, "sample.csv", dry_run="1")
    assert preview.status_code == 200 and preview.get_json()["valid"] == 30
    with exam_app.app_context():
        exam = CourseExam.query.filter_by(course_id=cid).first()
        before = len(exam.questions) if exam else 0

    assert _upload(client, cid, raw, "sample.csv").get_json()["imported"] == 30
    with exam_app.app_context():
        assert len(CourseExam.query.filter_by(course_id=cid).one().questions) == before + 30

    assert _upload(client, cid, raw, "sample.csv", mode="replace").status_code == 200
    with exam_app.app_context():
        db.session.expire_all()
        assert len(CourseExam.query.filter_by(course_id=cid).one().questions) == 30


def test_a_sheet_with_a_bad_row_saves_nothing(exam_app):  # noqa: F811
    client = admin_client(exam_app)
    cid = exam_app.config["IDS"]["course"]
    raw = ("Question,Option_1,Option_2,Correct_Option_Number\n"
           "Good?,a,b,1\nBad?,a,b,7\n").encode()
    r = _upload(client, cid, raw, "bad.csv")
    assert r.status_code == 422
    assert r.get_json()["errors"] == [{"row": 3, "error": "correct_option_number_invalid"}]
