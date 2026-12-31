"""What happens to access when money moves: a payment confirmed, or given back.

Every way we can learn about a Kashier payment ends here, so they all follow one set of rules:
  * its server notice (webhook) and the browser's return, both signed;
  * its own order list, read by `check_payments` (every ten minutes, deploy/baytara-payments.*)
    and at checkout, which finds what a lost notice would have told us.

Callers commit, except where a function says it does.
"""
from datetime import datetime, timedelta, timezone

from flask import current_app

from ..extensions import db
from ..models import (
    Bundle, Course, Enrollment, Lesson, Payment, User, VideoEntitlement, push_notification,
)
from ..models.learning import _aware, merge_access_expiry
from . import kashier, meta_events

# Money that arrived once. A payment in any of these is never granted (again): a refunded
# buyer still holds the signed link Kashier sent them back on, and opening it used to buy the
# course a second time for nothing (2026-12-31).
SETTLED = ("paid", "refunded", "partially_refunded")


def _now():
    return datetime.now(timezone.utc)


# ------------------------------ access ------------------------------

def enroll_course(uid, course, access_days):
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


def apply_paid(p):
    """Grant access for a paid payment. Caller wraps this in one atomic commit
    (البند2 SQL-Transaction). Idempotent: a re-delivered 'paid' webhook is a no-op.
    True only for the call that actually made it paid."""
    if p.status in SETTLED:
        return False
    # Claim before granting. The browser's return and Kashier's webhook can arrive
    # together in two workers; only the one whose UPDATE flips the row from not-paid to
    # paid grants anything, and the other finds nothing to claim.
    claimed = (Payment.query.filter(Payment.id == p.id, Payment.status.notin_(SETTLED))
               .update({"status": "paid", "paid_at": _now()}, synchronize_session=False))
    if not claimed:
        db.session.refresh(p)
        return False
    p.status = "paid"
    p.paid_at = _now()
    _warn_if_paid_twice(p)
    if p.kind == "renewal":
        course = db.session.get(Course, p.course_id)
        enr = Enrollment.query.filter_by(user_id=p.user_id, course_id=p.course_id).first() \
            or enroll_course(p.user_id, course, course.access_days)
        enr.status = "active"
        enr.extend(course.access_days)
        push_notification(p.user_id, "payment_approved", "تم تجديد اشتراكك ✅",
                          f"تم تمديد صلاحية «{course.title}». تابع التعلّم الآن.")
    elif p.kind == "bundle":
        bundle = db.session.get(Bundle, p.bundle_id)
        for c in bundle.courses:
            enroll_course(p.user_id, c, bundle.access_days)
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
        enroll_course(p.user_id, course, course.access_days)
        push_notification(p.user_id, "payment_approved", "تم قبول دفعتك ✅",
                          f"تم تفعيل اشتراكك في «{course.title}». ابدأ التعلّم الآن.")
    return True


def cancel_enrollment(e, reason, by=None):
    """Take a learner off a course. The row and its progress stay."""
    e.status = "cancelled"
    e.cancelled_at = _now()
    e.cancel_reason = reason
    e.cancelled_by = by
    # enrolled_count is what the course card advertises and what the "popular" sort reads, so
    # a removed learner comes back off it. Floored: the counter predates this and some rows
    # were bumped without a matching enrollment.
    if e.course:
        e.course.enrolled_count = max((e.course.enrolled_count or 0) - 1, 0)


def _still_paid_for(p, course_id=None, video_id=None):
    """Whether another payment of the same buyer, not given back and not run out, covers this
    item too."""
    others = Payment.query.filter(Payment.user_id == p.user_id, Payment.id != p.id,
                                  Payment.status.in_(("paid", "partially_refunded"))).all()
    for other in others:
        if other.kind == "bundle":
            inside = other.bundle.courses if course_id is not None else other.bundle.videos
            covers, days = (course_id or video_id) in [i.id for i in inside], other.bundle.access_days
        elif course_id is not None:
            covers, days = other.course_id == course_id, other.course and other.course.access_days
        else:
            covers, days = other.video_id == video_id, other.video and other.video.access_days
        ends = Enrollment.compute_expiry(days, _aware(other.paid_at)) if other.paid_at else None
        if covers and (ends is None or ends > _now()):
            return True
    return False


