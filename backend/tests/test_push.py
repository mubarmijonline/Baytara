"""What reaches phones, whose, and what does not (milestone 60). Nothing is sent for real."""
import importlib.util
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.extensions import db
from app.models import Notification, User, push_notification
from app.services import push
from app.services.account_deletion import delete_account

_spec = importlib.util.spec_from_file_location("_kashier_fixtures", Path(__file__).parent / "test_kashier.py")
_k = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_k)
kashier_app = _k.kashier_app


@pytest.fixture
def sent(kashier_app, monkeypatch):
    app, _ = kashier_app
    app.config.update(ONESIGNAL_APP_ID="app-1", ONESIGNAL_API_KEY="secret-key")
    out = []
    monkeypatch.setattr(push, "_request", lambda *call: out.append(call) or {})
    return out


def person(email, **extra):
    user = User(name="P", email=email, password_hash="hash", role=extra.pop("role", "student"), **extra)
    db.session.add(user)
    db.session.commit()
    return user


def to(call):
    return call[3]["include_aliases"]["external_id"]


def test_a_saved_notification_goes_to_its_owner(sent):
    user = person("a@example.test")
    push_notification(user.id, "payment_approved", "تم قبول دفعتك", "ابدأ التعلّم الآن.")
    assert sent == []  # not before it is saved
    db.session.commit()
    (method, path, key, message), = sent
    assert (method, path, key) == ("POST", "/notifications", "secret-key")
    assert message["app_id"] == "app-1" and message["target_channel"] == "push"
    assert to(sent[0]) == [push.push_id(user)]
    assert message["headings"] == {"en": "تم قبول دفعتك"}
    assert message["contents"] == {"en": "ابدأ التعلّم الآن."}
    assert message["data"] == {"type": "payment_approved"}


def test_one_that_was_undone_is_not_sent(sent):
    user = person("a@example.test")
    push_notification(user.id, "info", "undone")
    db.session.flush()
    db.session.rollback()
    push_notification(user.id, "info", "kept")
    db.session.commit()
    assert [c[3]["contents"]["en"] for c in sent] == ["kept"]


def test_a_savepoint_waits_for_the_real_commit(sent):
    user = person("a@example.test")
    with db.session.begin_nested():
        push_notification(user.id, "info", "inside")
    assert sent == []
    db.session.commit()
    assert len(sent) == 1


def test_a_broadcast_is_one_request_and_skips_closed_accounts(kashier_app, sent):
    app, _ = kashier_app
    client = app.test_client()
    a, b = person("a@example.test"), person("b@example.test")
    person("off@example.test", is_active=False)
    headers = _k._headers(client, "kashier-admin@example.test", register=False)
    r = client.post("/api/v1/admin/notifications", headers=headers,
                    json={"title": "كورس جديد", "body": "متاح الآن", "role": "student"})
    assert r.get_json()["sent"] == 2
    assert len(sent) == 1
    assert sorted(to(sent[0])) == sorted([push.push_id(a), push.push_id(b)])


def test_many_phones_are_split(sent, monkeypatch):
    monkeypatch.setattr(push, "BATCH", 2)
    for user in [person(f"u{i}@example.test") for i in range(5)]:
        push_notification(user.id, "broadcast", "t", "b")
    db.session.commit()
    assert sorted(len(to(c)) for c in sent) == [1, 2, 2]


def test_what_an_admin_is_told_about_learners_stays_here(sent):
    admin = User.query.filter_by(role="admin").first()
    push_notification(admin.id, "payment_alert", "دفعة تحتاج مراجعة", "محمود دفع 990 جنيه")
    db.session.commit()
    assert sent[0][3]["contents"]["en"] == push.ADMIN_BODY
    assert "محمود" not in str(sent)
    assert Notification.query.one().body == "محمود دفع 990 جنيه"


def test_the_address_is_private_and_changes_when_sessions_are_closed(kashier_app, sent):
    app, _ = kashier_app
    client = app.test_client()
    headers = _k._headers(client)
    mine = client.get("/api/v1/auth/me", headers=headers).get_json()["user"]
    user = db.session.get(User, mine["id"])
    first = push.push_id(user)
    assert mine["push_id"] == first and len(first) == 40 and str(user.id) != first
    assert first != push.push_id(User.query.filter_by(role="admin").first())
    user.tokens_valid_from = datetime.now(timezone.utc)
    now = push.push_id(user)
    db.session.commit()
    db.session.expire_all()
    assert push.push_id(user) == now != first  # and the same once read back


def test_without_a_key_nothing_is_sent_and_no_address_is_given(kashier_app, sent):
    app, _ = kashier_app
    app.config["ONESIGNAL_API_KEY"] = ""
    user = person("a@example.test")
    push_notification(user.id, "info", "t")
    db.session.commit()
    assert sent == [] and push.push_id(user) is None


@pytest.mark.parametrize("fault", [
    urllib.error.HTTPError("https://x", 401, "no", {}, None), TimeoutError(), ValueError()])
def test_a_failed_send_never_reaches_the_user(kashier_app, sent, monkeypatch, fault):
    # Not caplog: running the migrations in another test switches existing loggers off.
    said = []
    monkeypatch.setattr(kashier_app[0].logger, "warning", lambda text, *args: said.append(text % args))
    def fail(*_):
        raise fault
    monkeypatch.setattr(push, "_request", fail)
    user = person("a@example.test")
    push_notification(user.id, "info", "t")
    db.session.commit()
    assert Notification.query.filter_by(user_id=user.id).count() == 1
    assert len(said) == 1 and "push info" in said[0] and "secret-key" not in said[0]


def test_closing_an_account_removes_its_phones(sent):
    user = person("a@example.test")
    name = push.push_id(user)
    delete_account(user)
    assert sent == [("DELETE", f"/apps/app-1/users/by/external_id/{name}", "secret-key")]
