import json
import re
from datetime import datetime, timezone

from flask import Blueprint, jsonify, redirect, request, current_app
from flask_jwt_extended import get_jwt_identity, jwt_required, verify_jwt_in_request

from ...extensions import db
from ...models import (
    Bundle, Course, Enrollment, Lesson, Payment, Setting, User, VideoEntitlement, push_notification,
)
from ...models.payment import PAYMENT_KINDS
from ...models.learning import merge_access_expiry
from ...security import require_role
from ...services.catalog_access import access_is_paid, audience_error, video_is_standalone
from ...services import fawaterk, kashier, meta_events, promo as promo_service, usd_rate
from ...services.fawaterk import FawaterkError
from ...services.kashier import KashierError
from ...services.regional_price import applies_abroad
from ...services.visitor_country import visitor_is_abroad
from ...utils import baytara_app, renewal_percent

bp = Blueprint("payment", __name__)


def _uid():
    return int(get_jwt_identity())


def _now():
    return datetime.now(timezone.utc)


# ----------------------------- target resolution + grant -----------------------------

def _price(item, percent=100):
    """What this buyer owes for `item`: `expected` in pounds, which is what the gateway
    charges, plus the dollar price it came from when the buyer is outside Egypt."""
    usd = applies_abroad(item)
    if not usd:
        return {"expected": round(float(item.price) * percent / 100.0, 2), "usd": None, "rate": None}
    usd = round(usd * percent / 100.0, 2)
    rate = usd_rate.current()
    return {"expected": round(usd * rate, 2) if rate else None, "usd": usd, "rate": rate}


def _resolve_target(kind, course_id, bundle_id, video_id, uid):
    """The purchase target with its price, or an error. A dollar price with no usable
    exchange rate cannot be charged, so it is refused rather than guessed."""
    ctx, err = _purchase_target(kind, course_id, bundle_id, video_id, uid)
    if not err and ctx["expected"] is None:
        return None, (jsonify(error="rate_unavailable"), 503)
    return ctx, err


def _purchase_target(kind, course_id, bundle_id, video_id, uid):
    """Validate the purchase target and compute the expected amount.
    Returns (ctx, error_tuple). ctx includes exactly one purchase target."""
    if kind not in PAYMENT_KINDS:
        return None, (jsonify(error="invalid_payment_kind"), 422)

    buyer = db.session.get(User, uid)
    if kind == "video":
        video = Lesson.query.filter_by(id=video_id, status="published").first() if video_id else None
        if not video:
            return None, (jsonify(error="video_not_found"), 404)
        if not video_is_standalone(video):
            return None, (jsonify(error="video_not_standalone"), 409)
        if not access_is_paid(video.access_type):
            return None, (jsonify(error="not_purchasable"), 409)
        reason = audience_error(buyer, video.access_type)
        if reason:
            return None, (jsonify(error=reason), 403)
        entitlement = VideoEntitlement.query.filter_by(
            user_id=uid, video_id=video.id, status="active",
        ).first()
        if entitlement and entitlement.has_access():
            return None, (jsonify(error="already_entitled"), 409)
        return {
            "kind": "video", "course": None, "bundle": None, "video": video,
            **_price(video), "title": video.title,
        }, None

    if kind == "bundle":
        bundle = Bundle.query.filter_by(id=bundle_id, status="published").first() if bundle_id else None
        if not bundle:
            return None, (jsonify(error="bundle_not_found"), 404)
        if not access_is_paid(bundle.access_type):
            return None, (jsonify(error="not_purchasable"), 409)
        reason = audience_error(buyer, bundle.access_type)
        if reason:
            return None, (jsonify(error=reason), 403)
        cids = [c.id for c in bundle.courses]
        vids = [video.id for video in bundle.videos]
        courses_covered = not cids
        if cids:
            active = {e.course_id for e in Enrollment.query.filter(
                Enrollment.user_id == uid, Enrollment.course_id.in_(cids), Enrollment.status == "active"
            ).all() if not e.is_expired()}
            courses_covered = set(cids) <= active
        videos_covered = not vids
        if vids:
            active_videos = {
                entitlement.video_id for entitlement in VideoEntitlement.query.filter(
                    VideoEntitlement.user_id == uid,
                    VideoEntitlement.video_id.in_(vids),
                    VideoEntitlement.status == "active",
                ).all() if entitlement.has_access()
            }
            videos_covered = set(vids) <= active_videos
        if (cids or vids) and courses_covered and videos_covered:
            return None, (jsonify(error="already_entitled"), 409)
        return {"kind": "bundle", "course": None, "bundle": bundle, "video": None,
                **_price(bundle), "title": bundle.title}, None

    course = Course.query.filter_by(id=course_id, status="published").first() if course_id else None
    if not course:
        return None, (jsonify(error="course_not_found"), 404)
    if not course.is_paid():
        return None, (jsonify(error="not_purchasable"), 409)  # free / vet_free
    buyer = db.session.get(User, uid)
    reason = audience_error(buyer, course.access_type)
    if reason:
        return None, (jsonify(error=reason), 403)
    enr = Enrollment.query.filter_by(user_id=uid, course_id=course.id, status="active").first()

    if kind == "renewal":
        if not enr:
            return None, (jsonify(error="not_enrolled"), 409)
        if not course.access_days:
            return None, (jsonify(error="course_is_lifetime"), 409)
        return {"kind": "renewal", "course": course, "bundle": None, "video": None,
                **_price(course, renewal_percent()), "title": course.title}, None

    if enr and not enr.is_expired():
        return None, (jsonify(error="already_enrolled"), 409)
    return {"kind": "enroll", "course": course, "bundle": None, "video": None,
            **_price(course), "title": course.title}, None