def _close_access(p, reason):
    """Undo what a fully refunded payment opened, and nothing it did not."""
    if p.kind == "renewal":
        # The first purchase still stands; only the time this one added goes.
        e = Enrollment.query.filter_by(user_id=p.user_id, course_id=p.course_id).first()
        if e and e.expires_at and p.course and p.course.access_days:
            e.expires_at = e.expires_at - timedelta(days=int(p.course.access_days))
        return
    courses = p.bundle.courses if p.kind == "bundle" and p.bundle else ([p.course] if p.course else [])
    videos = p.bundle.videos if p.kind == "bundle" and p.bundle else ([p.video] if p.video else [])
    for course in courses:
        e = Enrollment.query.filter_by(user_id=p.user_id, course_id=course.id, status="active").first()
        if e and not _still_paid_for(p, course_id=course.id):
            cancel_enrollment(e, reason)
    for video in videos:
        v = VideoEntitlement.query.filter_by(user_id=p.user_id, video_id=video.id, status="active").first()
        if v and not _still_paid_for(p, video_id=video.id):
            v.status = "revoked"


# ------------------------------ telling the admins ------------------------------

def _tell_admins(title, body):
    for admin in User.query.filter_by(role="admin", is_active=True).all():
        push_notification(admin.id, "payment_alert", title, body)


def _named(p):
    bought = p.course or p.bundle or p.video
    buyer = db.session.get(User, p.user_id)
    return (f"عملية رقم {p.id}: {float(p.amount):g} {p.currency}، «{getattr(bought, 'title', '') or '-'}»، "
            f"{buyer.name if buyer else '-'} ({buyer.email if buyer else '-'})")


def _warn_if_paid_twice(p):
    """Two checkout tabs, or paying again because a confirmation was slow. Both payments are
    real money, so someone has to give one back; the site cannot decide that."""
    twin = (Payment.query.filter_by(user_id=p.user_id, kind=p.kind, course_id=p.course_id,
                                    bundle_id=p.bundle_id, video_id=p.video_id, status="paid")
            .filter(Payment.id != p.id, Payment.paid_at >= _now() - timedelta(hours=24)).first())
    if twin:
        _tell_admins("طالب دفع مرتين لنفس الشيء",
                     f"{_named(p)}. الدفعة الأولى كانت العملية رقم {twin.id}. راجعها على كاشير وردّ واحدة منهم.")


# ------------------------------ Kashier ------------------------------

def kashier_payment(result):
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


def settle_kashier(result):
    """Apply one verified Kashier answer, from the webhook, the browser's return or the order
    list. Returns (payment or None, outcome) and commits. Idempotent: the second answer for
    the same payment changes nothing."""
    p = kashier_payment(result)
    if not p:
        current_app.logger.warning("kashier answer for an order that is not ours: %s",
                                   result.get("merchant_order_id"))
        return None, "unknown_payment"
    # A payment is settled only by the key of the mode it was opened in, and a practice
    # payment only while the site is practising.
    if result.get("mode") != p.invoice_key or (p.is_test and kashier.mode() == "live"):
        current_app.logger.warning("kashier %s answer refused for %s payment %s",
                                   result.get("mode"), p.invoice_key, p.id)
        return p, "wrong_mode"
    if result["status"] == "refunded":
        return p, _refund_notice(p)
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
    if p.status in SETTLED:
        return p, p.status
    p.payment_method = result.get("payment_method") or p.payment_method
    p.reference_number = result.get("kashier_order_id") or result.get("transaction_id") or p.reference_number
    newly_paid = False
    try:
        if result["status"] == "paid":
            newly_paid = apply_paid(p)
        elif result["status"] == "failed":
            p.status = "failed"
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        raise
    if newly_paid:
        meta_events.purchased(p, db.session.get(User, p.user_id))
    return p, p.status if p.status in SETTLED else result["status"]


def _refund_notice(p):
    """Kashier's docs do not say whether a refund notice carries the part given back or the
    whole order, so the notice only says "look": the figure comes from the order itself."""
    try:
        order = _ask_kashier(p)
    except kashier.KashierError as e:
        current_app.logger.warning("kashier refund notice for payment %s could not be checked: %s", p.id, e)
        _tell_admins("إشعار استرداد من كاشير محتاج مراجعة", _named(p))
        db.session.commit()
        return "refund_unchecked"
    if order:
        _apply_order(p, order)
    return p.status


def _ask_kashier(p, timeout=10):
    return kashier.fetch_orders(p.invoice_key, kashier.order_id_for(p.id),
                                since=p.created_at - timedelta(days=1), timeout=timeout).get(p.id)


