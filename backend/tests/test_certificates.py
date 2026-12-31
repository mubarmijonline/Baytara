"""The certificate, its verification page and the free course's one (milestone 61)."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from app.extensions import db
from app.models import Certificate, Course, CourseExam, Enrollment, ExamAttempt, User
from app.services import certificate_sheet
from app.services.certificate_names import certificate_names

_spec = importlib.util.spec_from_file_location("_done_fixtures", Path(__file__).parent / "test_lesson_completion.py")
_d = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_d)
app = _d.app
session, send = _d.session, _d.send


@pytest.fixture
def free(app):
    """The same course, joined by nobody: how a free course really is."""
    Enrollment.query.delete()
    db.session.commit()
    return app


def watch(app, lesson):
    sid = session(app, lesson=lesson)
    assert send(app, sid, "heartbeat", 99, 99).status_code == 200


def issued(app, passed=False, **course):
    user_id, course_id, _ = app.config["IDS"]
    row = db.session.get(Course, course_id)
    for key, value in course.items():
        setattr(row, key, value)
    if passed:
        exam = CourseExam(course_id=course_id, is_published=True)
        db.session.add(exam)
        db.session.flush()
        for score, ok, day in ((40, False, 1), (95, True, 2), (100, True, 3)):
            db.session.add(ExamAttempt(exam_id=exam.id, user_id=user_id, score_percent=score, passed=ok,
                                       submitted_at=datetime(2026, 12, day, tzinfo=timezone.utc)))
    row = Certificate(serial="BT-TEST000001", user_id=user_id, course_id=course_id,
                      issued_at=datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc))
    db.session.add(row)
    db.session.commit()
    return row


def page(app, serial="BT-TEST000001"):
    return app.test_client().get(f"/api/v1/certificates/{serial}").get_json()["certificate"]


# ------------------------------ the free course ------------------------------

def test_a_free_course_watched_to_the_end_earns_one_certificate(free):
    watch(free, 0)
    assert Certificate.query.count() == 0
    watch(free, 1)
    watch(free, 1)
    row = Certificate.query.one()
    assert page(free, row.serial)["kind"] == "certificate"
    assert page(free, row.serial)["score_percent"] is None
    assert Enrollment.query.count() == 0  # still not a seat somebody bought


def test_the_course_page_can_say_how_near_it_is(free):
    client = free.test_client()
    token = client.post("/api/v1/auth/login", json={
        "email": "s@example.test", "password": "secret12", "device_id": "phone"}).get_json()["access_token"]
    ask = lambda: client.get("/api/v1/progress?course=course-done",  # noqa: E731
                             headers={"Authorization": f"Bearer {token}"}).get_json()
    watch(free, 0)
    body = ask()
    assert body["enrolled"] is False and body["percent"] == 0
    assert body["free_certificate"] == {"completed": 1, "total": 2, "percent": 50, "serial": None}
    watch(free, 1)
    assert ask()["free_certificate"]["serial"] == Certificate.query.one().serial


@pytest.mark.parametrize("change", [
    {"has_certificate": False}, {"access_type": "general"}, {"status": "draft"}])
def test_courses_that_do_not_offer_it(free, change):
    for key, value in change.items():
        setattr(Course.query.one(), key, value)
    db.session.commit()
    watch(free, 0)
    watch(free, 1)
    assert Certificate.query.count() == 0


# ------------------------------ the verification page ------------------------------

def test_an_exam_certificate_shows_the_pass_it_was_issued_for(app):
    issued(app, passed=True, title_en="Bovine Reproductive Ultrasonography.",
           acquired_competencies_en=["Basics: physics."], acquired_competencies_ar=["أساسيات: فيزياء."])
    body = page(app)
    assert body["kind"] == "achievement" and body["score_percent"] == 95
    assert body["course_name"] == "Bovine Reproductive Ultrasonography"
    assert body["competencies"] == {"en": ["Basics: physics."], "ar": ["أساسيات: فيزياء."]}
    assert body["instructor"]["ar"] == "S"
    assert not {"email", "phone", "user_id", "national_id"} & set(body)


def test_names_and_the_title(app):
    def names(**kw):
        user = User(email="x@example.test", role="student", **{"is_baytarian": False, "is_vet_student": False, **kw})
        return certificate_names(user)
    assert names(name="Mina Mounir", is_baytarian=True) == {"ar": None, "en": "Dr. Mina Mounir"}
    assert names(name="Mina Mounir", name_ar="مينا منير", is_baytarian=True) == {
        "ar": "د. مينا منير", "en": "Dr. Mina Mounir"}
    # A title somebody typed is not a verification, and is never doubled.
    assert names(name="د. دينا علي") == {"ar": "دينا علي", "en": None}
    assert names(name="د/دينا علي", is_baytarian=True)["ar"] == "د. دينا علي"
    assert names(name="Dr.Drew Adams", is_baytarian=True, is_vet_student=True)["en"] == "Drew Adams"
    assert names(name="دكتور") == {"ar": None, "en": None} or names(name="دكتور")["ar"] == "دكتور"


def test_the_learner_adds_the_other_spelling(app):
    client = app.test_client()
    token = client.post("/api/v1/auth/login", json={
        "email": "s@example.test", "password": "secret12", "device_id": "phone"}).get_json()["access_token"]
    save = lambda **d: client.patch("/api/v1/auth/profile", json=d,  # noqa: E731
                                    headers={"Authorization": f"Bearer {token}"})
    assert save(name_ar="Mina").status_code == 422
    assert save(name_en="مينا").status_code == 422
    r = save(name_ar="مينا منير")
    assert r.status_code == 200 and r.get_json()["user"]["name_ar"] == "مينا منير"
    issued(app)
    assert page(app)["names"] == {"ar": "مينا منير", "en": "S"}


# ------------------------------ the sheet ------------------------------

@pytest.mark.parametrize("kind,mime,magic", [
    ("pdf", "application/pdf", b"%PDF"), ("png", "image/png", b"\x89PNG"), ("jpg", "image/jpeg", b"\xff\xd8")])
def test_the_files(app, kind, mime, magic):
    issued(app, passed=True)
    r = app.test_client().get(f"/api/v1/certificates/BT-TEST000001/sheet.{kind}?download=1")
    assert r.status_code == 200 and r.mimetype == mime and r.data.startswith(magic)
    assert r.headers["Content-Disposition"] == f'attachment; filename="Baytara-BT-TEST000001-ar.{kind}"'


def test_no_file_for_what_does_not_exist(app):
    issued(app)
    get = app.test_client().get
    assert get("/api/v1/certificates/BT-NOPE/sheet.pdf").status_code == 404
    assert get("/api/v1/certificates/BT-TEST000001/sheet.exe").status_code == 404


def test_what_is_written_on_it(app, monkeypatch):
    seen = {}
    monkeypatch.setattr(certificate_sheet, "render", lambda sheet, kind, lang: seen.update(sheet, lang=lang) or b"x")
    issued(app, title_en="Cases in Cattle")
    app.test_client().get("/api/v1/certificates/BT-TEST000001/sheet.png")
    assert seen["teacher"] == {"ar": "S", "en": "S"}
    assert seen["lang"] == "ar" and seen["passed"] is False and seen["course"] == "Cases in Cattle"
    assert seen["url"].endswith("/certificates/BT-TEST000001")
    # 22:30 in London is already the next day in Cairo.
    assert certificate_sheet.arabic_date(seen["issued_at"]) == "١ يناير ٢٠٢٧"
    assert certificate_sheet.english_date(seen["issued_at"]) == "1 January 2027"
    app.test_client().get("/api/v1/certificates/BT-TEST000001/sheet.png?lang=en")
    assert seen["lang"] == "en"


def test_each_version_prints_the_competencies_in_its_own_language(app, monkeypatch):
    seen = []
    monkeypatch.setattr(certificate_sheet, "render", lambda sheet, kind, lang: seen.append(sheet["skills"]) or b"x")
    issued(app, acquired_competencies_en=["Basics: x"], acquired_competencies_ar=["أساسيات: س"])
    get = app.test_client().get
    get("/api/v1/certificates/BT-TEST000001/sheet.png?lang=ar")
    get("/api/v1/certificates/BT-TEST000001/sheet.png?lang=en")
    assert seen == [["أساسيات: س"], ["Basics: x"]]
    Course.query.one().acquired_competencies_ar = None
    db.session.commit()
    get("/api/v1/certificates/BT-TEST000001/sheet.png?lang=ar")
    assert seen[-1] == ["Basics: x"]


def test_the_arabic_course_name(app):
    issued(app, title="BOVINE ULTRASOUND", title_en="Bovine Ultrasound")
    assert page(app)["course_name_ar"] is None
    course = Course.query.one()
    course.certificate_title_ar = "سونار الأبقار"
    db.session.commit()
    assert page(app)["course_name_ar"] == "سونار الأبقار" and page(app)["course_name"] == "Bovine Ultrasound"
    course.certificate_title_ar, course.title = None, "سونار الجاموس."
    db.session.commit()
    assert page(app)["course_name_ar"] == "سونار الجاموس"


def test_only_the_names_of_the_competencies_are_printed():
    assert certificate_sheet.skill_titles(["Basics of X: physics, probes.", " Exams ", "", "أساسيات: كذا"]) == [
        "Basics of X", "Exams", "أساسيات"]
    assert certificate_sheet.skill_titles(None) == []


@pytest.mark.parametrize("count", [1, 6, 7, 12, 13, 40])
@pytest.mark.parametrize("passed,art", [(True, "achievement.png"), (False, "completion.png")])
def test_nothing_runs_over_the_frame_however_much_there_is(passed, art, count):
    for lang in ("ar", "en"):
        drawn = certificate_sheet.draw({
            "passed": passed, "names": {"ar": "د. " + "عبد الرحمن " * 9, "en": "Dr. " + "Abdelrahman " * 7},
            "course": "A Very Long Course Title About Reproductive Ultrasonography " * 2,
            "course_ar": "خريطة التعامل المنهجي مع الحالات المرضية في الأبقار " * 2,
            "skills": (["متابعة حالات الحمل غير الطبيعية وما بعد الولادة في القطيع كله وسجلاته بالتفصيل: كذا"] if lang == "ar" else
                       ["Gestational Abnormalities & Postpartum Monitoring of the Whole Herd and Its Records: more"]) * count,
            "teacher": {"ar": "الأستاذ الدكتور " + "عبد الرحمن " * 9, "en": "Professor Dr. " + "Abdelrahman " * 9},
            "serial": "BT-0000000000", "issued_at": datetime(2026, 9, 30), "url": "https://baytara.app/x"}, lang)
        blank = Image.open(certificate_sheet.ASSETS / art).convert("RGB")
        # The frame and the seals are exactly as they were.
        for box in ((0, 0, 300, 3508), (2180, 0, 2480, 3508), (300, 2620, 780, 3250), (300, 300, 2180, 640)):
            assert drawn.crop(box).tobytes() == blank.crop(box).tobytes()