def _enroll_course(uid, course, access_days):
    """Upsert an active enrollment; bump count only on first enroll; fresh access window."""
    enr = Enrollment.query.filter_by(user_id=uid, course_id=course.id).first()
    if enr:
        expires_at = merge_access_expiry(enr.status, enr.expires_at, access_days)
        # Buying back a seat an admin removed puts the learner on the counter again;
        # cancelling took them off it, so without this the course would undercount.
        if enr.status == "cancelled":
            course.enrolled_count = (course.enrolled_count or 0) + 1
            enr.cancelled_at = enr.cancel_reason = enr.cancelled_by = None
        enr.status = "active"
        enr.expires_at = expires_at
    else:
        enr = Enrollment(user_id=uid, course_id=course.id, source="purchase", status="active",
                         expires_at=Enrollment.compute_expiry(access_days))
        db.session.add(enr)
        course.enrolled_count = (course.enrolled_count or 0) + 1
    return enr


def _grant_video(uid, video, access_days, source):
    """Upsert one active video entitlement with a fresh access window."""
    entitlement = VideoEntitlement.query.filter_by(user_id=uid, video_id=video.id).first()
    if entitlement:
        expires_at = merge_access_expiry(entitlement.status, entitlement.expires_at, access_days)
        entitlement.status = "active"
        entitlement.source = source
        entitlement.expires_at = expires_at
    else:
        entitlement = VideoEntitlement(
            user_id=uid, video_id=video.id, source=source, status="active",
            expires_at=Enrollment.compute_expiry(access_days),
        )
        db.session.add(entitlement)
    return entitlement