def record_refund(p, returned):
    """Bring our record up to what Kashier has given back in total, and commit. Never down: an
    admin may have recorded a refund they have not sent yet. True when it changed something."""
    # Two workers can hear about the same refund; the second one waits, then finds it done.
    p = Payment.query.filter_by(id=p.id).with_for_update().populate_existing().one()
    amount = float(p.amount)
    returned = min(round(float(returned or 0), 2), amount)
    if returned <= float(p.refunded_amount or 0) or p.status not in SETTLED:
        db.session.rollback()
        return False
    p.refunded_amount = returned
    p.refunded_at = _now()
    p.refund_reason = p.refund_reason or "مبلغ مردود من كاشير"
    p.status = "refunded" if returned >= amount else "partially_refunded"
    if p.status == "refunded":
        _close_access(p, "تم رد المبلغ بالكامل")
        push_notification(p.user_id, "payment_refunded", "تم رد المبلغ",
                          f"تم رد {returned:g} {p.currency} بنفس وسيلة الدفع، واتقفل الاشتراك المرتبط بيها.")
    else:
        push_notification(p.user_id, "payment_refunded", "تم رد جزء من المبلغ",
                          f"تم رد {returned:g} {p.currency} بنفس وسيلة الدفع. اشتراكك مستمر.")
    _tell_admins("تم تسجيل استرداد من كاشير", f"{_named(p)}. إجمالي المردود {returned:g} {p.currency}.")
    db.session.commit()
    return True


def _apply_order(p, order):
    """Bring one payment in line with the order Kashier holds for it."""
    if p.status not in SETTLED:
        if order["captured"] <= 0:
            return None
        if order["returned"] >= order["captured"]:
            # Paid and given back before we heard of either: nothing was opened, or will be.
            p.status, p.refunded_amount, p.refunded_at = "refunded", p.amount, _now()
            db.session.commit()
            return "refunded"
        _, outcome = settle_kashier({
            "status": "paid", "mode": order["mode"], "amount": order["captured"],
            "currency": order["currency"], "payment_method": order["payment_method"],
            "merchant_order_id": kashier.order_id_for(p.id),
            "kashier_order_id": order["kashier_order_id"],
        })
        if outcome == "amount_mismatch":
            return outcome
        if p.status in SETTLED and order["returned"] > 0:
            record_refund(p, order["returned"])
        return "recovered" if p.status in SETTLED else None
    if order["returned"] <= float(p.refunded_amount or 0):
        return None
    return "refunded" if record_refund(p, order["returned"]) else None


def check_payments(days):
    """Compare our payments with Kashier's list of the last `days` days. Returns
    {outcome: [payment ids]}. Raises KashierError when Kashier cannot be asked."""
    in_mode = kashier.mode()
    since = _now() - timedelta(days=days)
    orders = kashier.fetch_orders(in_mode, since=since, timeout=30)
    changed = {}
    for pid, order in orders.items():
        p = db.session.get(Payment, pid)
        if not p or p.gateway != "kashier" or p.invoice_key != in_mode:
            continue
        outcome = _apply_order(p, order)
        if outcome:
            changed.setdefault(outcome, []).append(pid)
    return changed


def check_payment(p, timeout=6):
    """Ask Kashier about one payment that is still waiting. True when it turned out paid."""
    if (p.gateway != "kashier" or p.status not in ("pending", "failed") or p.invoice_key != kashier.mode()
            or _aware(p.created_at) < _now() - timedelta(days=2)):
        return False
    try:
        order = _ask_kashier(p, timeout)
    except kashier.KashierError as e:
        # Selling must not stop because Kashier's order list does not answer.
        current_app.logger.warning("kashier could not be asked about payment %s: %s", p.id, e)
        return False
    return bool(order) and _apply_order(p, order) == "recovered"


def settle_waiting(user_id, kind, course_id, bundle_id, video_id):
    """Before the same buyer is sent to pay for the same thing again: did an earlier attempt
    of the last day go through without us hearing of it? A buyer whose wallet payment was
    never confirmed would otherwise pay twice."""
    waiting = (Payment.query.filter(
        Payment.user_id == user_id, Payment.gateway == "kashier", Payment.kind == kind,
        Payment.invoice_key == kashier.mode(), Payment.status.in_(("pending", "failed")),
        Payment.created_at >= _now() - timedelta(days=1))
        .order_by(Payment.id.desc()).limit(10).all())
    waiting = [p for p in waiting if (p.course_id, p.bundle_id, p.video_id) == (course_id, bundle_id, video_id)]
    return any([check_payment(p) for p in waiting[:3]])
