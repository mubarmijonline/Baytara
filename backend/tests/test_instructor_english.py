"""Instructors in the reader's language (client, 2026-12-16).

The profile was Arabic only. English fields are shown for lang=en when set, Arabic stays the
fallback, and the profile carries both spellings of the name so a page can show one under
the other.
"""
import pytest

from app import create_app
from app.config import BaseConfig
from app.extensions import db
from app.models import Category, Course, User
from app.security import hash_password


@pytest.fixture
def app(tmp_path):
    config = type("InstructorEnglishConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'inst.sqlite'}",
        "TESTING": True,
    })
    app = create_app(config)
    with app.app_context():
        db.create_all()
        cat = Category(name="جراحة", slug="surgery-en-test")
        teacher = User(name="د. أحمد علي", name_en="Dr. Ahmed Ali", email="t@example.test",
                       password_hash=hash_password("secret12"), role="instructor",
                       headline="جراح بيطري", headline_en="Veterinary surgeon",
                       bio="نبذة", bio_en="About me")
        plain = User(name="د. منى", email="m@example.test", password_hash=hash_password("secret12"),
                     role="instructor", headline="أستاذة")
        db.session.add_all([cat, teacher, plain])
        db.session.flush()
        db.session.add(Course(title="دورة", slug="course-en-test", status="published",
                              category_id=cat.id, instructor_id=teacher.id))
        db.session.commit()
        app.config["IDS"] = (teacher.id, plain.id)
        yield app
        db.session.remove()


def test_english_reader_gets_the_english_profile_with_both_names(app):
    teacher_id, _ = app.config["IDS"]
    body = app.test_client().get(f"/api/v1/instructors/{teacher_id}?lang=en").get_json()
    p = body["instructor"]
    assert p["name"] == "Dr. Ahmed Ali"
    assert p["name_ar"] == "د. أحمد علي"
    assert p["name_en"] == "Dr. Ahmed Ali"
    assert p["headline"] == "Veterinary surgeon"
    assert p["bio"] == "About me"
    assert body["courses"][0]["instructor"]["name"] == "Dr. Ahmed Ali"


def test_arabic_reader_gets_arabic(app):
    teacher_id, _ = app.config["IDS"]
    p = app.test_client().get(f"/api/v1/instructors/{teacher_id}?lang=ar").get_json()["instructor"]
    assert p["name"] == "د. أحمد علي"
    assert p["headline"] == "جراح بيطري"


def test_no_english_yet_falls_back_to_arabic(app):
    _, plain_id = app.config["IDS"]
    p = app.test_client().get(f"/api/v1/instructors/{plain_id}?lang=en").get_json()["instructor"]
    assert p["name"] == "د. منى"
    assert p["name_en"] is None
    assert p["headline"] == "أستاذة"