def _apply_paid(p):
    """Grant access for a paid payment. Caller wraps this in one atomic commit
    (البند2 SQL-Transaction). Idempotent: a re-delivered 'paid' webhook is a no-op.
    True only for the call that actually made it paid."""
    if p.status == "paid":
        return False
    # Claim before granting. The browser's return and Kashier's webhook can arrive
    # together in two workers; only the one whose UPDATE flips the row from not-paid to
    # paid grants anything, and the other finds nothing to claim.
    claimed = (Payment.query.filter(Payment.id == p.id, Payment.status != "paid")
               .update({"status": "paid", "paid_at": _now()}, synchronize_session=False))
    if not claimed:
        db.session.refresh(p)
        return False
    p.status = "paid"
    p.paid_at = _now()
    if p.kind == "renewal":
        course = db.session.get(Course, p.course_id)
        enr = Enrollment.query.filter_by(user_id=p.user_id, course_id=p.course_id).first() \
            or _enroll_course(p.user_id, course, course.access_days)
        enr.status = "active"
        enr.extend(course.access_days)
        push_notification(p.user_id, "payment_approved", "تم تجديد اشتراكك ✅",
                          f"تم تمديد صلاحية «{course.title}». تابع التعلّم الآن.")
    elif p.kind == "bundle":
        bundle = db.session.get(Bundle, p.bundle_id)
        for c in bundle.courses:
            _enroll_course(p.user_id, c, bundle.access_days)
        for video in bundle.videos:
            _grant_video(p.user_id, video, bundle.access_days, "bundle")
        push_notification(p.user_id, "payment_approved", "تم قبول دفعتك ✅",
                          f"تم تفعيل اشتراكك في حزمة «{bundle.title}».")
    elif p.kind == "video":
        video = db.session.get(Lesson, p.video_id)
        _grant_video(p.user_id, video, video.access_days, "purchase")
        push_notification(p.user_id, "payment_approved", "تم قبول دفعتك ✅",
                          f"تم تفعيل وصولك إلى «{video.title}».")
    else:  # enroll
        course = db.session.get(Course, p.course_id)
        _enroll_course(p.user_id, course, course.access_days)
        push_notification(p.user_id, "payment_approved", "تم قبول دفعتك ✅",
                          f"تم تفعيل اشتراكك في «{course.title}». ابدأ التعلّم الآن.")
    return True


# ----------------------------- student -----------------------------

@bp.get("/payment/quote")
@jwt_required()
def payment_quote():
    """Expected amount + title for an enroll/renewal/bundle purchase."""
    kind = request.args.get("kind", "enroll")
    ctx, err = _resolve_target(
        kind, request.args.get("course_id", type=int), request.args.get("bundle_id", type=int),
        request.args.get("video_id", type=int), _uid(),
    )
    if err:
        body, code = err
        return body, code
    # The app prints "EGP" after a quote itself, so it is answered in pounds: the amount
    # that will be charged, rather than "50 EGP" for a fifty-dollar course.
    usd, rate = (None if baytara_app() else ctx["usd"]), ctx["rate"]
    shown = usd or ctx["expected"]
    # `expected_amount`, `discount` and `final_amount` are in `currency`, the one the buyer
    # was shown. `charge_amount` is always pounds: what the gateway will actually take.
    body = dict(kind=ctx["kind"], expected_amount=shown, title=ctx["title"],
                currency="USD" if usd else "EGP", charge_amount=ctx["expected"],
                renewal_percent=renewal_percent() if kind == "renewal" else None,
                discount=0, final_amount=shown, promo=None, promo_error=None)

    # A code on the quote is a preview, so a bad one is reported rather than raised: the
    # buyer should still see the price they would pay without it, with a line saying why
    # the code did not apply.
    code = request.args.get("code")
    if code:
        applied, discount, final_amount, error = promo_service.apply(code, _uid(), ctx["expected"])
        if error:
            body["promo_error"] = error
        else:
            shown_final = _in_dollars(final_amount, rate) if usd else final_amount
            body.update(discount=round(shown - shown_final, 2), final_amount=shown_final,
                        charge_amount=final_amount,
                        promo={"code": applied.code, "kind": applied.kind,
                               "value": float(applied.value)})
    return jsonify(**body)


def _in_dollars(pounds, rate):
    """Codes are worked out in pounds, where a fixed discount is defined; this is only for
    showing the result to someone who was quoted in dollars."""
    return round(float(pounds) / rate, 2)


# Accounts an admin lets pay in Kashier's test mode besides the admins themselves: the
# client wanted to test buying from an ordinary student account, which sees the buy button
# an admin never does (client, 2026-12-21). Emails, separated by commas, spaces or lines.
# Prefixed secret_ so the public /settings never shows who they are.
PAYMENT_TESTERS_KEY = "secret_kashier_test_accounts"


def _payment_testers():
    row = db.session.get(Setting, PAYMENT_TESTERS_KEY)
    value = row.value if row and isinstance(row.value, str) else ""
    return {part.strip().lower() for part in re.split(r"[\s,;]+", value) if part.strip()}


