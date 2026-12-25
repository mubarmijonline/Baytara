"""The dollar price for buyers outside Egypt (client, 2026-12-25).

Kashier charges pounds, so what matters is that a dollar price is shown to the right people
and that the pounds sent to the gateway are that price at the rate in force -- decided by the
server, from where the request came from.
"""
import json
import urllib.parse
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.models import Bundle, Category, Course, Payment, PromoCode, Setting, User
from app.services import usd_rate
from app.services.visitor_country import _ranges, egypt_networks_from_registry, is_egyptian

from .test_kashier import _configure, _headers, _webhook, kashier_app  # noqa: F401 - fixture

EGYPT = {"X-Real-IP": "41.32.10.10"}
ABROAD = {"X-Real-IP": "8.8.8.8"}


@pytest.fixture
def shop(kashier_app):
    app, data = kashier_app
    _configure()
    course = db.session.get(Course, data["course_id"])
    course.price_usd = 50
    course.access_days = 30
    db.session.add(Setting(key="usd_rate_manual", value="54"))
    db.session.commit()
    return app.test_client(), course.id


def _query(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


# ---- who is outside Egypt ----

def test_egyptian_and_foreign_addresses():
    assert is_egyptian("41.32.10.10") and is_egyptian("::ffff:41.32.10.10")
    assert not is_egyptian("8.8.8.8")
    assert not is_egyptian("2001:4860:4860::8888")
    # Nothing to go on: the local price, not a foreign one.
    assert is_egyptian("") and is_egyptian(None) and is_egyptian("junk") and is_egyptian("10.0.0.1")
    assert len(_ranges()[4][0]) > 100 and _ranges()[6][0]


def test_the_registry_file_keeps_only_egyptian_blocks_in_use():
    text = "\n".join([
        "2|afrinic|20261224|4|00000000|20261224|00000",
        "afrinic|EG|ipv4|41.32.0.0|1024|20080101|allocated|x",
        "afrinic|EG|ipv4|41.99.0.0|256|20080101|reserved|x",
        "afrinic|MA|ipv4|41.140.0.0|1024|20080101|allocated|x",
        "afrinic|EG|ipv6|2001:4218::|32|20080101|allocated|x",
        "afrinic|EG|asn|8452|1|20080101|allocated|x",
    ])
    assert [str(n) for n in egypt_networks_from_registry(text)] == ["41.32.0.0/22", "2001:4218::/32"]


# ---- what each visitor sees ----

def test_the_catalogue_shows_each_visitor_one_price(shop):
    client, _ = shop
    for headers, price, currency in ((EGYPT, 990.0, "EGP"), (ABROAD, 50.0, "USD")):
        for course in (client.get("/api/v1/courses", headers=headers).get_json()["courses"][0],
                       client.get("/api/v1/courses/kashier-paid-course", headers=headers).get_json()["course"]):
            assert (course["price"], course["currency"]) == (price, currency)
            assert "price_usd" not in course


def test_without_a_dollar_price_everyone_pays_pounds(shop):
    client, course_id = shop
    db.session.get(Course, course_id).price_usd = None
    db.session.commit()
    course = client.get("/api/v1/courses", headers=ABROAD).get_json()["courses"][0]
    assert (course["price"], course["currency"]) == (990.0, "EGP")
    quote = client.get(f"/api/v1/payment/quote?course_id={course_id}",
                       headers={**_headers(client), **ABROAD}).get_json()
    assert (quote["expected_amount"], quote["currency"], quote["charge_amount"]) == (990.0, "EGP", 990.0)


def test_a_bundle_never_adds_pounds_to_dollars(shop):
    client, course_id = shop
    first = db.session.get(Course, course_id)
    second = Course(title="Second", slug="second", instructor_id=first.instructor_id, category_id=first.category_id,
                    status="published", access_type="general", price=590)
    bundle = Bundle(title="Both", slug="both", price=1200, price_usd=60, access_type="general",
                    status="published", courses=[first, second])
    db.session.add_all([second, bundle])
    db.session.commit()
    seen = lambda headers: client.get("/api/v1/bundles/both", headers=headers).get_json()["bundle"]  # noqa: E731
    assert (seen(EGYPT)["price"], seen(EGYPT)["courses_total"]) == (1200.0, 1580.0)
    assert (seen(ABROAD)["price"], seen(ABROAD)["currency"], seen(ABROAD)["courses_total"]) == (60.0, "USD", 0.0)
    second.price_usd = 30
    db.session.commit()
    assert seen(ABROAD)["courses_total"] == 80.0


# ---- what each visitor is charged ----

def test_checkout_charges_the_dollar_price_in_pounds(shop):
    client, course_id = shop
    student = _headers(client)
    target = {"kind": "enroll", "course_id": course_id}

    local = client.post("/api/v1/payment/checkout", json=target, headers={**student, **EGYPT}).get_json()
    query = _query(local["url"])
    assert (query["amount"], query["currency"], query["allowedMethods"]) == ("990.00", "EGP", "card,wallet")

    quote = client.get(f"/api/v1/payment/quote?course_id={course_id}", headers={**student, **ABROAD}).get_json()
    assert (quote["expected_amount"], quote["currency"], quote["charge_amount"]) == (50.0, "USD", 2700.0)
    # Asking for another currency or amount changes nothing.
    abroad = client.post("/api/v1/payment/checkout", headers={**student, **ABROAD},
                         json={**target, "currency": "EGP", "amount": 990}).get_json()
    query = _query(abroad["url"])
    assert (query["amount"], query["currency"], query["allowedMethods"]) == ("2700.00", "EGP", "card")
    payment = db.session.get(Payment, abroad["payment_id"])
    assert (float(payment.amount), payment.currency) == (2700.0, "EGP")
    assert (float(payment.usd_amount), float(payment.usd_rate)) == (50.0, 54.0)

    assert _webhook(client, payment.id, amount="2700.00").get_json()["outcome"] == "paid"
    db.session.refresh(payment)
    assert payment.status == "paid"


def test_codes_and_renewals_abroad(shop):
    client, course_id = shop
    db.session.add_all([PromoCode(code="TEN", kind="percent", value=10),
                        PromoCode(code="FLAT", kind="fixed", value=540)])
    db.session.commit()
    student = {**_headers(client), **ABROAD}
    quote = lambda **q: client.get("/api/v1/payment/quote", headers=student,  # noqa: E731
                                   query_string={"course_id": course_id, **q}).get_json()
    ten = quote(code="TEN")
    assert (ten["discount"], ten["final_amount"], ten["charge_amount"]) == (5.0, 45.0, 2430.0)
    flat = quote(code="FLAT")   # 540 pounds off, which is 10 dollars at this rate
    assert (flat["discount"], flat["final_amount"], flat["charge_amount"]) == (10.0, 40.0, 2160.0)

    order = client.post("/api/v1/payment/checkout", headers=student,
                        json={"kind": "enroll", "course_id": course_id, "code": "TEN"}).get_json()
    assert _query(order["url"])["amount"] == "2430.00"
    assert float(db.session.get(Payment, order["payment_id"]).usd_amount) == 45.0
    _webhook(client, order["payment_id"], amount="2430.00")

    renewal = quote(kind="renewal")
    assert renewal["currency"] == "USD"
    assert renewal["expected_amount"] == round(50 * renewal["renewal_percent"] / 100, 2)
    assert renewal["charge_amount"] == round(renewal["expected_amount"] * 54, 2)


def test_the_app_is_quoted_in_the_pounds_it_labels(shop):
    """buy_screen.dart writes "EGP" after the figure whatever the server says."""
    client, course_id = shop
    quote = client.get(f"/api/v1/payment/quote?course_id={course_id}", headers={
        **_headers(client), **ABROAD, "User-Agent": "BaytaraApp/1"}).get_json()
    assert (quote["expected_amount"], quote["final_amount"], quote["currency"]) == (2700.0, 2700.0, "EGP")


# ---- the rate ----

def test_no_rate_means_no_charge(shop):
    client, course_id = shop
    db.session.delete(db.session.get(Setting, "usd_rate_manual"))
    db.session.commit()
    student = _headers(client)
    refused = client.post("/api/v1/payment/checkout", headers={**student, **ABROAD},
                          json={"kind": "enroll", "course_id": course_id})
    assert (refused.status_code, refused.get_json()["error"]) == (503, "rate_unavailable")
    assert Payment.query.count() == 0
    assert client.post("/api/v1/payment/checkout", headers={**student, **EGYPT},
                       json={"kind": "enroll", "course_id": course_id}).status_code == 201


def test_the_daily_rate_is_stored_reused_and_replaceable(kashier_app, monkeypatch):
    app, _ = kashier_app
    app.config["USD_RATE_FETCH"] = True
    monkeypatch.setattr(usd_rate, "_failed_at", 0.0)
    answers = [53.9, None, None, 60.0]
    calls = []
    monkeypatch.setattr(usd_rate, "_fetch", lambda: calls.append(1) or answers.pop(0))
    now = datetime(2026, 12, 25, tzinfo=timezone.utc)

    assert usd_rate.automatic(now) == 53.9
    assert usd_rate.automatic(now + timedelta(hours=5)) == 53.9 and len(calls) == 1
    # The source is down: yesterday's rate still serves, last week's does not, and the
    # failure is not retried for every buyer.
    assert usd_rate.automatic(now + timedelta(days=1)) == 53.9 and len(calls) == 2
    assert usd_rate.automatic(now + timedelta(days=8)) is None and len(calls) == 2

    db.session.add(Setting(key="usd_rate_manual", value="55.5"))
    db.session.commit()
    assert usd_rate.current() == 55.5
    db.session.get(Setting, "usd_rate_manual").value = ""
    db.session.commit()
    assert usd_rate.parse("0.018") is None and usd_rate.parse("abc") is None


# ---- the admin ----

def test_the_admin_sets_both_prices(shop):
    client, course_id = shop
    admin = {**_headers(client, "kashier-admin@example.test", register=False), **ABROAD}
    url = f"/api/v1/admin/courses/{course_id}"
    # Sitting abroad does not hide the pound price from the person who sets it.
    course = client.patch(url, headers=admin, json={"price_usd": 45}).get_json()["course"]
    assert (course["price"], course["currency"], course["price_usd"]) == (990.0, "EGP", 45.0)
    # An edit that does not mention it leaves it alone; blank removes it; nonsense is refused.
    assert client.patch(url, headers=admin, json={"title": "New"}).get_json()["course"]["price_usd"] == 45.0
    bad = client.patch(url, headers=admin, json={"price_usd": -3})
    assert (bad.status_code, bad.get_json()["errors"]) == (422, ["invalid_price_usd"])
    assert client.patch(url, headers=admin, json={"price_usd": ""}).get_json()["course"]["price_usd"] is None

    instructor = User.query.filter_by(role="instructor").first()
    created = client.post("/api/v1/admin/courses", headers=admin, json={
        "title": "Created", "instructor_id": instructor.id, "category_id": Category.query.first().id,
        "price": 590, "price_usd": 30, "status": "published"}).get_json()["course"]
    assert (created["price"], created["price_usd"]) == (590.0, 30.0)


def test_saving_settings_checks_the_rate_and_never_overwrites_the_daily_one(shop):
    client, _ = shop
    today = {"rate": 53.9, "fetched_at": datetime.now(timezone.utc).isoformat()}
    db.session.add(Setting(key="usd_rate_auto", value=today))
    db.session.commit()
    admin = _headers(client, "kashier-admin@example.test", register=False)
    save = lambda body: client.put("/api/v1/admin/settings", headers=admin, json=body)  # noqa: E731
    assert save({"usd_rate_manual": "5000"}).get_json()["errors"] == ["invalid_usd_rate_manual"]
    assert save({"usd_rate_manual": "", "usd_rate_auto": {"rate": 1}}).status_code == 200
    db.session.expire_all()
    assert json.loads(json.dumps(db.session.get(Setting, "usd_rate_auto").value)) == today
    assert usd_rate.current() == 53.9
