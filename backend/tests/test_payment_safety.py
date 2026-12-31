"""Payments before the public launch (milestone 56): nothing opens a course but real money, and
money given back closes it. Kashier is never called: its order list is replaced here with the
answers its sandbox gave on 2026-12-31."""
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

import app.services.kashier as kashier
from app.extensions import db
from app.models import (
    Bundle, Course, CourseVideo, Enrollment, Lesson, Notification, Payment, PromoCode, Setting, User,
)
from app.services import settlement
from tests.test_kashier import (  # noqa: F401 (kashier_app is a fixture)
    API_KEY, MERCHANT, TEST_API_KEY, _checkout, _configure, _headers, _hmac, _return_query,
    _webhook, kashier_app,
)

ADMIN = "kashier-admin@example.test"


def _order(pid, captured=990, returned=0, status="CAPTURED", currency="EGP", transactions=()):
    return {"merchantOrderId": f"BT-{pid}", "orderId": f"uuid-{pid}", "status": status,
            "totalCapturedAmount": captured, "totalRefundedAmount": returned, "method": "wallet",
            "order": {"amount": 990, "currency": currency}, "transactions": list(transactions)}


@pytest.fixture
def held(monkeypatch):
    """What Kashier's order list answers. `asked` records which host was asked for what."""
    book = {"orders": [], "asked": [], "error": None}

    def page(secret, in_mode, search, since, number, limit=100, timeout=10):
        book["asked"].append((in_mode, search))
        if book["error"]:
            raise kashier.KashierError(book["error"])
        rows = [o for o in book["orders"] if search in o["merchantOrderId"]]
        return {"data": rows[(number - 1) * limit:number * limit],
                "pagination": {"pages": max(1, -(-len(rows) // limit))}}

    monkeypatch.setattr(kashier, "_orders_page", page)
    return book


def _buy(app, client, data, email="kashier-student@example.test", paid=True, secret="secret"):
    with app.app_context():
        _configure(secret=secret)
    headers = _headers(client, email)
    pid = _checkout(client, headers, data["course_id"]).get_json()["payment_id"]
    if paid:
        assert _webhook(client, pid).status_code == 200
    return pid, headers


def _state(app, pid):
    with app.app_context():
        p = db.session.get(Payment, pid)
        e = Enrollment.query.filter_by(user_id=p.user_id).first()
        return p.status, float(p.refunded_amount), e.status if e else None


def _told(app, email=ADMIN):
    with app.app_context():
        user = User.query.filter_by(email=email).one()
        return [n.title for n in Notification.query.filter_by(user_id=user.id).all()]


# ------------------------------ forged answers ------------------------------

def _link_hash(client, headers, course_id):
    r = _checkout(client, headers, course_id).get_json()
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r["url"]).query))
    return r["payment_id"], query["hash"]


def _forge(client, pid, link_hash, event="pay", target=None, extra_keys=()):
    data = {"/?payment": f"{MERCHANT}.BT-{pid}.990.00.EGP", "status": "SUCCESS", "amount": "990.00",
            "currency": "EGP", "merchantOrderId": f"BT-{target or pid}",
            "signatureKeys": ["/?payment", *extra_keys]}
    return client.post("/api/v1/payment/kashier/webhook", json={"event": event, "data": data},
                       headers={"x-kashier-signature": link_hash})


def test_the_hash_in_the_checkout_link_cannot_sign_a_notice(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure()
    pid, link_hash = _link_hash(client, _headers(client), data["course_id"])
    # The signature itself is genuine for that made-up field name; that was the hole.
    assert link_hash == _hmac(f"/?payment={MERCHANT}.BT-{pid}.990.00.EGP")

    assert _forge(client, pid, link_hash).status_code == 400
    assert _state(app, pid) == ("pending", 0.0, None)

    other, _ = _buy(app, client, data, "victim@example.test", secret=None)
    assert _forge(client, pid, link_hash, event="refund", target=other).status_code == 400
    assert _state(app, other) == ("paid", 0.0, "active")

    r = client.get("/api/v1/payment/kashier/return?" + urllib.parse.urlencode(
        [("/?payment", f"{MERCHANT}.BT-{pid}.990.00.EGP"), ("signature", link_hash)]))
    assert r.headers["Location"].startswith("https://baytara.test/payment/callback?status=fail")
    assert _state(app, pid)[0] == "pending"


@pytest.mark.parametrize("left_out", ["status", "amount", "currency", "merchantOrderId"])
def test_a_notice_that_does_not_sign_what_it_claims_is_refused(kashier_app, left_out):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, paid=False)
    body = {"status": "SUCCESS", "amount": "990.00", "currency": "EGP", "merchantOrderId": f"BT-{pid}"}
    keys = sorted(k for k in body if k != left_out)
    signature = _hmac("&".join(f"{k}={urllib.parse.quote(body[k], safe='')}" for k in keys))
    r = client.post("/api/v1/payment/kashier/webhook", headers={"x-kashier-signature": signature},
                    json={"event": "pay", "data": {**body, "signatureKeys": keys}})
    assert r.status_code == 400
    assert _state(app, pid)[0] == "pending"


@pytest.mark.parametrize("body", [None, [], {"data": None}, {"data": []}, {"data": {"signatureKeys": "status"}},
                                  {"data": {"signatureKeys": [1, None]}}])
def test_a_malformed_notice_is_refused_not_a_crash(kashier_app, body):
    app, _ = kashier_app
    with app.app_context():
        _configure()
    r = app.test_client().post("/api/v1/payment/kashier/webhook", json=body,
                               headers={"x-kashier-signature": "é"})
    assert r.status_code == 400


def test_the_test_key_never_settles_a_live_payment(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, paid=False)
    assert _webhook(client, pid, api_key=TEST_API_KEY).get_json()["outcome"] == "wrong_mode"
    client.get(_return_query(pid, key=TEST_API_KEY))
    assert _state(app, pid) == ("pending", 0.0, None)


def test_a_practice_payment_cannot_be_finished_once_the_site_is_live(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure(live=False)
        db.session.add(Setting(key="secret_kashier_test_accounts", value="kashier-student@example.test"))
        db.session.commit()
    pid = _checkout(client, _headers(client), data["course_id"]).get_json()["payment_id"]
    with app.app_context():
        _configure(live=True)
    assert _webhook(client, pid, api_key=TEST_API_KEY).get_json()["outcome"] == "wrong_mode"
    assert _state(app, pid)[0] == "pending"


# ------------------------------ money given back ------------------------------

def test_the_old_return_link_does_not_buy_the_course_again_after_a_refund(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, paid=False)
    link = _return_query(pid)
    client.get(link)
    with app.app_context():
        eid = Enrollment.query.one().id
    r = client.post(f"/api/v1/admin/enrollments/{eid}/cancel", headers=_headers(client, ADMIN, False),
                    json={"reason": "refund", "refund": {"percent": 100}})
    assert r.status_code == 200
    assert _state(app, pid) == ("refunded", 990.0, "cancelled")

    assert "status=fail" in client.get(link).headers["Location"]
    _webhook(client, pid)
    assert _state(app, pid) == ("refunded", 990.0, "cancelled")
    # Nor does a late "failed" notice turn the refund into something else.
    _webhook(client, pid, status="FAILURE")
    assert _state(app, pid)[0] == "refunded"


def test_refunds_made_at_kashier_are_recorded_and_only_a_full_one_closes_the_course(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data)

    # The notice says 990 whatever was returned; the figure has to come from the order.
    held["orders"] = [_order(pid, returned=100)]
    _webhook(client, pid, event="refund")
    assert _state(app, pid) == ("partially_refunded", 100.0, "active")
    assert "تم رد جزء من المبلغ" in _told(app, "kashier-student@example.test")

    held["orders"] = [_order(pid, returned=990)]
    _webhook(client, pid, event="refund")
    assert _state(app, pid) == ("refunded", 990.0, "cancelled")
    before = len(_told(app))
    _webhook(client, pid, event="refund")  # Kashier repeats itself
    assert len(_told(app)) == before
    with app.app_context():
        assert db.session.get(Course, data["course_id"]).enrolled_count == 0


def test_a_refund_notice_that_cannot_be_checked_changes_nothing_and_tells_the_admins(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data)
    held["error"] = "TimeoutError"
    assert _webhook(client, pid, event="refund").get_json()["outcome"] == "refund_unchecked"
    assert _state(app, pid) == ("paid", 0.0, "active")
    assert "إشعار استرداد من كاشير محتاج مراجعة" in _told(app)


def test_a_same_day_cancellation_counts_as_money_returned(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data)
    held["orders"] = [_order(pid, transactions=[
        {"operation": "pay", "status": "SUCCESS", "amount": 990},
        {"operation": "void", "status": "FAILURE", "amount": 990},
        {"operation": "void", "status": "SUCCESS", "amount": 990}])]
    with app.app_context():
        assert settlement.check_payments(3) == {"refunded": [pid]}
    assert _state(app, pid) == ("refunded", 990.0, "cancelled")


def test_refunding_one_of_two_purchases_keeps_what_the_other_paid_for(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, headers = _buy(app, client, data)
    with app.app_context():
        buyer = db.session.get(Payment, pid).user_id
        bundle = Bundle(title="Both", slug="both", price=1200, status="published",
                        courses=[db.session.get(Course, data["course_id"])])
        db.session.add(bundle)
        db.session.flush()
        second = Payment(user_id=buyer, kind="bundle", bundle_id=bundle.id, amount=1200, status="paid",
                         gateway="kashier", invoice_key="live", paid_at=datetime.now(timezone.utc))
        db.session.add(second)
        db.session.commit()
        second_id = second.id
    held["orders"] = [_order(pid, returned=990)]
    with app.app_context():
        settlement.check_payments(3)
    assert _state(app, pid) == ("refunded", 990.0, "active")
    held["orders"] = [_order(second_id, captured=1200, returned=1200)]
    with app.app_context():
        settlement.check_payments(3)
    assert _state(app, second_id) == ("refunded", 1200.0, "cancelled")


def test_a_refunded_renewal_takes_back_only_its_own_time(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        db.session.get(Course, data["course_id"]).access_days = 180
        db.session.commit()
    pid, _ = _buy(app, client, data)
    with app.app_context():
        e = Enrollment.query.one()
        first = e.expires_at
        renewal = Payment(user_id=e.user_id, kind="renewal", course_id=e.course_id, amount=495,
                          status="pending", gateway="kashier", invoice_key="live")
        db.session.add(renewal)
        db.session.commit()
        rid = renewal.id
    assert _webhook(client, rid, amount="495.00").status_code == 200
    with app.app_context():
        assert Enrollment.query.one().expires_at - first == timedelta(days=180)
    held["orders"] = [_order(rid, captured=495, returned=495)]
    with app.app_context():
        settlement.check_payments(3)
        assert Enrollment.query.one().expires_at == first
        assert Enrollment.query.one().status == "active"


def test_an_admins_own_record_of_a_refund_is_not_lowered(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data)
    with app.app_context():
        p = db.session.get(Payment, pid)
        p.refunded_amount, p.status = 500, "partially_refunded"
        db.session.commit()
    held["orders"] = [_order(pid, returned=200)]
    with app.app_context():
        assert settlement.check_payments(3) == {}
    assert _state(app, pid) == ("partially_refunded", 500.0, "active")


# ------------------------------ notices that never came ------------------------------

def test_a_payment_whose_notice_was_lost_is_found_and_opened_once(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, paid=False)
    held["orders"] = [_order(pid * 10 + 1), _order(pid, captured=0, status="FAILED"), _order(pid)]
    with app.app_context():
        assert settlement.check_payments(3) == {"recovered": [pid]}
        assert settlement.check_payments(3) == {}
        assert db.session.get(Course, data["course_id"]).enrolled_count == 1
        assert db.session.get(Payment, pid).payment_method == "wallet"
    assert _state(app, pid) == ("paid", 0.0, "active")
    assert held["asked"][0] == ("live", "BT-")


def test_the_list_opens_nothing_for_the_wrong_amount_or_money_already_returned(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, paid=False)
    held["orders"] = [_order(pid, captured=10)]
    with app.app_context():
        assert settlement.check_payments(3) == {"amount_mismatch": [pid]}
    assert _state(app, pid) == ("pending", 0.0, None)
    held["orders"] = [_order(pid, returned=990)]
    with app.app_context():
        assert settlement.check_payments(3) == {"refunded": [pid]}
    assert _state(app, pid) == ("refunded", 990.0, None)


def test_the_result_page_can_have_its_own_payment_looked_up(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, headers = _buy(app, client, data, paid=False)
    held["orders"] = [_order(pid)]
    assert client.get(f"/api/v1/payment/{pid}", headers=headers).get_json()["payment"]["status"] == "pending"
    assert held["asked"] == []
    stranger = _headers(client, "stranger@example.test")
    assert client.get(f"/api/v1/payment/{pid}?check=1", headers=stranger).status_code == 404
    assert held["asked"] == []
    r = client.get(f"/api/v1/payment/{pid}?check=1", headers=headers).get_json()
    assert r["payment"]["status"] == "paid"
    held["error"] = "TimeoutError"
    assert client.get(f"/api/v1/payment/{pid}?check=1", headers=headers).status_code == 200


def test_paying_again_first_looks_at_the_attempt_that_was_never_confirmed(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, headers = _buy(app, client, data, paid=False)
    held["error"] = "TimeoutError"  # a silent Kashier does not stop the sale
    assert _checkout(client, headers, data["course_id"]).status_code == 201
    held["error"], held["orders"] = None, [_order(pid)]
    r = _checkout(client, headers, data["course_id"])
    assert (r.status_code, r.get_json()["error"]) == (409, "already_enrolled")
    assert _state(app, pid) == ("paid", 0.0, "active")


def test_two_payments_for_one_course_are_reported_to_the_admins(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    first, headers = _buy(app, client, data, paid=False)
    second = _checkout(client, headers, data["course_id"]).get_json()["payment_id"]
    _webhook(client, first)
    assert "طالب دفع مرتين لنفس الشيء" not in _told(app)
    _webhook(client, second)
    assert "طالب دفع مرتين لنفس الشيء" in _told(app)


def test_the_command_is_quiet_without_keys_and_says_what_it_changed(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    runner = app.test_cli_runner()
    assert runner.invoke(args=["check-payments"]).output == ""
    pid, _ = _buy(app, client, data, paid=False)
    held["orders"] = [_order(pid)]
    assert runner.invoke(args=["check-payments", "--days", "120"]).output == f"recovered: {pid}\n"
    held["error"] = "http_500"
    failed = runner.invoke(args=["check-payments"])
    assert failed.exit_code == 1 and "http_500" in failed.output


# ------------------------------ going live ------------------------------

def _save(client, admin, **settings):
    return client.put("/api/v1/admin/settings", headers=admin, json=settings)


def test_live_cannot_be_switched_on_without_its_own_keys(kashier_app, monkeypatch):
    app, data = kashier_app
    client = app.test_client()
    admin = _headers(client, ADMIN, False)
    refused = []
    monkeypatch.setattr(kashier, "secret_refused", lambda secret, mode: refused.append((secret, mode)) or secret == "wrong")
    assert _save(client, admin, secret_kashier_merchant_id=MERCHANT, secret_kashier_api_key=TEST_API_KEY,
                 secret_kashier_secret="test-secret").status_code == 200

    def errors(**settings):
        r = _save(client, admin, **settings)
        assert r.status_code == 422
        return r.get_json()["errors"]

    assert errors(kashier_mode="live") == ["kashier_live_keys_missing"]
    assert errors(kashier_mode="live", secret_kashier_live_api_key=TEST_API_KEY,
                  secret_kashier_live_secret="s") == ["kashier_live_is_test_key"]
    assert errors(secret_kashier_live_secret="ksk_test_abc") == ["kashier_live_is_test_key"]
    assert errors(secret_kashier_live_api_key="abc$def") == ["kashier_keys_swapped"]
    assert errors(kashier_mode="live", secret_kashier_live_api_key=API_KEY,
                  secret_kashier_live_secret="wrong") == ["kashier_live_secret_refused"]
    assert errors(kashier_mode="production") == ["invalid_kashier_mode"]
    with app.app_context():
        assert db.session.get(Setting, "kashier_mode") is None
        assert kashier.mode() == "test"

    # Pasted with a line break, saved first, switched later.
    assert _save(client, admin, secret_kashier_live_api_key=f" {API_KEY}\n",
                 secret_kashier_live_secret="right").status_code == 200
    asked = len(refused)
    assert _save(client, admin, kashier_mode="live").status_code == 200
    assert len(refused) == asked  # only a new key is taken to Kashier
    with app.app_context():
        assert kashier._api_key() == API_KEY
    assert client.get("/api/v1/payment/gateway").get_json() == {"gateway": "kashier", "ready": True}


def test_live_mode_never_signs_with_the_test_key(kashier_app):
    app, _ = kashier_app
    with app.app_context():
        _configure()
        db.session.get(Setting, "secret_kashier_live_api_key").value = ""
        db.session.commit()
        assert not kashier.configured()
    assert app.test_client().get("/api/v1/payment/gateway").get_json()["ready"] is False


def test_stored_keys_are_named_to_the_admin_and_never_sent_back(kashier_app):
    app, _ = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure(live=False, secret="the-secret")
        db.session.add(Setting(key="secret_kashier_test_accounts", value="tester@example.test"))
        db.session.commit()
    admin = _headers(client, ADMIN, False)
    r = client.get("/api/v1/admin/settings", headers=admin)
    assert API_KEY not in r.text and TEST_API_KEY not in r.text and "the-secret" not in r.text
    body = r.get_json()
    assert "secret_kashier_live_api_key" in body["secrets_set"]
    assert body["settings"]["secret_kashier_test_accounts"] == "tester@example.test"
    # Sending the emptied page back keeps every key.
    assert client.put("/api/v1/admin/settings", headers=admin, json=body["settings"]).status_code == 200
    with app.app_context():
        assert db.session.get(Setting, "secret_kashier_api_key").value == TEST_API_KEY


# ------------------------------ the books ------------------------------

def test_practice_payments_are_shown_and_never_counted(kashier_app, held):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data)
    with app.app_context():
        buyer = db.session.get(Payment, pid).user_id
        db.session.add_all([
            Payment(user_id=buyer, kind="enroll", course_id=data["course_id"], amount=590, status="paid",
                    gateway="kashier", invoice_key="test"),
            Payment(user_id=buyer, kind="enroll", course_id=data["course_id"], amount=300, status="paid",
                    gateway="fawaterk", invoice_key=None),
            Payment(user_id=buyer, kind="enroll", course_id=data["course_id"], amount=200, refunded_amount=50,
                    status="partially_refunded", gateway="kashier", invoice_key="live")])
        db.session.commit()
    admin = _headers(client, ADMIN, False)
    listed = client.get("/api/v1/admin/payments", headers=admin).get_json()
    assert (listed["paid_count"], listed["revenue"]) == (3, 1440.0)
    assert [p["is_test"] for p in listed["payments"]].count(True) == 1
    assert listed["payments"][0]["buyer"]["email"] == "kashier-student@example.test"
    assert listed["payments"][0]["item"] == "Paid course"
    stats = client.get("/api/v1/admin/stats", headers=admin).get_json()["payments"]
    assert (stats["revenue"], stats["paid"], stats["refunded_amount"]) == (1440.0, 2, 50.0)


def test_deleting_a_buyer_keeps_the_sale_and_removes_the_person(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, secret=None)
    with app.app_context():
        uid = db.session.get(Payment, pid).user_id
    r = client.delete(f"/api/v1/admin/users/{uid}", headers=_headers(client, ADMIN, False))
    assert r.get_json()["anonymised"] is True
    with app.app_context():
        assert db.session.get(Payment, pid).status == "paid"
        assert User.query.filter_by(email="kashier-student@example.test").first() is None


# ------------------------------ codes ------------------------------

def _code(app, **values):
    with app.app_context():
        db.session.add(PromoCode(**{"code": "VET", "kind": "percent", "value": 50, **values}))
        db.session.commit()


def _with_code(client, headers, course_id):
    return client.post("/api/v1/payment/checkout", headers=headers,
                       json={"kind": "enroll", "course_id": course_id, "code": "vet"})


def test_a_code_for_the_whole_price_opens_the_course_without_the_gateway(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure()
    _code(app, value=100)
    headers = _headers(client)
    r = _with_code(client, headers, data["course_id"])
    assert r.status_code == 201
    body = r.get_json()
    assert body["url"] == f"https://baytara.test/payment/callback?status=success&pid={body['payment_id']}"
    assert _state(app, body["payment_id"]) == ("paid", 0.0, "active")


def test_a_code_is_held_by_an_open_checkout_but_not_against_its_own_buyer(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure()
        first = db.session.get(Course, data["course_id"])
        other = Course(title="Other", slug="other", instructor_id=first.instructor_id, category_id=first.category_id,
                       status="published", access_type="general", price=500)
        db.session.add(other)
        db.session.flush()
        db.session.add(CourseVideo(course_id=other.id, video_id=Lesson.query.one().id, position=0))
        db.session.commit()
        other_id = other.id
    _code(app, max_uses=1)
    headers = _headers(client)
    pid = _with_code(client, headers, data["course_id"]).get_json()["payment_id"]
    # Closed the page and came back: still theirs.
    assert _with_code(client, headers, data["course_id"]).status_code == 201
    # A second course, or a second buyer, is refused while it is held.
    assert _with_code(client, headers, other_id).get_json()["error"] == "promo_exhausted"
    second = _headers(client, "second@example.test")
    assert _with_code(client, second, data["course_id"]).get_json()["error"] == "promo_exhausted"
    with app.app_context():
        Payment.query.update({"created_at": datetime.now(timezone.utc) - timedelta(hours=1)})
        db.session.commit()
    assert _with_code(client, second, data["course_id"]).status_code == 201
    # Used, and still used after the money went back.
    with app.app_context():
        Payment.query.filter(Payment.id != pid).delete()
        db.session.get(Payment, pid).status = "refunded"
        db.session.commit()
    assert _with_code(client, second, data["course_id"]).get_json()["error"] == "promo_exhausted"


# ------------------------------ what was bought stays bought ------------------------------

def test_a_course_taken_off_sale_stays_open_to_those_who_hold_it(kashier_app):
    app, data = kashier_app
    client = app.test_client()
    _, headers = _buy(app, client, data, secret=None)
    with app.app_context():
        db.session.get(Course, data["course_id"]).status = "unpublished"
        db.session.commit()
    page = "/api/v1/courses/kashier-paid-course"
    progress = "/api/v1/progress?course=kashier-paid-course"
    assert client.get(page, headers=headers).status_code == 200
    assert client.get(f"/api/v1/courses/{data['course_id']}", headers=headers).status_code == 200
    assert client.get(progress, headers=headers).get_json()["enrolled"] is True
    stranger = _headers(client, "stranger@example.test")
    assert client.get(page, headers=stranger).status_code == 404
    assert client.get(page).status_code == 404
    assert client.get(progress, headers=stranger).status_code == 404
    with app.app_context():
        Enrollment.query.one().status = "cancelled"
        db.session.commit()
    assert client.get(page, headers=headers).status_code == 404


def test_a_buyer_verified_as_a_vet_later_keeps_the_general_course(kashier_app):
    from app.services.catalog_access import video_access

    app, data = kashier_app
    client = app.test_client()
    pid, _ = _buy(app, client, data, secret=None)
    with app.app_context():
        lesson = Lesson.query.one()
        user = db.session.get(User, db.session.get(Payment, pid).user_id)
        db.session.commit()
        assert video_access(user, lesson)[0] is True
        user.is_baytarian = True
        db.session.commit()
        assert video_access(user, lesson)[0] is True
        Enrollment.query.one().status = "cancelled"
        db.session.commit()
        assert video_access(user, lesson)[0] is False


@pytest.mark.parametrize("lesson_status", [None, "draft"])
def test_nothing_is_sold_with_nothing_to_watch(kashier_app, lesson_status):
    app, data = kashier_app
    client = app.test_client()
    with app.app_context():
        _configure()
        if lesson_status:
            Lesson.query.one().status = lesson_status
        else:
            CourseVideo.query.delete()
        db.session.add(Bundle(title="Empty", slug="empty", price=100, status="published",
                              courses=[db.session.get(Course, data["course_id"])]))
        db.session.commit()
        bundle_id = Bundle.query.one().id
    headers = _headers(client)
    r = _checkout(client, headers, data["course_id"])
    assert (r.status_code, r.get_json()["error"]) == (409, "coming_soon")
    r = client.get(f"/api/v1/payment/quote?kind=enroll&course_id={data['course_id']}", headers=headers)
    assert r.get_json()["error"] == "coming_soon"
    r = client.post("/api/v1/payment/checkout", headers=headers, json={"kind": "bundle", "bundle_id": bundle_id})
    assert r.get_json()["error"] == "coming_soon"
    with app.app_context():
        assert Payment.query.count() == 0