def _viewer_may_test_pay():
    """A signed-in admin, or an account on the admin's payment-tester list."""
    try:
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
    except Exception:  # noqa: BLE001 - a bad or expired token is simply "not allowed"
        return False
    user = db.session.get(User, int(identity)) if identity else None
    if not user or not user.is_active:
        return False
    return user.role == "admin" or (user.email or "").lower() in _payment_testers()


def active_gateway():
    """Which gateway checkout should use, or None while neither is set up.

    Kashier wins when its keys are present: it is the one being onboarded, and having
    both configured at once is a migration window, not a permanent state.

    In Kashier's test mode only admins and the accounts they list as payment testers get it.
    Test mode accepts Kashier's published test cards, and a test payment is signed as validly
    as a real one, so offering it to the public would hand out courses for a card number
    anyone can look up.
    """
    if kashier.configured() and (kashier.mode() == "live" or _viewer_may_test_pay()):
        return "kashier"
    if fawaterk.configured():
        return "fawaterk"
    return None


@bp.get("/payment/gateway")
def gateway_status():
    """What the site can charge with right now. Public because the course page needs to
    know whether to offer a card button or say payment is not open yet -- a locked
    checkout that 503s after three form fields is worse than one that never appeared."""
    gateway = active_gateway()
    return jsonify(gateway=gateway, ready=bool(gateway))


@bp.post("/payment/checkout")
@jwt_required()
def checkout():
    """Create a pending Payment and a hosted checkout; return the redirect URL."""
    d = request.get_json() or {}
    kind = d.get("kind", "enroll")
    ctx, err = _resolve_target(kind, d.get("course_id"), d.get("bundle_id"), d.get("video_id"), _uid())
    if err:
        body, code = err
        return body, code
    gateway = active_gateway()
    if not gateway:
        return jsonify(error="gateway_not_configured"), 503

    user = db.session.get(User, _uid())

    # The charge is recomputed here from the code alone. The client sends a string; it
    # never sends an amount, and the figure it showed on the quote is not trusted -- the
    # code could have expired or hit its cap between the two calls.
    #
    # A bad code fails the checkout rather than quietly charging full price: someone who
    # typed a code and then saw the full amount leave their account has been overcharged
    # as far as they are concerned, whatever the small print says.
    charge, discount, applied = ctx["expected"], 0, None
    code = (d.get("code") or "").strip()
    if code:
        applied, discount, charge, error = promo_service.apply(code, user.id, ctx["expected"])
        if error:
            return jsonify(error=error), 422

    p = Payment(user_id=user.id, kind=ctx["kind"],
                course_id=ctx["course"].id if ctx["course"] else None,
                bundle_id=ctx["bundle"].id if ctx["bundle"] else None,
                video_id=ctx["video"].id if ctx["video"] else None,
                promo_code_id=applied.id if applied else None,
                discount=discount or 0,
                amount=charge, currency="EGP", status="pending", gateway=gateway,
                usd_amount=_in_dollars(charge, ctx["rate"]) if ctx["usd"] else None,
                usd_rate=ctx["rate"])
    db.session.add(p)
    db.session.flush()  # assign p.id, which is the order reference both gateways echo back

    site = current_app.config["SITE_URL"].rstrip("/")
    if gateway == "kashier":
        order_id = kashier.order_id_for(p.id)
        try:
            # The return goes to our API, not straight to the page: Kashier signs every
            # query param it sends back, so the redirect URL must carry none of ours.
            url = kashier.checkout_url(
                charge, "EGP", order_id,
                redirect_url=f"{site}/api/v1/payment/kashier/return",
                webhook_url=f"{site}/api/v1/payment/kashier/webhook",
                language=user.locale or "ar",
                card_only=visitor_is_abroad(),
            )
        except KashierError as e:
            db.session.rollback()
            return jsonify(error="gateway_error", detail=str(e)), 502
        p.invoice_id = order_id
        p.invoice_key = kashier.mode()   # the mode the link was signed in, for the record
        p.pay_url = url
        started = meta_events.checkout_started(p, user)
        db.session.commit()
        return jsonify(url=url, payment_id=p.id, gateway=gateway, **meta_events.track(started)), 201

    parts = (user.name or "").strip().split(" ", 1)
    customer = {"first_name": parts[0] or "Baytara", "last_name": (parts[1] if len(parts) > 1 else "."),
                "email": user.email, "phone": user.phone or ""}
    items = [{"name": ctx["title"][:120], "price": float(charge), "quantity": 1}]
    redirect_urls = {
        "successUrl": f"{site}/payment/callback?status=success&pid={p.id}",
        "failUrl": f"{site}/payment/callback?status=fail&pid={p.id}",
        "pendingUrl": f"{site}/payment/callback?status=pending&pid={p.id}",
        "webhookUrl": f"{site}/api/v1/payment/fawaterk/webhook",
    }
    try:
        r = fawaterk.create_invoice_link(charge, "EGP", customer, items,
                                         {"payment_id": p.id}, redirect_urls)
    except FawaterkError as e:
        db.session.rollback()
        return jsonify(error="gateway_error", detail=str(e)), 502
    p.invoice_id = r["invoice_id"]
    p.invoice_key = r["invoice_key"]
    p.pay_url = r["url"]
    started = meta_events.checkout_started(p, user)
    db.session.commit()
    return jsonify(url=r["url"], payment_id=p.id, gateway=gateway, **meta_events.track(started)), 201


@bp.get("/payment/mine")
@jwt_required()
def my_payments():
    rows = Payment.query.filter_by(user_id=_uid()).order_by(Payment.created_at.desc()).all()
    return jsonify(payments=[p.to_dict() for p in rows])


@bp.get("/payment/<int:pid>")
@jwt_required()
def payment_status(pid):
    p = db.session.get(Payment, pid)
    if not p or p.user_id != _uid():
        return jsonify(error="not_found"), 404
    return jsonify(payment=p.to_dict(), **meta_events.track(meta_events.purchase_twin(p)))


# ----------------------------- Fawaterak webhook (public, HMAC-verified) -----------------------------

@bp.post("/payment/fawaterk/webhook")
def fawaterk_webhook():
    payload = request.get_json(silent=True) or {}
    res = fawaterk.verify_webhook(payload)
    if not res.get("ok"):
        return jsonify(error="invalid_signature"), 400

    # locate the payment: prefer our echoed payLoad.payment_id, else invoice_id
    pl = res.get("pay_load")
    if isinstance(pl, str):
        try:
            pl = json.loads(pl)
        except ValueError:
            pl = None
    pid = pl.get("payment_id") if isinstance(pl, dict) else None
    p = db.session.get(Payment, pid) if pid else \
        Payment.query.filter_by(invoice_id=res.get("invoice_id")).first()
    if not p:
        return jsonify(error="unknown_payment"), 404

    p.payment_method = res.get("payment_method") or p.payment_method
    p.reference_number = res.get("reference_number") or p.reference_number
    newly_paid = False
    try:
        if res["status"] == "paid":
            newly_paid = _apply_paid(p)  # atomic grant
        elif res["status"] in ("failed", "expired", "refunded") and p.status != "paid":
            p.status = res["status"]
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        raise
    if newly_paid:
        meta_events.purchased(p, db.session.get(User, p.user_id))
    return jsonify(ok=True)


# ----------------------------- Kashier webhook (public, signature-verified) -----------------------------

def _kashier_payment(result):
    """The Payment a Kashier answer belongs to: our "BT-<id>" order id comes back as
    merchantOrderId. Later events on the same purchase (a refund) can also be matched on
    the Kashier order id the first answer left behind."""
    for reference in (result.get("merchant_order_id"), result.get("order_reference")):
        pid = kashier.payment_id_from(reference)
        if pid:
            payment = db.session.get(Payment, pid)
            if payment and payment.gateway == "kashier":
                return payment
    order_id = result.get("kashier_order_id")
    if order_id:
        return Payment.query.filter_by(reference_number=order_id, gateway="kashier").first()
    return None


def _settle_kashier(result):
    """Apply one verified Kashier answer, from the webhook or the browser's return.
    Returns (payment or None, outcome). Idempotent: the second answer for the same
    payment changes nothing."""
    p = _kashier_payment(result)
    if not p:
        current_app.logger.warning("kashier answer for an order that is not ours: %s",
                                   result.get("merchant_order_id"))
        return None, "unknown_payment"
    # A correctly signed answer for the wrong amount is not this purchase. Credit what
    # Kashier says arrived, and when that is not what was asked, grant nothing.
    if result["status"] == "paid":
        try:
            charged = float(result.get("amount") or 0)
        except (TypeError, ValueError):
            charged = 0.0
        if round(charged, 2) != round(float(p.amount), 2) or (result.get("currency") or p.currency) != p.currency:
            current_app.logger.warning(
                "kashier amount mismatch on payment %s: charged %s %s, expected %s %s",
                p.id, charged, result.get("currency"), float(p.amount), p.currency,
            )
            return p, "amount_mismatch"
    p.payment_method = result.get("payment_method") or p.payment_method
    p.reference_number = result.get("kashier_order_id") or result.get("transaction_id") or p.reference_number
    newly_paid = False
    try:
        if result["status"] == "paid":
            newly_paid = _apply_paid(p)
        elif result["status"] == "refunded":
            p.status = "refunded"
        elif result["status"] == "failed" and p.status != "paid":
            p.status = "failed"
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        raise
    if newly_paid:
        meta_events.purchased(p, db.session.get(User, p.user_id))
    return p, result["status"]


@bp.post("/payment/kashier/webhook")
def kashier_webhook():
    """Kashier's server-to-server notice. Only a bad signature is refused: anything signed
    and understood answers 200, or Kashier keeps retrying something we have already
    decided about (an order that is not ours, a wrong amount, a repeat)."""
    payload = request.get_json(silent=True) or {}
    result = kashier.verify_webhook(payload, request.headers.get("x-kashier-signature"))
    if not result.get("ok"):
        return jsonify(error="invalid_signature"), 400
    _, outcome = _settle_kashier(result)
    return jsonify(ok=True, outcome=outcome)


@bp.get("/payment/kashier/return")
def kashier_return():
    """Where the hosted page sends the buyer back. The query is signed by Kashier, so a
    verified SUCCESS settles exactly as the webhook would (a wallet confirmed by USSD may
    only ever be seen here or only there). Then on to the result page, which reads the
    outcome from our own record."""
    site = current_app.config["SITE_URL"].rstrip("/")
    result = kashier.verify_return(list(request.args.items(multi=True)))
    pid = kashier.payment_id_from(result.get("merchant_order_id"))
    if not result.get("ok") or not pid:
        # Not proof of anything, so nothing is settled from it. But the server notice may
        # already have settled this payment: Kashier has returned `serverError`, unsigned,
        # two seconds after its own notice confirmed it (2026-12-22), so the record decides.
        current_app.logger.warning("kashier return with a bad signature for %s", pid)
        known = db.session.get(Payment, pid) if pid else None
        status = "success" if known is not None and known.status == "paid" else "fail"
        return redirect(f"{site}/payment/callback?status={status}" + (f"&pid={pid}" if pid else ""))
    p, outcome = _settle_kashier(result)
    status = "fail" if outcome in ("failed", "amount_mismatch") else "success"
    return redirect(f"{site}/payment/callback?status={status}&pid={p.id if p else pid}")


# ----------------------------- admin (transactions, read-only) -----------------------------

@bp.get("/admin/payments")
@require_role("admin")
def admin_list():
    q = Payment.query
    status = request.args.get("status")
    if status:
        q = q.filter_by(status=status)
    rows = q.order_by(Payment.created_at.desc()).limit(500).all()
    paid = Payment.query.filter_by(status="paid").count()
    revenue = float(db.session.query(db.func.coalesce(db.func.sum(Payment.amount), 0))
                    .filter(Payment.status == "paid").scalar() or 0)
    return jsonify(payments=[p.to_dict(admin=True) for p in rows], paid_count=paid, revenue=revenue)


@bp.get("/admin/payments/<int:pid>")
@require_role("admin")
def admin_detail(pid):
    p = db.session.get(Payment, pid)
    if not p:
        return jsonify(error="not_found"), 404
    d = p.to_dict(admin=True)
    u = db.session.get(User, p.user_id)
    d["user"] = {"id": u.id, "name": u.name, "email": u.email} if u else None
    return jsonify(payment=d)
