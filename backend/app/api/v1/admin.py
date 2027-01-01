import os
import uuid

from flask import Blueprint, jsonify, request, send_file, current_app
from marshmallow import ValidationError, validate
from werkzeug.utils import secure_filename

from ...extensions import db
from datetime import datetime, timezone

from ...models import (
    User, UserDevice, Category, Course, CourseModule, Lesson, Bundle, Enrollment, InstapayPayment, Payment,
    Setting, Article, ContactMessage, Notification, BaytarianRequest, CourseVideo, LessonProgress,
    CourseReview, Certificate, LearningPath, PathCourse, LEVELS, VideoEntitlement, bundle_videos,
    push_notification, refresh_course_rating, VideoPlaybackSession, CourseExam, ExamQuestion, DeviceSwapRequest, Book,
    PromoCode,
)
from ...models.payment import PROMO_KINDS
from ...models.catalog import ACCESS_TYPES
from ...security import require_role, hash_password
from ...services.catalog_access import (
    FREE_ACCESS, CatalogValidationError, access_is_paid, validate_bundle_compatibility, validate_catalog_item,
    validate_course_bundle_compatibility, validate_video_bundle_compatibility,
)
from ...utils import slugify
from flask_jwt_extended import get_jwt_identity
from ...services import access_alignment, device_swaps, exam_authoring, exam_import, kashier, promo as promo_service, push, usd_rate, vdocipher_admin, vet_verification, video_poster, video_traffic
from ...services.account_deletion import delete_account
from ...services.settlement import SETTLED, cancel_enrollment
from ...services.vdocipher_admin import VdoCipherAdminError

bp = Blueprint("admin", __name__)
ROLES = ("student", "instructor", "admin")


def _uid():
    return int(get_jwt_identity())


# ------------------------------ dashboard ------------------------------

@bp.get("/storage")
@require_role("admin")
def storage():
    """Disk taken by self-hosted video, and how much room is left.

    Its own endpoint rather than another block on /admin/stats: this one touches the
    filesystem, and the dashboard should not wait on a disk walk to draw its counters.
    """
    from ...services import local_video

    report = local_video.usage(current_app)
    titles = {}
    ids = [row["lesson_id"] for row in report["largest"] if row["lesson_id"]]
    if ids:
        titles = {lesson.id: lesson.title
                  for lesson in Lesson.query.filter(Lesson.id.in_(ids)).all()}
    for row in report["largest"]:
        # A directory with no lesson behind it is an orphan the admin can delete.
        row["title"] = titles.get(row["lesson_id"])
    return jsonify(storage=report)



@bp.get("/stats")
@require_role("admin")
def stats():
    """Every figure the dashboard shows. One grouped query per dimension rather than
    a count per tile: the dashboard is the first screen an admin opens."""

    def grouped(model, column, keys, *only):
        rows = dict(db.session.query(column, db.func.count(model.id)).filter(*only).group_by(column).all())
        counts = {key: rows.get(key, 0) for key in keys}
        counts["total"] = sum(rows.values())
        return counts

    now = datetime.now(timezone.utc)
    enrollments = grouped(Enrollment, Enrollment.status, ("active", "cancelled"))
    # Expired seats still read as active in the row; they are the ones whose window
    # has closed, which is a different queue from a cancelled one.
    enrollments["expired"] = (Enrollment.query
                              .filter(Enrollment.status == "active",
                                      Enrollment.expires_at.isnot(None), Enrollment.expires_at <= now)
                              .count())

    # Practice payments (Kashier's test cards) are in the payments list, marked, and in no total.
    payments = grouped(Payment, Payment.status,
                       ("pending", "paid", "failed", "expired", "refunded", "partially_refunded"),
                       ~Payment.is_test)
    payments["revenue"] = Payment.sales()[1]
    payments["refunded_amount"] = float(
        db.session.query(db.func.coalesce(db.func.sum(Payment.refunded_amount), 0))
        .filter(~Payment.is_test).scalar() or 0)

    videos = grouped(Lesson, Lesson.status, ("draft", "published", "unpublished"))
    # A video nobody put in a course is the one an admin has to chase.
    videos["unassigned"] = (Lesson.query
                            .filter(~Lesson.id.in_(db.select(CourseVideo.video_id)),
                                    Lesson.course_id.is_(None))
                            .count())
    videos["no_provider"] = Lesson.query.filter(Lesson.vdocipher_video_id.is_(None)).count()

    users = grouped(User, User.role, ("student", "instructor", "admin"))
    users["inactive"] = User.query.filter_by(is_active=False).count()

    return jsonify(
        users=users,
        courses=grouped(Course, Course.status, ("draft", "published", "unpublished")),
        videos=videos,
        enrollments=enrollments,
        payments=payments,
        instapay=grouped(InstapayPayment, InstapayPayment.status, ("pending", "approved", "rejected")),
        baytarian=grouped(BaytarianRequest, BaytarianRequest.status, ("pending", "approved", "rejected")),
        catalog={
            "bundles": Bundle.query.count(),
            "paths": LearningPath.query.count(),
            "categories": Category.query.count(),
            "articles": Article.query.count(),
            "reviews": CourseReview.query.count(),
            "certificates": Certificate.query.count(),
        },
        messages={
            "total": ContactMessage.query.count(),
            "unread": ContactMessage.query.filter_by(is_read=False).count(),
        },
    )


# ------------------------------ users ------------------------------

def _user_json(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "phone": u.phone,
            "is_active": u.is_active, "is_baytarian": u.is_baytarian,
            "is_vet_student": u.is_vet_student,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "deleted_at": u.deleted_at.isoformat() if u.deleted_at else None,
            "headline": u.headline, "bio": u.bio, "avatar_url": u.avatar_url, "expertise": u.expertise or [],
            "name_en": u.name_en, "headline_en": u.headline_en, "bio_en": u.bio_en,
            "category_id": u.category_id, "max_devices": u.max_devices,
            "is_review_account": u.is_review_account,
            "category": u.category.to_dict() if u.category else None,
            "courses_count": Course.query.filter_by(instructor_id=u.id).count() if u.role == "instructor" else 0,
            "can_add_video": u.can_add_video, "can_edit_video": u.can_edit_video, "can_delete_video": u.can_delete_video}


PROFILE_FIELDS = ("phone", "headline", "bio", "name_en", "headline_en", "bio_en", "avatar_url", "expertise", "category_id", "max_devices",
                  "is_baytarian", "is_vet_student", "can_add_video", "can_edit_video", "can_delete_video")


def _apply_profile_fields(u, d):
    """Copy the optional profile/permission fields present in the payload onto the user."""
    for f in PROFILE_FIELDS:
        if f not in d:
            continue
        v = d[f]
        if f == "category_id":
            v = int(v) if v else None  # "" from an unselected dropdown -> unassigned
        elif f in ("name_en", "headline_en", "bio_en"):
            limit = {"name_en": 120, "headline_en": 200, "bio_en": 4000}[f]
            v = (str(v or "").strip()[:limit]) or None  # blank clears it back to Arabic
        setattr(u, f, v)


@bp.get("/users")
@require_role("admin")
def users_list():
    q = User.query
    role = request.args.get("role")
    if role:
        q = q.filter_by(role=role)
    search = request.args.get("q")
    if search:
        like = f"%{search}%"
        q = q.filter(db.or_(User.name.ilike(like), User.email.ilike(like)))
    # ?active=1 for the pickers that must only offer people who can still be assigned
    # work; ?include=<id> keeps whoever a record already points at in the list, so
    # editing a deactivated instructor's course does not show an empty select.
    if request.args.get("active", type=int):
        keep = request.args.get("include", type=int)
        q = q.filter(db.or_(User.is_active.is_(True), User.id == keep) if keep else User.is_active.is_(True))
    page = max(request.args.get("page", 1, type=int), 1)
    # per_page was pinned at 20 whatever the caller asked for, so every instructor
    # dropdown silently stopped at the twentieth name.
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    pg = db.paginate(q.order_by(User.created_at.desc()), page=page, per_page=per_page, error_out=False)
    return jsonify(users=[_user_json(u) for u in pg.items], total=pg.total, page=pg.page, pages=pg.pages)


# Public registration runs every address through marshmallow's Email field; the admin
# path only checked the box was non-empty, so "email: someone@yahoo.com" was stored
# verbatim, prefix and all. Same rule both ways now, and trimmed and lowercased so one
# person cannot arrive twice as " A@x.com " and "a@x.com".
_validate_email = validate.Email(error="invalid_email")


def _clean_email(raw):
    value = (raw or "").strip().lower()
    _validate_email(value)
    return value


@bp.post("/users")
@require_role("admin")
def users_create():
    d = request.get_json() or {}
    for f in ("name", "email", "password"):
        if not d.get(f):
            return jsonify(error=f"{f}_required"), 422
    if d.get("role", "student") not in ROLES:
        return jsonify(error="bad_role"), 422
    try:
        email = _clean_email(d["email"])
    except ValidationError:
        return jsonify(error="invalid_email"), 422
    if User.query.filter_by(email=email).first():
        return jsonify(error="email_taken"), 409
    u = User(name=d["name"], email=email, password_hash=hash_password(d["password"]),
             role=d.get("role", "student"))
    _apply_profile_fields(u, d)
    db.session.add(u)
    db.session.commit()
    return jsonify(user=_user_json(u)), 201


@bp.patch("/users/<int:uid>")
@require_role("admin")
def users_update(uid):
    u = db.session.get(User, uid)
    if not u:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    if "role" in d:
        if d["role"] not in ROLES:
            return jsonify(error="bad_role"), 422
        if u.id == _uid() and d["role"] != "admin":
            return jsonify(error="cannot_demote_self"), 409
        u.role = d["role"]
    if "name" in d:
        u.name = d["name"]
    if "email" in d:
        try:
            email = _clean_email(d["email"])
        except ValidationError:
            return jsonify(error="invalid_email"), 422
        clash = User.query.filter(User.email == email, User.id != u.id).first()
        if clash:
            return jsonify(error="email_taken"), 409
        u.email = email
    if "is_active" in d:
        if u.id == _uid() and not d["is_active"]:
            return jsonify(error="cannot_disable_self"), 409
        # A learner who closed their account was promised it is gone. Switching it back
        # on would revive an empty shell under somebody's old payments.
        if u.deleted_at and d["is_active"]:
            return jsonify(error="account_deleted"), 409
        u.is_active = bool(d["is_active"])
    if d.get("password"):
        u.password_hash = hash_password(d["password"])
    _apply_profile_fields(u, d)
    db.session.commit()
    return jsonify(user=_user_json(u))


@bp.delete("/users/<int:uid>")
@require_role("admin")
def users_delete(uid):
    u = db.session.get(User, uid)
    if not u:
        return jsonify(error="not_found"), 404
    if u.id == _uid():
        return jsonify(error="cannot_delete_self"), 409
    # Authored content is not the account's to take with it: a course cannot exist
    # without an instructor (FK is NOT NULL), and a video losing its author silently
    # is worse than a refusal. Say exactly what blocks it so the admin can reassign
    # those items, or deactivate the account instead.
    # A course cannot exist without an instructor (FK is NOT NULL), so it always blocks.
    # A paid video does too — it was sold on that person's name. A free video is open
    # content: it is released rather than defended, so it is handed to nobody instead.
    owned_courses = Course.query.filter_by(instructor_id=uid).count()
    paid_videos = (Lesson.query
                   .filter(Lesson.instructor_id == uid, Lesson.access_type.notin_(FREE_ACCESS))
                   .count())
    if owned_courses or paid_videos:
        return jsonify(error="user_has_courses", courses=owned_courses, videos=paid_videos), 409
    # Real money is not the account's to take with it either: the sale has to stay in the
    # books, and a refund asked for next month has to find it.
    if Payment.query.filter(Payment.user_id == uid, Payment.status.in_(SETTLED), ~Payment.is_test,
                            Payment.amount > 0).first():
        # So the person goes and the sale stays, exactly as when they close it themselves.
        delete_account(u)
        return jsonify(deleted=uid, anonymised=True)
    Lesson.query.filter_by(instructor_id=uid).update({"instructor_id": None})

    # Clear the rows that are the account's own footprint so the delete doesn't hit a
    # foreign key. Devices, entitlements and verification requests were missing here,
    # so deleting anyone who had ever signed in raised an IntegrityError — a 500 with
    # no message rather than the refusal above.
    for e in Enrollment.query.filter_by(user_id=uid).all():
        db.session.delete(e)  # cascades lesson_progress
    InstapayPayment.query.filter_by(user_id=uid).delete()
    InstapayPayment.query.filter_by(reviewed_by=uid).update({"reviewed_by": None})
    Payment.query.filter_by(user_id=uid).delete()
    Article.query.filter_by(author_id=uid).update({"author_id": None})
    Notification.query.filter_by(user_id=uid).delete()
    UserDevice.query.filter_by(user_id=uid).delete()
    VideoEntitlement.query.filter_by(user_id=uid).delete()
    BaytarianRequest.query.filter_by(reviewed_by=uid).update({"reviewed_by": None})
    BaytarianRequest.query.filter_by(user_id=uid).delete()
    phones = push.push_id(u)
    db.session.delete(u)
    db.session.commit()
    push.forget(phones)
    return jsonify(deleted=uid)


# ------------------------------ enrollments ------------------------------

def _enrollment_json(e, payment=None):
    learner = e.user if hasattr(e, "user") else db.session.get(User, e.user_id)
    return {
        "id": e.id,
        "status": e.status,
        "source": e.source,
        "enrolled_at": e.enrolled_at.isoformat() if e.enrolled_at else None,
        "expires_at": e.expires_at.isoformat() if e.expires_at else None,
        "is_expired": e.is_expired(),
        "cancelled_at": e.cancelled_at.isoformat() if e.cancelled_at else None,
        "cancel_reason": e.cancel_reason,
        "learner": {"id": learner.id, "name": learner.name, "email": learner.email} if learner else None,
        "course": {"id": e.course.id, "title": e.course.title, "slug": e.course.slug,
                   "price": float(e.course.price), "currency": e.course.currency} if e.course else None,
        "payment": payment.to_dict(admin=True) if payment else None,
    }


def _enrollment_payment(e):
    """The paid seat behind an enrollment, if there is one. Renewals are later rows for
    the same course, so the first paid enrol is what a refund is measured against."""
    return (Payment.query
            .filter(Payment.user_id == e.user_id, Payment.course_id == e.course_id,
                    Payment.kind.in_(("enroll", "renewal")),
                    Payment.status.in_(("paid", "partially_refunded")))
            .order_by(Payment.paid_at.asc().nullslast(), Payment.id.asc())
            .first())


@bp.get("/enrollments")
@require_role("admin")
def enrollments_list():
    q = Enrollment.query.join(User, Enrollment.user_id == User.id).join(Course, Enrollment.course_id == Course.id)
    course_id = request.args.get("course_id", type=int)
    if course_id:
        q = q.filter(Enrollment.course_id == course_id)
    user_id = request.args.get("user_id", type=int)
    if user_id:
        q = q.filter(Enrollment.user_id == user_id)
    status = request.args.get("status")
    if status:
        q = q.filter(Enrollment.status == status)
    search = request.args.get("q")
    if search:
        like = f"%{search}%"
        q = q.filter(db.or_(User.name.ilike(like), User.email.ilike(like), Course.title.ilike(like)))

    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    pg = db.paginate(q.order_by(Enrollment.enrolled_at.desc(), Enrollment.id.desc()),
                     page=page, per_page=per_page, error_out=False)
    rows = [_enrollment_json(e, _enrollment_payment(e)) for e in pg.items]
    return jsonify(enrollments=rows, total=pg.total, page=pg.page, pages=pg.pages, per_page=pg.per_page)


@bp.post("/enrollments/<int:eid>/cancel")
@require_role("admin")
def enrollment_cancel(eid):
    """Un-enroll a learner, with a reason they are told and an optional recorded refund.

    No money moves here: there is no gateway refund call in this codebase, so the
    refund fields are the book that says what was agreed and someone returns it by
    hand. Saying so is the point — a silent 'refunded' flag would be a lie.
    """
    e = db.session.get(Enrollment, eid)
    if not e:
        return jsonify(error="not_found"), 404
    if e.status == "cancelled":
        return jsonify(error="already_cancelled"), 409

    d = request.get_json(silent=True) or {}
    reason = (d.get("reason") or "").strip()
    if not reason:
        return jsonify(error="reason_required"), 422
    if len(reason) > 2000:
        return jsonify(error="reason_too_long"), 422

    payment = _enrollment_payment(e)
    refund = d.get("refund")
    refund_amount = None
    if refund:
        if not payment:
            return jsonify(error="no_payment_to_refund"), 409
        charged = float(payment.amount or 0)
        already = float(payment.refunded_amount or 0)
        remaining = round(charged - already, 2)
        if "amount" in refund and refund.get("amount") is not None:
            try:
                refund_amount = round(float(refund["amount"]), 2)
            except (TypeError, ValueError):
                return jsonify(error="invalid_refund_amount"), 422
        elif refund.get("percent") is not None:
            try:
                percent = float(refund["percent"])
            except (TypeError, ValueError):
                return jsonify(error="invalid_refund_percent"), 422
            if percent <= 0 or percent > 100:
                return jsonify(error="invalid_refund_percent"), 422
            refund_amount = round(charged * percent / 100.0, 2)
        else:
            return jsonify(error="invalid_refund_amount"), 422
        if refund_amount <= 0 or refund_amount > remaining:
            return jsonify(error="refund_exceeds_payment", remaining=remaining), 422

    course = e.course
    cancel_enrollment(e, reason, by=_uid())

    if refund_amount:
        payment.refunded_amount = round(float(payment.refunded_amount or 0) + refund_amount, 2)
        payment.refunded_at = datetime.now(timezone.utc)
        payment.refunded_by = _uid()
        payment.refund_reason = reason
        payment.status = ("refunded" if float(payment.refunded_amount) >= float(payment.amount or 0)
                          else "partially_refunded")

    push_notification(
        e.user_id, "enrollment_cancelled",
        f"تم إلغاء تسجيلك في «{course.title}»" if course else "تم إلغاء تسجيلك",
        reason,
    )
    db.session.commit()
    return jsonify(enrollment=_enrollment_json(e, payment))


@bp.post("/courses/<int:cid>/grants")
@require_role("admin")
def course_grants(cid):
    """Open a paid course to chosen people without payment. services/course_grants.py."""
    from ...services.course_grants import ACCESS_CHOICES, MAX_PER_CALL, grant_course

    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="not_found"), 404
    # A free course is watched without an enrolment at all; there is nothing to grant.
    if course.access_type in FREE_ACCESS:
        return jsonify(error="course_is_free"), 409
    d = request.get_json(silent=True) or {}
    ids = d.get("user_ids")
    if (not isinstance(ids, list) or not ids
            or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
        return jsonify(error="user_ids_required"), 422
    if len(ids) > MAX_PER_CALL:
        return jsonify(error="too_many_users", max=MAX_PER_CALL), 422
    access = d.get("access", "course")
    if access not in ACCESS_CHOICES:
        return jsonify(error="bad_access"), 422
    granted, skipped = grant_course(course, ids, access)
    db.session.commit()
    return jsonify(granted=granted, skipped=skipped, enrolled_count=course.enrolled_count)


# ------------------------------ categories ------------------------------

@bp.post("/categories")
@require_role("admin")
def category_create():
    d = request.get_json() or {}
    if not d.get("name"):
        return jsonify(error="name_required"), 422
    c = Category(name=d["name"], name_en=d.get("name_en"),
                 slug=slugify(d.get("slug") or d["name"],
                              lambda s: Category.query.filter_by(slug=s).first() is not None))
    db.session.add(c)
    db.session.commit()
    return jsonify(category=c.to_dict()), 201


@bp.patch("/categories/<int:cid>")
@require_role("admin")
def category_update(cid):
    c = db.session.get(Category, cid)
    if not c:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    for f in ("name", "name_en"):
        if f in d:
            setattr(c, f, d[f])
    db.session.commit()
    return jsonify(category=c.to_dict())


@bp.delete("/categories/<int:cid>")
@require_role("admin")
def category_delete(cid):
    c = db.session.get(Category, cid)
    if not c:
        return jsonify(error="not_found"), 404
    if c.is_fixed:
        return jsonify(error="fixed_category"), 409
    if Course.query.filter_by(category_id=cid).count() or Lesson.query.filter_by(category_id=cid).count():
        return jsonify(error="category_in_use"), 409
    db.session.delete(c)
    db.session.commit()
    return jsonify(deleted=cid)


# ------------------------------ courses ------------------------------

@bp.get("/courses")
@require_role("admin")
def courses_list():
    q = Course.query
    status = request.args.get("status")
    if status:
        q = q.filter_by(status=status)
    iid = request.args.get("instructor_id", type=int)
    if iid:
        q = q.filter_by(instructor_id=iid)
    search = request.args.get("q")
    if search:
        like = f"%{search}%"
        q = q.filter(db.or_(Course.title.ilike(like), Course.title_en.ilike(like)))
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    pg = db.paginate(q.order_by(Course.created_at.desc()), page=page, per_page=per_page, error_out=False)
    return jsonify(courses=[c.to_dict() for c in pg.items], total=pg.total, page=pg.page, pages=pg.pages)


@bp.get("/courses/<int:cid>")
@require_role("admin")
def course_get(cid):
    c = db.session.get(Course, cid)
    if not c:
        return jsonify(error="not_found"), 404
    payload = c.to_dict(with_content=True)
    # The content screen lists this course's videos from here, not from /videos, so the
    # play counts ride along on both the flat list and the per-unit groups.
    ids = [video["id"] for video in payload.get("videos", [])]
    counts = _play_counts(ids)
    for video in payload.get("videos", []):
        stats = counts.get(video["id"]) or {"plays": 0, "viewers": 0}
        video.update(stats)
    for unit in payload.get("modules", []):
        for video in unit.get("videos", []):
            stats = counts.get(video["id"]) or {"plays": 0, "viewers": 0}
            video.update(stats)
    return jsonify(course=payload)


def _objectives(data, key):
    """The «ماذا ستتعلّم» bullets: a list of non-empty strings, blanks dropped so an
    editor's trailing empty row does not become an empty bullet on the page."""
    value = data.get(key) or []
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _certificate_title(data):
    return str(data.get("certificate_title_ar") or "").strip()[:200] or None


@bp.post("/courses")
@require_role("admin")
def course_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    if d.get("level", "beginner") not in LEVELS:
        return jsonify(error="bad_level"), 422
    instr_id = d.get("instructor_id")
    if not instr_id or not User.query.filter_by(id=instr_id, role="instructor").first():
        return jsonify(error="valid_instructor_required"), 422
    status = d.get("status", "draft")
    if status not in ("draft", "published", "unpublished"):
        return jsonify(error="bad_status"), 422
    try:
        catalog = validate_catalog_item({
            "status": status,
            "access_type": d.get("access_type", "general"),
            "price": d.get("price", 0),
            "price_usd": d.get("price_usd"),
            "currency": d.get("currency", "EGP"),
            "category_id": d.get("category_id"),
            "access_days": d.get("access_days"),
        })
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    c = Course(
        title=d["title"],
        title_en=d.get("title_en"),
        slug=slugify(d.get("slug") or d["title"], lambda s: Course.query.filter_by(slug=s).first() is not None),
        description=d.get("description", ""),
        description_en=d.get("description_en"),
        image=d.get("image"),
        price=catalog["price"], price_usd=catalog["price_usd"],
        currency=catalog["currency"],
        instructor_id=instr_id,
        category_id=catalog["category_id"],
        duration_minutes=d.get("duration_minutes"),
        access_days=catalog["access_days"],
        access_type=catalog["access_type"],
        status=catalog["status"],
        objectives=_objectives(d, "objectives"),
        objectives_en=_objectives(d, "objectives_en"),
        acquired_competencies_en=_objectives(d, "acquired_competencies_en"),
        acquired_competencies_ar=_objectives(d, "acquired_competencies_ar"),
        certificate_title_ar=_certificate_title(d),
        level=d.get("level", "beginner"),
        has_certificate=bool(d.get("has_certificate", False)),
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(course=c.to_dict()), 201


@bp.patch("/courses/<int:cid>")
@require_role("admin")
def course_update(cid):
    c = db.session.get(Course, cid)
    if not c:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    if "status" in d and d["status"] not in ("draft", "published", "unpublished"):
        return jsonify(error="bad_status"), 422
    if "level" in d and d["level"] not in LEVELS:
        return jsonify(error="bad_level"), 422
    if "instructor_id" in d and not User.query.filter_by(id=d["instructor_id"], role="instructor").first():
        return jsonify(error="valid_instructor_required"), 422
    try:
        catalog = validate_catalog_item({
            key: d[key] for key in ("status", "access_type", "price", "price_usd", "currency", "category_id", "access_days") if key in d
        }, current=c)
        validate_course_bundle_compatibility(c, catalog["access_type"])
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    for f in ("title", "title_en", "description", "description_en", "image", "price", "price_usd", "currency",
              "instructor_id", "category_id", "duration_minutes", "access_days", "access_type", "status",
              "level"):
        if f in d or f in ("price", "price_usd", "currency", "category_id", "access_days", "access_type", "status"):
            setattr(c, f, catalog[f] if f in catalog else d[f])
    for f in ("objectives", "objectives_en", "acquired_competencies_en", "acquired_competencies_ar"):
        if f in d:
            setattr(c, f, _objectives(d, f))
    if "certificate_title_ar" in d:
        c.certificate_title_ar = _certificate_title(d)
    if "has_certificate" in d:
        c.has_certificate = bool(d["has_certificate"])
    db.session.commit()
    return jsonify(course=c.to_dict())


@bp.delete("/courses/<int:cid>")
@require_role("admin")
def course_delete(cid):
    c = db.session.get(Course, cid)
    if not c:
        return jsonify(error="not_found"), 404

    # Enrollments and payments point at courses without ON DELETE, so deleting a sold
    # course used to fail with a raw integrity error. Refusing is also the right answer:
    # a payment row has to keep naming what was bought, and a learner keeps their access.
    # Unpublishing hides a course without destroying either.
    # Only seats someone actually holds count: a cancelled one is already revoked, and
    # a free course records none at all, so neither is a reason to keep a course alive.
    enrollments = (Enrollment.query
                   .filter(Enrollment.course_id == cid, Enrollment.status != "cancelled")
                   .count())
    payments = (Payment.query.filter_by(course_id=cid).count()
                + InstapayPayment.query.filter_by(course_id=cid).count())
    if enrollments or payments:
        return jsonify(error="course_in_use", enrollments=enrollments, payments=payments), 409

    # Cancelled seats no longer block the delete, but they still point at the course
    # and enrollments.course_id is NO ACTION, so leaving them turns an allowed delete
    # into a foreign-key error. They are revoked already; they go with it. Deleting
    # through the ORM takes their lesson_progress rows with them.
    for revoked in Enrollment.query.filter_by(course_id=cid, status="cancelled").all():
        db.session.delete(revoked)

    # Standalone videos outlive the course; only the legacy direct link goes.
    Lesson.query.filter_by(course_id=cid).update({"course_id": None})
    db.session.delete(c)  # modules and course_videos cascade
    db.session.commit()
    return jsonify(deleted=cid)


# ------------------------------ modules ------------------------------

# ------------------------------ course exam (authoring) ------------------------------
# The same rules serve the instructor portal; both call services/exam_authoring.py so a
# question written in one place cannot be validated differently in the other.

def _exam_error(exc):
    return jsonify(error=exc.code), 422


@bp.get("/courses/<int:cid>/exam")
@require_role("admin")
def admin_exam_get(cid):
    if not db.session.get(Course, cid):
        return jsonify(error="course_not_found"), 404
    exam = CourseExam.query.filter_by(course_id=cid).first()
    return jsonify(exam=exam.to_dict(with_answers=True) if exam else None)


@bp.put("/courses/<int:cid>/exam")
@require_role("admin")
def admin_exam_upsert(cid):
    if not db.session.get(Course, cid):
        return jsonify(error="course_not_found"), 404
    exam = exam_authoring.get_or_create(cid)
    try:
        exam_authoring.update_exam(exam, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return _exam_error(exc)
    db.session.commit()
    return jsonify(exam=exam.to_dict(with_answers=True))


@bp.post("/courses/<int:cid>/exam/questions")
@require_role("admin")
def admin_exam_question_create(cid):
    if not db.session.get(Course, cid):
        return jsonify(error="course_not_found"), 404
    exam = exam_authoring.get_or_create(cid)
    try:
        question = exam_authoring.create_question(exam, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return _exam_error(exc)
    db.session.commit()
    return jsonify(question=question.to_dict(with_answers=True)), 201


@bp.post("/courses/<int:cid>/exam/import")
@require_role("admin")
def admin_exam_import(cid):
    """Questions from a CSV or Excel sheet, all at once (services/exam_import.py).

    multipart: file, mode=append|replace, dry_run=1 to preview without saving. Nothing is
    saved unless every row is valid; the response lists each bad row by its sheet row number.
    """
    if not db.session.get(Course, cid):
        return jsonify(error="course_not_found"), 404
    upload = request.files.get("file")
    if not upload:
        return jsonify(error="file_required"), 422
    try:
        questions, errors = exam_import.parse(upload.read(), upload.filename or "")
    except exam_import.ImportError_ as exc:
        return jsonify(error=exc.code), 422
    preview = [{"text": q["text"], "options": [o["text"] for o in q["options"]],
                "correct": next(i for i, o in enumerate(q["options"]) if o["is_correct"]) + 1,
                "explanation": q["explanation"]} for q in questions[:3]]
    if errors:
        return jsonify(error="invalid_rows", errors=errors, valid=len(questions), preview=preview), 422
    if request.form.get("dry_run") in ("1", "true"):
        return jsonify(valid=len(questions), preview=preview, dry_run=True)
    exam = exam_authoring.get_or_create(cid)
    try:
        exam_import.import_into(exam, questions, replace=request.form.get("mode") == "replace")
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return _exam_error(exc)
    db.session.commit()
    return jsonify(imported=len(questions), exam=exam.to_dict(with_answers=True))


@bp.patch("/exam-questions/<int:qid>")
@require_role("admin")
def admin_exam_question_update(qid):
    question = db.session.get(ExamQuestion, qid)
    if not question:
        return jsonify(error="not_found"), 404
    try:
        exam_authoring.update_question(question, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return _exam_error(exc)
    db.session.commit()
    return jsonify(question=question.to_dict(with_answers=True))


@bp.delete("/exam-questions/<int:qid>")
@require_role("admin")
def admin_exam_question_delete(qid):
    question = db.session.get(ExamQuestion, qid)
    if not question:
        return jsonify(error="not_found"), 404
    exam = exam_authoring.delete_question(question)
    db.session.commit()
    return jsonify(deleted=qid, exam=exam.to_dict(with_answers=True) if exam else None)


# ------------------------------ the library: book summaries ------------------------------

BOOK_PDF_TYPES = {"application/pdf"}


def _book_dict(b):
    d = b.to_dict()
    d["excerpt_en"] = b.excerpt_en
    d["pdf_path"] = b.pdf_path
    return d


@bp.get("/books")
@require_role("admin")
def admin_books():
    rows = Book.query.order_by(Book.position, Book.id.desc()).all()
    return jsonify(books=[_book_dict(b) for b in rows])


@bp.post("/books")
@require_role("admin")
def book_create():
    d = request.get_json() or {}
    title = (d.get("title") or "").strip()
    if not title:
        return jsonify(error="title_required"), 422
    book = Book(
        title=title, title_en=(d.get("title_en") or None),
        slug=slugify(d.get("slug") or d.get("title_en") or title,
                     lambda value: Book.query.filter_by(slug=value).first()),
        book_author=(d.get("book_author") or None),
        excerpt=(d.get("excerpt") or None), excerpt_en=(d.get("excerpt_en") or None),
        cover=(d.get("cover") or None), status=d.get("status", "draft"),
        position=int(d.get("position") or 0),
    )
    db.session.add(book)
    db.session.commit()
    return jsonify(book=_book_dict(book)), 201


@bp.patch("/books/<int:bid>")
@require_role("admin")
def book_update(bid):
    book = db.session.get(Book, bid)
    if not book:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    # Publishing without the PDF would give a reader a page with nothing to read.
    if d.get("status") == "published" and not (book.pdf_path or d.get("pdf_path")):
        return jsonify(error="pdf_required"), 422
    for field in ("title", "title_en", "book_author", "excerpt", "excerpt_en", "cover", "status"):
        if field in d:
            setattr(book, field, (d[field] or None) if field != "status" else d[field])
    if "position" in d:
        book.position = int(d["position"] or 0)
    db.session.commit()
    return jsonify(book=_book_dict(book))


@bp.post("/books/<int:bid>/pdf")
@require_role("admin")
def book_pdf_upload(bid):
    book = db.session.get(Book, bid)
    if not book:
        return jsonify(error="not_found"), 404
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    if f.mimetype not in BOOK_PDF_TYPES:
        return jsonify(error="unsupported_media_type", allowed=["application/pdf"]), 415

    folder = current_app.config["BOOK_DIR"]
    os.makedirs(folder, exist_ok=True)
    # Stored under a name we choose, so the original filename can never become a URL.
    name = f"{book.id}-{uuid.uuid4().hex[:8]}.pdf"
    previous = book.pdf_path
    f.save(os.path.join(folder, name))
    book.pdf_path = name
    try:
        from pypdf import PdfReader

        book.pdf_pages = len(PdfReader(os.path.join(folder, name)).pages)
    except Exception:  # noqa: BLE001 — a page count is a nicety, not a reason to fail
        book.pdf_pages = None
    db.session.commit()
    if previous and previous != name:
        try:
            os.unlink(os.path.join(folder, previous))
        except OSError:
            pass
    return jsonify(book=_book_dict(book))


@bp.delete("/books/<int:bid>")
@require_role("admin")
def book_delete(bid):
    book = db.session.get(Book, bid)
    if not book:
        return jsonify(error="not_found"), 404
    if book.pdf_path:
        try:
            os.unlink(os.path.join(current_app.config["BOOK_DIR"], book.pdf_path))
        except OSError:
            pass
    db.session.delete(book)
    db.session.commit()
    return jsonify(deleted=bid)


# ------------------------------ device swap requests ------------------------------

@bp.get("/device-swap-requests")
@require_role("admin")
def device_swap_requests():
    status = request.args.get("status", "pending")
    q = DeviceSwapRequest.query
    if status in DeviceSwapRequest.STATUSES:
        q = q.filter_by(status=status)
    rows = q.order_by(DeviceSwapRequest.created_at.desc(), DeviceSwapRequest.id.desc()).limit(100).all()
    return jsonify(requests=[r.to_dict() for r in rows])


@bp.post("/device-swap-requests/<int:rid>/<decision>")
@require_role("admin")
def decide_device_swap(rid, decision):
    if decision not in ("approve", "reject"):
        return jsonify(error="invalid_decision"), 422
    row = db.session.get(DeviceSwapRequest, rid)
    if not row:
        return jsonify(error="not_found"), 404
    if row.status != "pending":
        return jsonify(error="already_decided", request=row.to_dict()), 409

    row.status = "approved" if decision == "approve" else "rejected"
    row.decided_at = datetime.now(timezone.utc)
    row.decided_by_id = int(get_jwt_identity())
    if decision == "approve" and row.kind == "reset":
        # Asked from the sign-in refusal by someone with no device left to sign in on.
        # Clearing every slot is the only answer that lets them in; any session still
        # open elsewhere ends at its next token refresh, which is the point of a reset.
        UserDevice.query.filter_by(user_id=row.user_id).delete()
        push_notification(row.user_id, "devices", "تمت إعادة تعيين أجهزتك",
                          "تقدر دلوقتي تسجّل الدخول من جهازك.")
    elif decision == "approve":
        # One more swap inside the learner's current window -- not a reset of their
        # devices, so an approval cannot quietly sign anyone out.
        device_swaps.grant_extra(row.user)
        push_notification(row.user_id, "devices", "تمت الموافقة على تغيير الجهاز",
                          "تقدر دلوقتي تشيل جهاز من حسابك وتضيف جهاز جديد.")
    else:
        push_notification(row.user_id, "devices", "طلب تغيير الجهاز",
                          "للأسف الطلب اترفض. تواصل معانا لو محتاج مساعدة.")
    db.session.commit()
    return jsonify(request=row.to_dict())


@bp.post("/courses/<int:cid>/modules")
@require_role("admin")
def module_create(cid):
    if not db.session.get(Course, cid):
        return jsonify(error="course_not_found"), 404
    d = request.get_json() or {}
    m = CourseModule(course_id=cid, title=d.get("title", "وحدة"), title_en=d.get("title_en"),
                     position=d.get("position", 0))
    db.session.add(m)
    db.session.commit()
    return jsonify(module=m.to_dict()), 201


@bp.patch("/modules/<int:mid>")
@require_role("admin")
def module_update(mid):
    m = db.session.get(CourseModule, mid)
    if not m:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    for f in ("title", "title_en", "position"):
        if f in d:
            setattr(m, f, d[f])
    db.session.commit()
    return jsonify(module=m.to_dict())


@bp.delete("/modules/<int:mid>")
@require_role("admin")
def module_delete(mid):
    m = db.session.get(CourseModule, mid)
    if not m:
        return jsonify(error="not_found"), 404
    db.session.delete(m)
    db.session.commit()
    return jsonify(deleted=mid)


# ------------------------------ lessons ------------------------------

@bp.post("/modules/<int:mid>/lessons")
@require_role("admin")
def lesson_create(mid):
    if not db.session.get(CourseModule, mid):
        return jsonify(error="module_not_found"), 404
    d = request.get_json() or {}
    _m = db.session.get(CourseModule, mid)
    l = Lesson(
        module_id=mid,
        course_id=_m.course_id if _m else None,  # keep the direct-course link consistent
        title=d.get("title", "درس"),
        title_en=d.get("title_en"),
        position=d.get("position", 0),
        duration_minutes=d.get("duration_minutes"),
        poster=d.get("poster") or None,
        vdocipher_video_id=d.get("vdocipher_video_id"),
        # screen-capture protection defaults on for paid content, off for free
        is_protected=d.get("is_protected", access_is_paid(d.get("access_type"))),
    )
    db.session.add(l)
    db.session.commit()
    return jsonify(lesson=l.to_dict()), 201


@bp.patch("/lessons/<int:lid>")
@require_role("admin")
def lesson_update(lid):
    l = db.session.get(Lesson, lid)
    if not l:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    for f in ("title", "title_en", "position", "duration_minutes", "poster", "vdocipher_video_id", "is_protected"):
        if f in d:
            setattr(l, f, d[f])
    db.session.commit()
    return jsonify(lesson=l.to_dict())


@bp.delete("/lessons/<int:lid>")
@require_role("admin")
def lesson_delete(lid):
    return _delete_catalog_video(lid)


# ------------------------------ image uploads ------------------------------

IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@bp.post("/uploads/image")
@require_role("admin")
def upload_image():
    """Store a public image (instructor photo, course cover) and return its URL."""
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    ext = IMAGE_TYPES.get(f.mimetype)
    if not ext:
        return jsonify(error="unsupported_media_type", allowed=sorted(IMAGE_TYPES)), 415
    folder = current_app.config["UPLOAD_IMAGE_DIR"]
    os.makedirs(folder, exist_ok=True)
    stem = os.path.splitext(secure_filename(f.filename))[0][:40] or "image"
    name = f"{stem}_{uuid.uuid4().hex[:8]}{ext}"
    f.save(os.path.join(folder, name))
    return jsonify(url=f"/api/v1/uploads/{name}"), 201


@bp.post("/uploads/poster")
@require_role("admin")
def upload_poster():
    """A video's thumbnail, chosen by hand. Returns both shapes for the caller to save on the
    video: `poster`, and `poster_tall` when the picture is upright."""
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    try:
        return jsonify(**video_poster.store(f.stream, current_app.config["UPLOAD_IMAGE_DIR"])), 201
    except video_poster.PosterError as exc:
        return jsonify(error=str(exc)), 413 if str(exc) == "file_too_large" else 415


# ------------------------------ self-hosted video upload ------------------------------

VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/x-matroska", "video/webm", "video/x-msvideo"}


def _package_local_video(app, lesson_id, source_path):
    """Transcode + encrypt in a worker thread; the request must not wait an hour."""
    from ...services import local_video

    with app.app_context():
        lesson = db.session.get(Lesson, lesson_id)
        if not lesson:
            return
        try:
            local_video.package(source_path, local_video.lesson_dir(app, lesson_id))
            minutes = local_video.probe_duration_minutes(source_path)
            lesson = db.session.get(Lesson, lesson_id)
            if minutes and not lesson.duration_minutes:
                lesson.duration_minutes = minutes
            # A thumbnail from the video itself, so a self-hosted upload does not sit in
            # the library behind the branded placeholder. It goes to the public image
            # folder: the poster is not secret, unlike the segments beside it.
            #
            # Read again on both sides of the cutting: packaging takes minutes, and somebody may
            # have chosen a picture meanwhile. Theirs stays.
            db.session.refresh(lesson, ["poster"])
            if not lesson.poster:
                name = f"video_{lesson_id}_{uuid.uuid4().hex[:8]}.jpg"
                folder = app.config["UPLOAD_IMAGE_DIR"]
                cut = local_video.grab_poster(source_path, folder, name)
                tall = local_video.grab_tall_poster(source_path, folder, f"tall_{name}") if cut else None
                db.session.refresh(lesson, ["poster"])
                if cut and not lesson.poster:
                    lesson.poster = f"/api/v1/uploads/{name}"
                    lesson.poster_tall = f"/api/v1/uploads/{tall}" if tall else None
            lesson.local_status = "ready"
            lesson.local_error = None
        except Exception as exc:  # noqa: BLE001 - the reason belongs in the admin UI
            lesson = db.session.get(Lesson, lesson_id)
            if lesson:
                lesson.local_status = "failed"
                lesson.local_error = str(exc)[:200]
        finally:
            os.path.exists(source_path) and os.unlink(source_path)
            db.session.commit()


def resume_interrupted_packaging(app):
    """Pick up transcodes that a restart killed.

    The packaging thread is a daemon inside the web process, so a deploy or a crash
    takes it with it and leaves the row saying `packaging` for ever. The uploaded source
    is still in `_incoming`, so the work can simply start again; a row whose source has
    gone is marked failed, because nothing will ever finish it.
    """
    import threading

    from ...services import local_video

    with app.app_context():
        stuck = Lesson.query.filter_by(local_status="packaging").all()
        if not stuck:
            return
        incoming = os.path.join(app.config["LOCAL_VIDEO_DIR"], "_incoming")
        sources = {}
        if os.path.isdir(incoming):
            for name in os.listdir(incoming):
                lesson_id = name.split("_", 1)[0]
                if lesson_id.isdigit():
                    sources.setdefault(int(lesson_id), os.path.join(incoming, name))

        for lesson in stuck:
            source = sources.get(lesson.id)
            if source and os.path.exists(source):
                app.logger.warning("resuming interrupted packaging for video %s", lesson.id)
                # Half-written renditions are worthless; package() clears the directory.
                threading.Thread(target=_package_local_video, args=(app, lesson.id, source),
                                 daemon=True).start()
            else:
                app.logger.warning("packaging for video %s cannot resume: source is gone", lesson.id)
                lesson.local_status = "failed"
                lesson.local_error = "packaging_interrupted_source_missing"
                local_video.delete(app, lesson.id)
        db.session.commit()


@bp.post("/videos/<int:lid>/upload")
@require_role("admin")
def video_upload(lid):
    """Upload a video file to this server; it is packaged as encrypted HLS in the background."""
    import threading

    lesson = db.session.get(Lesson, lid)
    if not lesson:
        return jsonify(error="not_found"), 404
    # Our own server has no DRM: the picture is recordable on every device and only the
    # watermark names the account. That is the agreed trade for free content and nothing
    # else, so a paid video goes to VdoCipher or it does not go up at all.
    if access_is_paid(lesson.access_type):
        return jsonify(error="paid_requires_vdocipher"), 422
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    if f.mimetype not in VIDEO_TYPES:
        return jsonify(error="unsupported_media_type", allowed=sorted(VIDEO_TYPES)), 415

    incoming = os.path.join(current_app.config["LOCAL_VIDEO_DIR"], "_incoming")
    os.makedirs(incoming, exist_ok=True)
    source_path = os.path.join(incoming, f"{lid}_{uuid.uuid4().hex[:8]}_{secure_filename(f.filename)}")
    f.save(source_path)

    lesson.source = "local"
    lesson.local_status = "packaging"
    lesson.local_error = None
    db.session.commit()

    threading.Thread(target=_package_local_video,
                     args=(current_app._get_current_object(), lid, source_path),
                     daemon=True).start()
    return jsonify(video=_video_dict(lesson)), 202


@bp.delete("/videos/<int:lid>/upload")
@require_role("admin")
def video_upload_delete(lid):
    """Remove the packaged files and hand the video back to VdoCipher delivery."""
    from ...services import local_video

    lesson = db.session.get(Lesson, lid)
    if not lesson:
        return jsonify(error="not_found"), 404
    local_video.delete(current_app, lid)
    lesson.source = "vdocipher"
    lesson.local_status = None
    lesson.local_error = None
    db.session.commit()
    return jsonify(video=_video_dict(lesson))


# ------------------------------ baytarian verification ------------------------------

@bp.get("/baytarian-requests")
@require_role("admin")
def baytarian_list():
    q = BaytarianRequest.query
    status = request.args.get("status")
    if status:
        q = q.filter_by(status=status)
    rows = q.order_by(BaytarianRequest.created_at.desc()).all()
    return jsonify(requests=[r.to_dict(admin=True) for r in rows],
                   pending=BaytarianRequest.query.filter_by(status="pending").count())


@bp.get("/baytarian-requests/<int:rid>/doc/<int:idx>")
@require_role("admin")
def baytarian_doc(rid, idx):
    r = db.session.get(BaytarianRequest, rid)
    docs = (r.documents or []) if r else []
    if not r or idx < 0 or idx >= len(docs) or not os.path.exists(docs[idx]):
        return jsonify(error="not_found"), 404
    return send_file(os.path.abspath(docs[idx]))


@bp.post("/baytarian-requests/<int:rid>/approve")
@require_role("admin")
def baytarian_approve(rid):
    r = db.session.get(BaytarianRequest, rid)
    if not r:
        return jsonify(error="not_found"), 404
    if r.status != "pending":
        return jsonify(error="not_pending", status=r.status), 409
    # Both kinds verify the account; the admin only says whether this is a student or a
    # licensed doctor, defaulting to whatever the request already read.
    grant = (request.get_json(silent=True) or {}).get("grant") or r.grant or "baytarian"
    if grant not in ("baytarian", "vet_student"):
        return jsonify(error="invalid_grant"), 400
    try:
        r.status = "approved"
        r.grant = grant
        r.reviewed_by = _uid()
        r.reviewed_at = datetime.now(timezone.utc)
        user = db.session.get(User, r.user_id)
        user.is_baytarian = True
        user.is_vet_student = grant == "vet_student"
        push_notification(
            r.user_id, "baytarian_approved",
            "تم توثيقك كطالب طب بيطري ✅" if grant == "vet_student"
            else "تم توثيق حسابك كطبيب بيطري ✅",
            "أصبح بإمكانك الآن الوصول إلى محتوى «بيطريّ» المخصّص للأطباء.")
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        raise
    return jsonify(request=r.to_dict(admin=True))


@bp.post("/users/<int:uid>/verify")
@require_role("admin")
def verify_user_directly(uid):
    """Verify an account with no document at all — the admin vouches for it.

    The recording lives in services/vet_verification.py, shared with the review-account
    command.
    """
    user = db.session.get(User, uid)
    if not user:
        return jsonify(error="not_found"), 404
    if user.is_baytarian:
        return jsonify(error="already_verified"), 409
    grant = (request.get_json(silent=True) or {}).get("grant") or "baytarian"
    if grant not in vet_verification.GRANTS:
        return jsonify(error="invalid_grant"), 400
    note = ((request.get_json(silent=True) or {}).get("note") or "")[:500]
    try:
        r = vet_verification.verify_directly(user, grant, reviewer_id=_uid(), note=note)
        db.session.commit()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        raise
    return jsonify(request=r.to_dict(admin=True)), 201


@bp.post("/baytarian-requests/<int:rid>/revoke")
@require_role("admin")
def baytarian_revoke(rid):
    """Undo an approval — the answer to a machine having made the decision.

    Auto-approval is only defensible while a person can take it back, so this works on
    any approved request, whoever approved it.
    """
    r = db.session.get(BaytarianRequest, rid)
    if not r:
        return jsonify(error="not_found"), 404
    if r.status != "approved":
        return jsonify(error="not_approved", status=r.status), 409
    reason = (request.get_json(silent=True) or {}).get("reason")
    r.status = "rejected"
    r.reject_reason = (reason or "تم سحب التوثيق بعد المراجعة")[:300]
    r.reviewed_by = _uid()
    r.reviewed_at = datetime.now(timezone.utc)
    user = db.session.get(User, r.user_id)
    user.is_baytarian = False
    user.is_vet_student = False
    user.vet_registration_no = user.vet_license_no = None
    user.vet_governorate = None
    user.vet_card_expires_at = None
    push_notification(r.user_id, "baytarian_revoked", "تم سحب التوثيق",
                      r.reject_reason)
    db.session.commit()
    return jsonify(request=r.to_dict(admin=True))


@bp.post("/baytarian-requests/<int:rid>/reject")
@require_role("admin")
def baytarian_reject(rid):
    r = db.session.get(BaytarianRequest, rid)
    if not r:
        return jsonify(error="not_found"), 404
    if r.status != "pending":
        return jsonify(error="not_pending", status=r.status), 409
    r.status = "rejected"
    r.reject_reason = (request.get_json() or {}).get("reason")
    r.reviewed_by = _uid()
    r.reviewed_at = datetime.now(timezone.utc)
    push_notification(r.user_id, "baytarian_rejected", "لم يُقبل طلب التوثيق",
                      r.reject_reason or "يرجى مراجعة المستندات وإعادة الإرسال.")
    db.session.commit()
    return jsonify(request=r.to_dict(admin=True))


# ------------------------------ bundles ------------------------------

def _bundle_catalog_fields(data, current=None):
    if "criteria" in data:
        raise CatalogValidationError(["unsupported_criteria"])
    base = {
        "status": current.status if current else "draft",
        "access_type": current.access_type if current else "general",
        "price": current.price if current else 0,
        "price_usd": current.price_usd if current else None,
        "currency": current.currency if current else "EGP",
        "access_days": current.access_days if current else None,
        # Packages have no category of their own. This sentinel lets them share
        # the rest of the catalog validator without weakening publication rules.
        "category_id": True,
    }
    base.update({
        key: data[key]
        for key in ("status", "access_type", "price", "price_usd", "currency", "access_days")
        if key in data
    })
    return validate_catalog_item(base)


def _bundle_ids(data, key, model, missing_error):
    values = data.get(key)
    if not isinstance(values, list) or any(
        not isinstance(value, int) or isinstance(value, bool) for value in values
    ):
        raise CatalogValidationError([f"invalid_{key}"])
    wanted = list(dict.fromkeys(values))
    rows = model.query.filter(model.id.in_(wanted)).all() if wanted else []
    by_id = {row.id: row for row in rows}
    if len(by_id) != len(wanted):
        raise CatalogValidationError([missing_error])
    return [by_id[value] for value in wanted]


def _bundle_contents(data, current=None):
    courses = list(current.courses) if current else []
    videos = list(current.videos) if current else []
    if "course_ids" in data:
        courses = _bundle_ids(data, "course_ids", Course, "course_not_found")
    if "video_ids" in data:
        videos = _bundle_ids(data, "video_ids", Lesson, "video_not_found")
    return courses, videos


def _bundle_input(data, current=None):
    catalog = _bundle_catalog_fields(data, current=current)
    courses, videos = _bundle_contents(data, current=current)
    validate_bundle_compatibility(catalog["access_type"], courses, videos)
    return catalog, courses, videos


@bp.get("/bundles")
@require_role("admin")
def bundles_list():
    rows = Bundle.query.order_by(Bundle.created_at.desc()).all()
    return jsonify(bundles=[b.to_dict() for b in rows])


@bp.get("/bundles/<int:bid>")
@require_role("admin")
def bundle_get(bid):
    b = db.session.get(Bundle, bid)
    if not b:
        return jsonify(error="not_found"), 404
    return jsonify(bundle=b.to_dict())


@bp.post("/bundles")
@require_role("admin")
def bundle_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    status = d.get("status", "draft")
    if status not in ("draft", "published", "unpublished"):
        return jsonify(error="bad_status"), 422
    try:
        catalog, courses, videos = _bundle_input(d)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    b = Bundle(
        title=d["title"], title_en=d.get("title_en"),
        slug=slugify(d.get("slug") or d["title"], lambda s: Bundle.query.filter_by(slug=s).first() is not None),
        description=d.get("description", ""), description_en=d.get("description_en"),
        image=d.get("image"), price=catalog["price"], price_usd=catalog["price_usd"], currency=catalog["currency"],
        access_days=catalog["access_days"], access_type=catalog["access_type"], status=catalog["status"],
        courses=courses, videos=videos,
    )
    db.session.add(b)
    db.session.commit()
    return jsonify(bundle=b.to_dict()), 201


@bp.patch("/bundles/<int:bid>")
@require_role("admin")
def bundle_update(bid):
    b = db.session.get(Bundle, bid)
    if not b:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    if "status" in d and d["status"] not in ("draft", "published", "unpublished"):
        return jsonify(error="bad_status"), 422
    try:
        catalog, courses, videos = _bundle_input(d, current=b)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    for f in ("title", "title_en", "description", "description_en", "image"):
        if f in d:
            setattr(b, f, d[f])
    for f in ("price", "price_usd", "currency", "access_days", "access_type", "status"):
        setattr(b, f, catalog[f])
    b.courses = courses
    b.videos = videos
    db.session.commit()
    return jsonify(bundle=b.to_dict())


@bp.delete("/bundles/<int:bid>")
@require_role("admin")
def bundle_delete(bid):
    b = db.session.get(Bundle, bid)
    if not b:
        return jsonify(error="not_found"), 404
    db.session.delete(b)
    db.session.commit()
    return jsonify(deleted=bid)


# ------------------------------ course reviews ------------------------------

REVIEW_STATUSES = ("published", "hidden")


@bp.get("/reviews")
@require_role("admin")
def reviews_list():
    q = CourseReview.query
    status = request.args.get("status")
    if status in REVIEW_STATUSES:
        q = q.filter_by(status=status)
    course_id = request.args.get("course_id", type=int)
    if course_id:
        q = q.filter_by(course_id=course_id)
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 25, type=int), 1), 100)
    pg = db.paginate(q.order_by(CourseReview.created_at.desc(), CourseReview.id.desc()),
                     page=page, per_page=per_page, error_out=False)
    return jsonify(reviews=[r.to_dict(admin=True) for r in pg.items],
                   total=pg.total, page=pg.page, pages=pg.pages)


@bp.patch("/reviews/<int:rid>")
@require_role("admin")
def review_update(rid):
    """Publish or hide. Hiding recounts, so the average always matches what is readable."""
    review = db.session.get(CourseReview, rid)
    if not review:
        return jsonify(error="not_found"), 404
    status = (request.get_json() or {}).get("status")
    if status not in REVIEW_STATUSES:
        return jsonify(error="bad_status"), 422
    review.status = status
    db.session.flush()
    refresh_course_rating(review.course)
    db.session.commit()
    return jsonify(review=review.to_dict(admin=True))


@bp.delete("/reviews/<int:rid>")
@require_role("admin")
def review_delete(rid):
    review = db.session.get(CourseReview, rid)
    if not review:
        return jsonify(error="not_found"), 404
    course = review.course
    db.session.delete(review)
    db.session.flush()
    refresh_course_rating(course)
    db.session.commit()
    return jsonify(deleted=rid)


# ------------------------------ learning paths ------------------------------

# ponytail: no validate_catalog_item call — a path carries no price and no access tier,
# so there is nothing for the catalog validator to check. Its courses gate themselves.

def _path_assignments(data, current=None):
    """Ordered PathCourse rows for the given course_ids, or the current ones untouched."""
    if "course_ids" not in data:
        return None
    courses = _bundle_ids(data, "course_ids", Course, "course_not_found")
    return [PathCourse(course_id=c.id, position=i) for i, c in enumerate(courses)]


def _path_fields(data):
    """Validate the path-only fields. Returns nothing; raises on bad input."""
    if "level" in data and data["level"] not in LEVELS:
        raise CatalogValidationError(["bad_level"])
    if "status" in data and data["status"] not in ("draft", "published", "unpublished"):
        raise CatalogValidationError(["bad_status"])


@bp.get("/paths")
@require_role("admin")
def paths_list():
    rows = LearningPath.query.order_by(LearningPath.sort_order, LearningPath.id).all()
    return jsonify(paths=[p.to_dict() for p in rows])


@bp.get("/paths/<int:pid>")
@require_role("admin")
def path_get(pid):
    p = db.session.get(LearningPath, pid)
    if not p:
        return jsonify(error="not_found"), 404
    return jsonify(path=p.to_dict())


@bp.post("/paths")
@require_role("admin")
def path_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    try:
        _path_fields(d)
        assignments = _path_assignments(d) or []
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    p = LearningPath(
        title=d["title"], title_en=d.get("title_en"),
        slug=slugify(d.get("slug") or d["title"],
                     lambda s: LearningPath.query.filter_by(slug=s).first() is not None),
        description=d.get("description", ""), description_en=d.get("description_en"),
        level=d.get("level", "beginner"), status=d.get("status", "draft"),
        sort_order=d.get("sort_order", 0), course_assignments=assignments,
    )
    db.session.add(p)
    db.session.commit()
    return jsonify(path=p.to_dict()), 201


@bp.patch("/paths/<int:pid>")
@require_role("admin")
def path_update(pid):
    p = db.session.get(LearningPath, pid)
    if not p:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    try:
        _path_fields(d)
        assignments = _path_assignments(d, current=p)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    for f in ("title", "title_en", "description", "description_en", "level", "status", "sort_order"):
        if f in d:
            setattr(p, f, d[f])
    if assignments is not None:
        # Drop the old rows first: reordering reuses the same (path, course) pairs, and
        # without this flush the inserts race the orphan deletes into uq_path_course.
        p.course_assignments.clear()
        db.session.flush()
        p.course_assignments = assignments
    db.session.commit()
    return jsonify(path=p.to_dict())


@bp.delete("/paths/<int:pid>")
@require_role("admin")
def path_delete(pid):
    p = db.session.get(LearningPath, pid)
    if not p:
        return jsonify(error="not_found"), 404
    db.session.delete(p)
    db.session.commit()
    return jsonify(deleted=pid)


# ------------------------------ video catalog ------------------------------

def _play_counts(lesson_ids):
    """Real plays per video: sessions that reached a first frame, and distinct accounts.

    Counted from video_playback_sessions rather than a new column, so nothing has to be
    kept in sync and it is right for every video that has ever played -- local ones
    included, which is what the client asked to see. One grouped query per page, not
    one per row.
    """
    if not lesson_ids:
        return {}
    rows = (
        db.session.query(
            VideoPlaybackSession.video_id,
            db.func.count(VideoPlaybackSession.id),
            db.func.count(db.func.distinct(VideoPlaybackSession.user_id)),
        )
        .filter(VideoPlaybackSession.video_id.in_(lesson_ids),
                VideoPlaybackSession.first_played_at.isnot(None))
        .group_by(VideoPlaybackSession.video_id)
        .all()
    )
    return {video_id: {"plays": plays, "viewers": viewers} for video_id, plays, viewers in rows}


def _video_dict(l, counts=None):
    d = l.to_dict()
    if counts is not None:
        stats = counts.get(l.id) or {"plays": 0, "viewers": 0}
        d["plays"] = stats["plays"]
        d["viewers"] = stats["viewers"]
    d["title_en"] = l.title_en
    d["description_en"] = l.description_en
    d["vdocipher_video_id"] = l.vdocipher_video_id
    # Where the video is served from, so the library can say so rather than leaving an
    # admin to infer it from a missing provider id.
    d["source"] = l.source
    d["local_status"] = l.local_status
    d["local_error"] = l.local_error
    # Which courses this video may join at all: the server refuses a course owned by a
    # different instructor, so the picker should not offer one.
    d["instructor_id"] = l.instructor_id
    d["courses"] = [
        {
            "id": row.course.id, "title": row.course.title, "title_en": row.course.title_en,
            "position": row.position,
        }
        for row in l.course_assignments
    ]
    return d


def _delete_catalog_video(video_id):
    video = db.session.get(Lesson, video_id)
    if not video:
        return jsonify(error="not_found"), 404
    has_dependencies = (
        video.course_id is not None
        or video.module_id is not None
        or CourseVideo.query.filter_by(video_id=video_id).count()
        or db.session.query(bundle_videos.c.bundle_id).filter(bundle_videos.c.video_id == video_id).count()
        or Payment.query.filter_by(video_id=video_id).count()
        or VideoEntitlement.query.filter_by(video_id=video_id).count()
        or LessonProgress.query.filter_by(lesson_id=video_id).count()
    )
    if has_dependencies:
        # Named, so the admin knows where to detach it rather than hunting for it.
        courses = [row.course.title for row in video.course_assignments]
        return jsonify(error="video_in_use", courses=courses), 409
    # A self-hosted video owns files on disk. Dropping only the row would leave its
    # packaged HLS behind, counted by the storage card and served to nobody.
    from ...services import local_video

    local_video.delete(current_app, video_id)
    db.session.delete(video)
    db.session.commit()
    return jsonify(deleted=video_id)


def _catalog_video_fields(data, current=None):
    if "criteria" in data:
        return None, (jsonify(error="catalog_validation_failed", errors=["unsupported_criteria"]), 422)
    try:
        catalog = validate_catalog_item({
            "status": data.get("status", "draft"),
            "access_type": data.get("access_type", "free"),
            "price": data.get("price", 0),
            "price_usd": data.get("price_usd"),
            "currency": data.get("currency", "EGP"),
            "category_id": data.get("category_id"),
            "access_days": data.get("access_days"),
        } if current is None else {
            key: data[key]
            for key in ("status", "access_type", "price", "price_usd", "currency", "category_id", "access_days")
            if key in data
        }, current=current, require_category=False)
    except CatalogValidationError as exc:
        return None, (jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422)
    # Neither a section nor a presenter is required: the library filters on one and the
    # video page credits the other, and a clip that has neither is still a clip worth
    # publishing. What is given, though, has to exist.
    if catalog["category_id"] is not None and not db.session.get(Category, catalog["category_id"]):
        return None, (jsonify(error="catalog_validation_failed", errors=["invalid_category"]), 422)

    # A presenter is optional. The platform's own clips -- promos, how-tos, anything the
    # client records himself -- have no instructor to credit, and demanding one blocked
    # the upload outright. A presenter that is named still has to be a real instructor.
    instructor_id = data.get("instructor_id", current.instructor_id if current else None) or None
    if instructor_id and not User.query.filter_by(id=instructor_id, role="instructor").first():
        return None, (jsonify(error="catalog_validation_failed", errors=["invalid_instructor"]), 422)
    catalog["instructor_id"] = instructor_id
    return catalog, None


def set_video_courses(video, course_ids):
    if not isinstance(course_ids, list):
        raise CatalogValidationError(["invalid_course_ids"])
    wanted = set(course_ids or [])
    if not all(isinstance(course_id, int) and not isinstance(course_id, bool) for course_id in wanted):
        raise CatalogValidationError(["invalid_course_ids"])
    courses = Course.query.filter(Course.id.in_(wanted)).all() if wanted else []
    if len(courses) != len(wanted):
        raise CatalogValidationError(["course_not_found"])
    # A video belongs to its instructor, so it cannot be dropped into someone else's
    # course. Every path that attaches a video routes through here, so the rule is
    # enforced once rather than in each caller. Videos with no instructor yet (older
    # rows) have no ownership to contradict.
    if video.instructor_id:
        if any(course.instructor_id != video.instructor_id for course in courses):
            raise CatalogValidationError(["course_instructor_mismatch"])
    validate_video_bundle_compatibility(
        video, standalone=not wanted and not video.course_id and not video.module_id,
    )
    existing = {row.course_id: row for row in video.course_assignments}
    for course_id, row in existing.items():
        if course_id not in wanted:
            db.session.delete(row)
    for course in courses:
        if course.id not in existing:
            last = CourseVideo.query.filter_by(course_id=course.id).order_by(CourseVideo.position.desc()).first()
            db.session.add(CourseVideo(
                course_id=course.id, video_id=video.id, position=(last.position + 1 if last else 0),
            ))


def add_video_courses(video, course_ids):
    if not isinstance(course_ids, list):
        raise CatalogValidationError(["invalid_course_ids"])
    wanted = set(course_ids)
    if not all(isinstance(course_id, int) and not isinstance(course_id, bool) for course_id in wanted):
        raise CatalogValidationError(["invalid_course_ids"])
    existing = {row.course_id for row in video.course_assignments}
    set_video_courses(video, sorted(existing | wanted))


def reorder_course_videos(course, video_ids):
    if not isinstance(video_ids, list) or any(not isinstance(video_id, int) or isinstance(video_id, bool) for video_id in video_ids):
        raise CatalogValidationError(["invalid_video_ids"])
    rows = {row.video_id: row for row in course.video_assignments}
    if len(video_ids) != len(rows) or set(rows) != set(video_ids):
        raise CatalogValidationError(["video_order_membership_mismatch"])
    for position, video_id in enumerate(video_ids):
        rows[video_id].position = position


@bp.get("/videos")
@require_role("admin")
def videos_list():
    """Paginated canonical catalog videos with optional metadata/assignment filters."""
    q = Lesson.query
    cid = request.args.get("course_id", type=int)
    if cid:
        q = q.outerjoin(CourseModule, Lesson.module_id == CourseModule.id).outerjoin(
            CourseVideo, CourseVideo.video_id == Lesson.id,
        ).filter(db.or_(
            Lesson.course_id == cid,
            CourseModule.course_id == cid,
            CourseVideo.course_id == cid,
        )).distinct()
    elif request.args.get("standalone") == "1":
        q = q.outerjoin(CourseVideo, CourseVideo.video_id == Lesson.id).filter(
            CourseVideo.id.is_(None), Lesson.course_id.is_(None), Lesson.module_id.is_(None),
        )
    if request.args.get("status"):
        q = q.filter(Lesson.status == request.args["status"])
    if request.args.get("category_id", type=int):
        q = q.filter(Lesson.category_id == request.args.get("category_id", type=int))
    if request.args.get("access_type"):
        q = q.filter(Lesson.access_type == request.args["access_type"])
    if request.args.get("q"):
        like = f"%{request.args['q']}%"
        q = q.filter(db.or_(Lesson.title.ilike(like), Lesson.title_en.ilike(like), Lesson.vdocipher_video_id.ilike(like)))
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 20, type=int), 1), 100)
    pg = db.paginate(q.order_by(Lesson.created_at.desc(), Lesson.id.desc()), page=page, per_page=per_page, error_out=False)
    counts = _play_counts([l.id for l in pg.items])
    return jsonify(items=[_video_dict(l, counts) for l in pg.items], total=pg.total, page=pg.page, pages=pg.pages)


VIDEO_PROVIDER_STATUSES = ("ready", "preparing", "queued", "failed")
VIDEO_PUBLICATION_STATUSES = ("draft", "published", "unpublished")
VIDEO_ASSIGNMENTS = ("assigned", "unassigned")


class _InvalidVideoLibraryQuery(ValueError):
    pass


def _video_library_positive_arg(name, default, maximum=None):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise _InvalidVideoLibraryQuery from None
    if value <= 0 or maximum is not None and value > maximum:
        raise _InvalidVideoLibraryQuery
    return value


def _video_library_id_arg(name):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return None
    return _video_library_positive_arg(name, None)


def _video_library_enum_arg(name, allowed):
    raw = (request.args.get(name) or "").lower()
    if raw and raw not in allowed:
        raise _InvalidVideoLibraryQuery
    return raw


def _video_library_refresh_arg():
    raw = request.args.get("refresh")
    if raw is None or raw == "":
        return False
    if raw != "1":
        raise _InvalidVideoLibraryQuery
    return True


def _library_catalog_matches(catalog, category_id, access_type, publication, course_id, assignment, query):
    if category_id and (catalog.get("category") or {}).get("id") != category_id:
        return False
    if access_type and catalog["access_type"] != access_type:
        return False
    if publication and catalog["status"] != publication:
        return False
    courses = catalog["courses"]
    if course_id and not any(course["id"] == course_id for course in courses):
        return False
    if assignment == "assigned" and not courses:
        return False
    if assignment == "unassigned" and courses:
        return False
    if query:
        query = query.lower()
        return any(query in str(catalog.get(field) or "").lower() for field in (
            "title", "title_en", "description", "description_en", "vdocipher_video_id",
        ))
    return True


@bp.get("/video-library")
@require_role("admin")
def video_library():
    """One normalized, exact-folder source for the Admin video-library screen."""
    try:
        folder_id = vdocipher_admin.validate_folder_id(request.args.get("folder_id") or "root")
        query = (request.args.get("q") or "").strip()
        provider_status = _video_library_enum_arg("status", VIDEO_PROVIDER_STATUSES)
        category_id = _video_library_id_arg("category_id")
        access_type = _video_library_enum_arg("access_type", ACCESS_TYPES)
        publication = _video_library_enum_arg("publication", VIDEO_PUBLICATION_STATUSES)
        course_id = _video_library_id_arg("course_id")
        assignment = _video_library_enum_arg("assignment", VIDEO_ASSIGNMENTS)
        page = _video_library_positive_arg("page", 1)
        per_page = _video_library_positive_arg("per_page", 20, 40)
        refresh = _video_library_refresh_arg()
    except (_InvalidVideoLibraryQuery, VdoCipherAdminError):
        return jsonify(error="invalid_video_library_query"), 422
    try:
        provider = vdocipher_admin.list_all_folder_videos(folder_id=folder_id, refresh=refresh)
    except VdoCipherAdminError as exc:
        return _vdocipher_error(exc)

    provider_lessons = Lesson.query.filter(Lesson.vdocipher_video_id.isnot(None)).order_by(Lesson.id).all()
    counts = _play_counts([lesson.id for lesson in provider_lessons])
    catalog_by_provider = {
        lesson.vdocipher_video_id: _video_dict(lesson, counts) for lesson in provider_lessons
    }
    local_filters = bool(category_id or access_type or publication or course_id or assignment == "assigned")
    normalized = []
    for provider_video in provider["videos"]:
        catalog = catalog_by_provider.get(provider_video["id"])
        provider_match = not provider_status or str(provider_video.get("status") or "").lower() == provider_status
        provider_search = not query or query.lower() in provider_video["id"].lower() or query.lower() in provider_video["title"].lower()
        if not provider_match or not provider_search and not (catalog and _library_catalog_matches(catalog, category_id, access_type, publication, course_id, assignment, query)):
            continue
        if catalog:
            if not _library_catalog_matches(catalog, category_id, access_type, publication, course_id, assignment, ""):
                continue
        elif local_filters or assignment == "assigned":
            continue
        item = {**provider_video, "provider_id": provider_video["id"]}
        if catalog:
            item["catalog"] = catalog
        normalized.append(item)

    if folder_id == "root" and not provider_status:
        standalone = Lesson.query.filter(Lesson.vdocipher_video_id.is_(None)).order_by(Lesson.id).all()
        # Counted here too. Without this a self-hosted video -- which is every video not on
        # VdoCipher, course or no course -- came back with no play count at all, so the
        # library showed a figure for some rows and nothing for others.
        standalone_counts = _play_counts([lesson.id for lesson in standalone])
        for lesson in standalone:
            catalog = _video_dict(lesson, standalone_counts)
            if not _library_catalog_matches(catalog, category_id, access_type, publication, course_id, assignment, query):
                continue
            normalized.append({
                "id": f"catalog-{lesson.id}", "provider_id": None, "title": catalog["title"],
                "description": catalog["description"], "poster": "", "duration_seconds": None,
                "status": None, "uploaded_at": None, "catalog": catalog,
            })

    total = len(normalized)
    pages = max((total + per_page - 1) // per_page, 1)
    page = min(page, pages)
    start = (page - 1) * per_page
    return jsonify(items=normalized[start:start + per_page], total=total, page=page, pages=pages, per_page=per_page)


@bp.get("/videos/<int:vid>")
@require_role("admin")
def video_get(vid):
    l = db.session.get(Lesson, vid)
    if not l:
        return jsonify(error="not_found"), 404
    return jsonify(video=_video_dict(l, _play_counts([l.id])))


@bp.post("/videos")
@require_role("admin")
def video_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    catalog, error = _catalog_video_fields(d)
    if error:
        return error
    provider_id = d.get("vdocipher_video_id") or None
    if provider_id and Lesson.query.filter_by(vdocipher_video_id=provider_id).first():
        return jsonify(error="duplicate_video"), 409
    course_ids = d.get("course_ids")
    if course_ids is None:
        course_ids = [d["course_id"]] if d.get("course_id") else []
    l = Lesson(
        course_id=None, module_id=None,
        title=d["title"], title_en=d.get("title_en"),
        description=d.get("description", ""), description_en=d.get("description_en"),
        category_id=catalog["category_id"], instructor_id=catalog["instructor_id"],
        price=catalog["price"], price_usd=catalog["price_usd"], currency=catalog["currency"],
        access_days=catalog["access_days"], access_type=catalog["access_type"], status=catalog["status"],
        duration_minutes=d.get("duration_minutes"),
        poster=d.get("poster") or None, poster_tall=d.get("poster_tall") or None,
        vdocipher_video_id=provider_id,
        is_protected=d.get("is_protected", access_is_paid(catalog["access_type"])),
    )
    db.session.add(l)
    db.session.flush()
    try:
        set_video_courses(l, course_ids)
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(l)), 201


@bp.patch("/videos/<int:vid>")
@require_role("admin")
def video_update(vid):
    l = db.session.get(Lesson, vid)
    if not l:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    catalog, error = _catalog_video_fields(d, current=l)
    if error:
        return error
    # The same rule from the other direction: re-pricing a self-hosted video would put
    # paid content behind no DRM. Re-upload it to VdoCipher first.
    if l.source == "local" and access_is_paid(catalog["access_type"]):
        return jsonify(error="paid_requires_vdocipher"), 422
    try:
        validate_video_bundle_compatibility(l, access_type=catalog["access_type"])
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    if "vdocipher_video_id" in d:
        provider_id = d["vdocipher_video_id"] or None
        duplicate = Lesson.query.filter(Lesson.vdocipher_video_id == provider_id, Lesson.id != l.id).first() if provider_id else None
        if duplicate:
            return jsonify(error="duplicate_video"), 409
    for f in ("title", "title_en", "description", "description_en", "duration_minutes", "poster", "poster_tall", "vdocipher_video_id", "is_protected"):
        if f in d:
            setattr(l, f, (d[f] or None) if f == "vdocipher_video_id" else d[f])
    for f in ("price", "price_usd", "currency", "category_id", "instructor_id", "access_days", "access_type", "status"):
        setattr(l, f, catalog[f])
    course_ids = d.get("course_ids")
    if course_ids is None and "course_id" in d:
        course_ids = [d["course_id"]] if d["course_id"] else []
    if course_ids is not None:
        try:
            set_video_courses(l, course_ids)
        except CatalogValidationError as exc:
            db.session.rollback()
            return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(l))


@bp.delete("/videos/<int:vid>")
@require_role("admin")
def video_delete(vid):
    return _delete_catalog_video(vid)


@bp.post("/videos/<int:vid>/courses")
@require_role("admin")
def video_courses_set(vid):
    l = db.session.get(Lesson, vid)
    if not l:
        return jsonify(error="not_found"), 404
    course_ids = (request.get_json() or {}).get("course_ids")
    if not isinstance(course_ids, list):
        return jsonify(error="catalog_validation_failed", errors=["invalid_course_ids"]), 422
    try:
        set_video_courses(l, course_ids)
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(l))


@bp.post("/videos/<int:vid>/courses/add")
@require_role("admin")
def video_courses_add(vid):
    l = db.session.get(Lesson, vid)
    if not l:
        return jsonify(error="not_found"), 404
    course_ids = (request.get_json() or {}).get("course_ids")
    if not isinstance(course_ids, list):
        return jsonify(error="catalog_validation_failed", errors=["invalid_course_ids"]), 422
    try:
        add_video_courses(l, course_ids)
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(l))


@bp.delete("/videos/<int:vid>/courses/<int:cid>")
@require_role("admin")
def video_course_delete(vid, cid):
    row = CourseVideo.query.filter_by(video_id=vid, course_id=cid).first()
    if not row:
        return jsonify(error="not_found"), 404
    db.session.delete(row)
    db.session.commit()
    l = db.session.get(Lesson, vid)
    return jsonify(video=_video_dict(l))


@bp.put("/courses/<int:cid>/videos/order")
@require_role("admin")
def course_videos_order(cid):
    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="course_not_found"), 404
    video_ids = (request.get_json() or {}).get("video_ids")
    try:
        reorder_course_videos(course, video_ids)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(ok=True, count=len(video_ids))


@bp.put("/courses/<int:cid>/videos/<int:vid>/module")
@require_role("admin")
def course_video_module(cid, vid):
    """Place one of a course's videos in a unit (or remove it from units with null)."""
    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="course_not_found"), 404
    row = CourseVideo.query.filter_by(course_id=cid, video_id=vid).first()
    if not row:
        return jsonify(error="not_assigned"), 404

    module_id = (request.get_json() or {}).get("module_id")
    if module_id is not None:
        module = db.session.get(CourseModule, module_id)
        # A unit from another course would silently vanish from this one's accordion.
        if not module or module.course_id != cid:
            return jsonify(error="module_not_found"), 422
    row.module_id = module_id
    db.session.commit()
    return jsonify(ok=True, video_id=vid, module_id=module_id)


@bp.get("/courses/<int:cid>/access")
@require_role("admin")
def course_access_check(cid):
    """Which lectures would not match the course if it were set to `access_type`."""
    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="not_found"), 404
    access_type = request.args.get("access_type") or course.access_type
    if access_type not in ACCESS_TYPES:
        return jsonify(error="invalid_access_type"), 422
    return jsonify(lectures=access_alignment.differing(course, access_type))


@bp.post("/courses/<int:cid>/access")
@require_role("admin")
def course_access_align(cid):
    """One setting for the course and its lectures together."""
    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="not_found"), 404
    try:
        changed, left = access_alignment.align(course, (request.get_json() or {}).get("access_type"))
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(course=course.to_dict(), changed=changed, left=left)


@bp.put("/courses/<int:cid>/videos/<int:vid>/access")
@require_role("admin")
def course_video_access(cid, vid):
    """Who may watch one lecture, set from the course page: a free preview, or back again."""
    course = db.session.get(Course, cid)
    row = CourseVideo.query.filter_by(course_id=cid, video_id=vid).first()
    if not course or not row:
        return jsonify(error="not_found"), 404
    try:
        access_alignment.set_lecture(row.video, (request.get_json() or {}).get("access_type"), course)
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(row.video))


@bp.post("/courses/<int:cid>/videos/reorder")
@require_role("admin")
def videos_reorder(cid):
    """Compatibility alias for deployed clients using the old ``order`` body key."""
    course = db.session.get(Course, cid)
    if not course:
        return jsonify(error="course_not_found"), 404
    order = (request.get_json() or {}).get("order")
    try:
        reorder_course_videos(course, order)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(ok=True, count=len(order))


# ------------------------------ vdocipher admin ------------------------------

def _vdocipher_error(e):
    code = str(e)
    statuses = {
        "vdocipher_not_found": 404,
        "vdocipher_rate_limited": 429,
        "vdocipher_invalid_folder": 422,
        "vdocipher_invalid_video": 422,
        "vdocipher_forbidden": 403,
    }
    # detail carries VdoCipher's own wording (plan limits, permissions) — admin-only view
    detail = getattr(e, "detail", None)
    payload = {"error": code}
    if detail:
        payload["detail"] = detail
    return jsonify(payload), statuses.get(code, 503)


@bp.post("/vdocipher/test")
@require_role("admin")
def vdocipher_test():
    try:
        vdocipher_admin.list_videos(limit=1, refresh=True)
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)
    return jsonify(ok=True, configured=vdocipher_admin.configured())


@bp.post("/vdocipher/sync-folders")
@require_role("admin")
def vdocipher_sync_folders():
    try:
        folders = vdocipher_admin.ensure_platform_folders(bool((request.get_json() or {}).get("all_courses")))
        db.session.commit()
    except VdoCipherAdminError as e:
        db.session.rollback()
        return _vdocipher_error(e)
    return jsonify(ok=True, folders=folders)


@bp.get("/vdocipher/videos")
@require_role("admin")
def vdocipher_videos():
    try:
        data = vdocipher_admin.list_videos(
            q=request.args.get("q"),
            folder_id=request.args.get("folder_id"),
            page=request.args.get("page", 1, type=int),
            limit=request.args.get("limit", 20, type=int),
            refresh=request.args.get("refresh") == "1",
        )
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)
    return jsonify(data)


@bp.get("/vdocipher/folders/<folder_id>")
@require_role("admin")
def vdocipher_folder(folder_id):
    try:
        return jsonify(vdocipher_admin.list_folder(folder_id, refresh=request.args.get("refresh") == "1"))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.post("/vdocipher/folders")
@require_role("admin")
def vdocipher_folder_create():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify(error="name_required"), 422
    try:
        folder = vdocipher_admin.create_folder(name, data.get("parent_id") or "root")
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)
    return jsonify(folder=folder), 201


@bp.patch("/vdocipher/folders/<folder_id>")
@require_role("admin")
def vdocipher_folder_rename(folder_id):
    name = ((request.get_json() or {}).get("name") or "").strip()
    if not name:
        return jsonify(error="name_required"), 422
    try:
        return jsonify(vdocipher_admin.rename_folder(folder_id, name))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.post("/vdocipher/move")
@require_role("admin")
def vdocipher_move():
    data = request.get_json() or {}
    video_ids = data.get("video_ids")
    folder_ids = data.get("folder_ids")
    if not data.get("folder_id") or not isinstance(video_ids, list) or not isinstance(folder_ids, list):
        return jsonify(error="move_items_required"), 422
    if not video_ids and not folder_ids:
        return jsonify(error="move_items_required"), 422
    try:
        return jsonify(vdocipher_admin.move_items(data["folder_id"], video_ids, folder_ids))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.delete("/vdocipher/folders/<folder_id>")
@require_role("admin")
def vdocipher_folder_delete(folder_id):
    try:
        return jsonify(vdocipher_admin.delete_folder(folder_id))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.get("/vdocipher/videos/<video_id>")
@require_role("admin")
def vdocipher_video_get(video_id):
    try:
        return jsonify(video=vdocipher_admin.get_video(video_id))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.patch("/vdocipher/videos/<video_id>")
@require_role("admin")
def vdocipher_video_update(video_id):
    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify(error="title_required"), 422
    if "description" not in data or not isinstance(data["description"], str):
        return jsonify(error="description_required"), 422
    try:
        return jsonify(vdocipher_admin.update_video(video_id, title, data["description"]))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.post("/vdocipher/videos/<video_id>/preview")
@require_role("admin")
def vdocipher_video_preview(video_id):
    try:
        return jsonify(vdocipher_admin.preview(video_id))
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)


@bp.post("/vdocipher/upload-credentials")
@require_role("admin")
def vdocipher_upload_credentials():
    d = request.get_json() or {}
    title = (d.get("title") or "").strip()
    if not title:
        return jsonify(error="title_required"), 422
    cid = d.get("course_id")
    course = db.session.get(Course, cid) if cid else None
    if cid and not course:
        return jsonify(error="course_not_found"), 404
    try:
        if "folder_id" in d:
            folder_id = d["folder_id"]
        elif course:
            folder_id = vdocipher_admin.ensure_course_folder(course)
        else:
            folder_id = vdocipher_admin.ensure_platform_folders(False)["standalone"]
        result = vdocipher_admin.create_upload(title, folder_id)
        db.session.commit()
    except VdoCipherAdminError as e:
        db.session.rollback()
        return _vdocipher_error(e)
    return jsonify(result)


@bp.post("/vdocipher/import")
@require_role("admin")
def vdocipher_import():
    d = request.get_json() or {}
    if not d.get("video_id"):
        return jsonify(error="video_id_required"), 422
    try:
        d["video_id"] = vdocipher_admin.validate_video_id(d["video_id"])
    except VdoCipherAdminError as e:
        return _vdocipher_error(e)
    if d.get("sync_provider_metadata") is True:
        try:
            provider_video = vdocipher_admin.get_video(d["video_id"])
        except VdoCipherAdminError as e:
            return _vdocipher_error(e)
        if not video_poster.chosen(d.get("poster")):
            d["poster"] = provider_video.get("poster") or d.get("poster") or None
        if d.get("duration_minutes") is None and provider_video.get("duration_seconds"):
            d["duration_minutes"] = max(1, round(provider_video["duration_seconds"] / 60))
    course_ids = d.get("course_ids")
    if course_ids is None:
        course_ids = [d["course_id"]] if d.get("course_id") else []
    if not isinstance(course_ids, list) or any(
        not isinstance(course_id, int) or isinstance(course_id, bool) for course_id in course_ids
    ):
        return jsonify(error="catalog_validation_failed", errors=["invalid_course_ids"]), 422
    existing = Lesson.query.filter_by(vdocipher_video_id=d["video_id"]).first()
    catalog, error = _catalog_video_fields(d, current=existing)
    if error:
        return error
    if existing:
        try:
            validate_video_bundle_compatibility(existing, access_type=catalog["access_type"])
            for field in ("category_id", "price", "price_usd", "currency", "access_days", "access_type", "status"):
                setattr(existing, field, catalog[field])
            for field in ("title", "title_en", "description", "description_en", "duration_minutes", "poster", "poster_tall"):
                if field in d:
                    setattr(existing, field, d[field])
            add_video_courses(existing, course_ids)
        except CatalogValidationError as exc:
            db.session.rollback()
            return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
        db.session.commit()
        return jsonify(video=_video_dict(existing), reused=True)
    try:
        for course_id in course_ids:
            course = db.session.get(Course, course_id)
            if not course:
                raise CatalogValidationError(["course_not_found"])
            vdocipher_admin.ensure_course_folder(course)
        if not course_ids and not db.session.get(Setting, "vdocipher_standalone_folder_id"):
            vdocipher_admin.ensure_platform_folders(False)
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    except VdoCipherAdminError as e:
        db.session.rollback()
        return _vdocipher_error(e)
    l = Lesson(
        course_id=None,
        module_id=None,
        title=d.get("title") or d["video_id"],
        title_en=d.get("title_en"),
        description=d.get("description", ""), description_en=d.get("description_en"),
        category_id=catalog["category_id"], instructor_id=catalog["instructor_id"],
        price=catalog["price"], price_usd=catalog["price_usd"], currency=catalog["currency"],
        access_days=catalog["access_days"], access_type=catalog["access_type"], status=catalog["status"],
        duration_minutes=d.get("duration_minutes"),
        poster=d.get("poster") or None, poster_tall=d.get("poster_tall") or None,
        vdocipher_video_id=d["video_id"],
        # Capture protection follows the access type, as it does everywhere else that
        # creates a video. It was hardcoded True here, so every VdoCipher import came out
        # protected -- including a free one, which then refused to play outside Edge and
        # told the viewer to go and find another browser for content that costs nothing.
        is_protected=d.get("is_protected", access_is_paid(catalog["access_type"])),
    )
    db.session.add(l)
    db.session.flush()
    try:
        set_video_courses(l, course_ids)
    except CatalogValidationError as exc:
        db.session.rollback()
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    db.session.commit()
    return jsonify(video=_video_dict(l)), 201


# ------------------------------ site settings ------------------------------

from ...site_settings import admin_settings, validate_settings_payload

@bp.get("/settings")
@require_role("admin")
def settings_get():
    usd_rate.automatic()  # so the page shows today's rate beside the box that replaces it
    return _settings_answer()


def _settings_answer():
    """Everything the page edits. A key that is stored is named, never shown again: the page
    has no use for it, and any script that got into an admin's browser would."""
    rows = {setting.key: setting.value for setting in Setting.query.all()}
    hidden = [k for k in rows if k.startswith("secret_") and k != "secret_kashier_test_accounts"]
    return jsonify(settings=admin_settings({k: "" if k in hidden else v for k, v in rows.items()}),
                   secrets_set=sorted(k for k in hidden if rows[k]))


def _kashier_errors(data):
    """Why these settings must not open real payments, or nothing. Checked against what would
    be stored after saving. Silent when nothing of Kashier's is being saved."""
    if not any(key == "kashier_mode" or key.startswith("secret_kashier_") for key in data):
        return []

    def after(key):
        row = db.session.get(Setting, key)
        stored = row.value if row else None
        return (data.get(key) or stored) if key.startswith("secret_") else data.get(key, stored)

    live_key, live_secret = after("secret_kashier_live_api_key"), after("secret_kashier_live_secret")
    errors = []
    for live, test in ((live_key, after("secret_kashier_api_key")),
                       (live_secret, after("secret_kashier_secret"))):
        if live and (live == test or live.startswith("ksk_test_")):
            errors.append("kashier_live_is_test_key")
    # The Payment API key is a plain id; a "$" or a ksk_ prefix is the Secret key in its place.
    if live_key and ("$" in live_key or live_key.startswith("ksk_")):
        errors.append("kashier_keys_swapped")
    if after("kashier_mode") == "live" and not (after("secret_kashier_merchant_id") and live_key and live_secret):
        errors.append("kashier_live_keys_missing")
    if errors:
        return list(dict.fromkeys(errors))
    row = db.session.get(Setting, "secret_kashier_live_secret")
    if live_secret and live_secret != (row.value if row else None) and kashier.secret_refused(live_secret, "live"):
        return ["kashier_live_secret_refused"]
    return []


@bp.put("/settings")
@require_role("admin")
def settings_put():
    """Bulk upsert: body is a flat {key: value} map."""
    data, errors = validate_settings_payload(request.get_json(silent=True))
    if errors:
        return jsonify(error="validation", errors=errors), 422
    # The daily rate is the server's own record. The settings page sends every key back, and
    # an old page would otherwise overwrite today's rate with the one it loaded.
    data.pop(usd_rate.AUTO_KEY, None)
    data.pop(video_traffic.READ_KEY, None)
    for key in data:
        if key.startswith("secret_kashier_") and isinstance(data[key], str):
            data[key] = data[key].strip()  # pasted with a line break, a key signs nothing
    errors = _kashier_errors(data)
    if errors:
        return jsonify(error="validation", errors=errors), 422
    for key, value in data.items():
        # A blank secret means "unchanged" (the password fields come back empty), except the
        # payment-tester list, which is plain text an admin must be able to clear.
        if key.startswith("secret_") and value == "" and key != "secret_kashier_test_accounts":
            continue
        s = db.session.get(Setting, key)
        if s:
            s.value = value
        else:
            db.session.add(Setting(key=key, value=value))
    db.session.commit()
    return _settings_answer()


# ------------------------------ articles (blog + free content) ------------------------------

@bp.get("/articles")
@require_role("admin")
def articles_list():
    q = Article.query
    if request.args.get("type") in ("blog", "content"):
        q = q.filter_by(type=request.args["type"])
    if request.args.get("status") in ("draft", "published"):
        q = q.filter_by(status=request.args["status"])
    page = max(request.args.get("page", 1, type=int), 1)
    pg = db.paginate(q.order_by(Article.created_at.desc()), page=page, per_page=20, error_out=False)
    return jsonify(articles=[a.to_dict() for a in pg.items], total=pg.total, page=pg.page, pages=pg.pages)


@bp.get("/articles/<int:aid>")
@require_role("admin")
def article_get(aid):
    a = db.session.get(Article, aid)
    if not a:
        return jsonify(error="not_found"), 404
    return jsonify(article=a.to_dict(full=True))


@bp.post("/articles")
@require_role("admin")
def article_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    atype = d.get("type", "blog")
    if atype not in ("blog", "content"):
        return jsonify(error="bad_type"), 422
    status = d.get("status", "draft")
    a = Article(
        type=atype,
        title=d["title"],
        title_en=d.get("title_en"),
        slug=slugify(d.get("slug") or d["title"], lambda s: Article.query.filter_by(slug=s).first() is not None),
        excerpt=d.get("excerpt"),
        excerpt_en=d.get("excerpt_en"),
        body=d.get("body", ""),
        body_en=d.get("body_en"),
        cover=d.get("cover"),
        status=status if status in ("draft", "published") else "draft",
        author_id=_uid(),
        published_at=datetime.now(timezone.utc) if status == "published" else None,
    )
    db.session.add(a)
    db.session.commit()
    return jsonify(article=a.to_dict(full=True)), 201


@bp.patch("/articles/<int:aid>")
@require_role("admin")
def article_update(aid):
    a = db.session.get(Article, aid)
    if not a:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    if "status" in d:
        if d["status"] not in ("draft", "published"):
            return jsonify(error="bad_status"), 422
        if d["status"] == "published" and not a.published_at:
            a.published_at = datetime.now(timezone.utc)
    for f in ("type", "title", "title_en", "excerpt", "excerpt_en", "body", "body_en", "cover", "status"):
        if f in d:
            setattr(a, f, d[f])
    db.session.commit()
    return jsonify(article=a.to_dict(full=True))


@bp.delete("/articles/<int:aid>")
@require_role("admin")
def article_delete(aid):
    a = db.session.get(Article, aid)
    if not a:
        return jsonify(error="not_found"), 404
    db.session.delete(a)
    db.session.commit()
    return jsonify(deleted=aid)


# ------------------------------ contact messages inbox ------------------------------

@bp.get("/messages")
@require_role("admin")
def messages_list():
    q = ContactMessage.query
    if request.args.get("unread") == "1":
        q = q.filter_by(is_read=False)
    rows = q.order_by(ContactMessage.created_at.desc()).limit(200).all()
    return jsonify(messages=[m.to_dict() for m in rows],
                   unread=ContactMessage.query.filter_by(is_read=False).count())


@bp.patch("/messages/<int:mid>")
@require_role("admin")
def message_update(mid):
    m = db.session.get(ContactMessage, mid)
    if not m:
        return jsonify(error="not_found"), 404
    m.is_read = bool((request.get_json() or {}).get("is_read", True))
    db.session.commit()
    return jsonify(message=m.to_dict())


@bp.delete("/messages/<int:mid>")
@require_role("admin")
def message_delete(mid):
    m = db.session.get(ContactMessage, mid)
    if not m:
        return jsonify(error="not_found"), 404
    db.session.delete(m)
    db.session.commit()
    return jsonify(deleted=mid)


# ------------------------------ notifications broadcast ------------------------------

@bp.post("/notifications")
@require_role("admin")
def broadcast():
    """Send a notification to all users, or a single role (?role=student|instructor)."""
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
    q = User.query.filter_by(is_active=True)
    if d.get("role") in ROLES:
        q = q.filter_by(role=d["role"])
    n = 0
    for u in q.all():
        db.session.add(Notification(user_id=u.id, type="broadcast", title=d["title"], body=d.get("body")))
        n += 1
    db.session.commit()
    return jsonify(sent=n)


# ------------------------------ promo codes ------------------------------
# Issued by hand to partners and influencers. The discount itself is computed in
# services/promo.py and never comes from a client; these endpoints only manage the codes.

def _promo_dt(value):
    """An ISO date/datetime from the admin form, or None. Refuses garbage rather than
    silently storing a null that would read as "no expiry"."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("invalid_date")


@bp.get("/promo-codes")
@require_role("admin")
def promo_list():
    rows = PromoCode.query.order_by(PromoCode.created_at.desc(), PromoCode.id.desc()).all()
    # Usage is a count over payments, so it is fetched per row. The list is short by
    # nature -- these are handed out to named partners, not generated in bulk.
    return jsonify(codes=[r.to_dict(uses=promo_service.uses(r)) for r in rows])


@bp.post("/promo-codes")
@require_role("admin")
def promo_create():
    d = request.get_json() or {}
    code = promo_service.normalize(d.get("code"))
    if not code:
        return jsonify(error="code_required"), 422
    if PromoCode.query.filter_by(code=code).first():
        return jsonify(error="code_taken"), 409
    kind = d.get("kind") or "percent"
    if kind not in PROMO_KINDS:
        return jsonify(error="invalid_kind"), 422
    try:
        value = float(d.get("value") or 0)
    except (TypeError, ValueError):
        return jsonify(error="invalid_value"), 422
    # A percentage over 100 would price the course below zero; discount_for() floors the
    # result anyway, but storing it would mean the admin list shows a number that lies.
    if value <= 0 or (kind == "percent" and value > 100):
        return jsonify(error="invalid_value"), 422

    try:
        row = PromoCode(
            code=code, kind=kind, value=value,
            partner=(d.get("partner") or "").strip()[:160] or None,
            note=(d.get("note") or "").strip()[:300] or None,
            is_active=bool(d.get("is_active", True)),
            starts_at=_promo_dt(d.get("starts_at")),
            expires_at=_promo_dt(d.get("expires_at")),
            max_uses=int(d["max_uses"]) if str(d.get("max_uses") or "").strip() else None,
            per_user_limit=int(d.get("per_user_limit") or 1),
        )
    except ValueError:
        return jsonify(error="invalid_date"), 422
    db.session.add(row)
    db.session.commit()
    return jsonify(code=row.to_dict(uses=0)), 201


@bp.patch("/promo-codes/<int:pid>")
@require_role("admin")
def promo_update(pid):
    row = db.session.get(PromoCode, pid)
    if not row:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    # The code string itself is not editable. Partners have already handed it out, and
    # renaming it would silently break every link and poster carrying the old one.
    if "is_active" in d:
        row.is_active = bool(d["is_active"])
    if "value" in d:
        try:
            value = float(d["value"])
        except (TypeError, ValueError):
            return jsonify(error="invalid_value"), 422
        if value <= 0 or (row.kind == "percent" and value > 100):
            return jsonify(error="invalid_value"), 422
        row.value = value
    for field in ("partner", "note"):
        if field in d:
            setattr(row, field, (d.get(field) or "").strip() or None)
    try:
        if "starts_at" in d:
            row.starts_at = _promo_dt(d.get("starts_at"))
        if "expires_at" in d:
            row.expires_at = _promo_dt(d.get("expires_at"))
    except ValueError:
        return jsonify(error="invalid_date"), 422
    if "max_uses" in d:
        row.max_uses = int(d["max_uses"]) if str(d.get("max_uses") or "").strip() else None
    if "per_user_limit" in d:
        row.per_user_limit = int(d.get("per_user_limit") or 1)
    db.session.commit()
    return jsonify(code=row.to_dict(uses=promo_service.uses(row)))


@bp.delete("/promo-codes/<int:pid>")
@require_role("admin")
def promo_delete(pid):
    row = db.session.get(PromoCode, pid)
    if not row:
        return jsonify(error="not_found"), 404
    # A code that has been used is part of the payment record. Deactivating keeps the
    # history intact and stops it working just as well as deleting would.
    if promo_service.uses(row):
        row.is_active = False
        db.session.commit()
        return jsonify(code=row.to_dict(uses=promo_service.uses(row)), deactivated=True)
    db.session.delete(row)
    db.session.commit()
    return jsonify(deleted=pid)


# ------------------------------ pinned library videos ------------------------------
# Which videos lead the public library and the home page strip. One call sets the whole
# order: a list of ids, first is first. Anything not in the list is unpinned and falls back
# to newest first. Setting the list whole rather than moving videos one at a time means
# there is never a half-applied order with two videos claiming the same place.

MAX_PINNED = 12


def _pinned_dict(lesson):
    return {
        "id": lesson.id,
        "title": lesson.title,
        "title_en": lesson.title_en,
        "library_rank": lesson.library_rank,
        "status": lesson.status,
        "category_id": lesson.category_id,
        "access_type": lesson.access_type,
    }


@bp.get("/videos/pinned")
@require_role("admin")
def pinned_videos_get():
    rows = (Lesson.query.filter(Lesson.library_rank.isnot(None))
            .order_by(Lesson.library_rank.asc(), Lesson.id.asc()).all())
    return jsonify(videos=[_pinned_dict(l) for l in rows], max=MAX_PINNED)


@bp.put("/videos/pinned")
@require_role("admin")
def pinned_videos_set():
    ids = (request.get_json() or {}).get("video_ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return jsonify(error="invalid_video_ids"), 422
    if len(ids) != len(set(ids)):
        return jsonify(error="duplicate_video_ids"), 422
    # A shelf where a dozen videos are all "pinned" has no pinned videos: the point is that
    # a few stand out.
    if len(ids) > MAX_PINNED:
        return jsonify(error="too_many_pinned", max=MAX_PINNED), 422

    found = {l.id: l for l in Lesson.query.filter(Lesson.id.in_(ids)).all()} if ids else {}
    missing = [i for i in ids if i not in found]
    if missing:
        return jsonify(error="unknown_video_ids", ids=missing), 422

    # Cleared through the loaded rows, not a bulk UPDATE. A bulk UPDATE left the rows already
    # in the session holding their old ranks, so a video that kept its place was "set" to
    # the rank it seemed to have, which reads as no change and is never written: adding a
    # fifth to four saved videos wiped the four. Here the session sees every change and
    # writes only the net difference.
    for lesson in Lesson.query.filter(Lesson.library_rank.isnot(None)).all():
        lesson.library_rank = None
    for rank, vid in enumerate(ids, start=1):
        found[vid].library_rank = rank
    db.session.commit()
    rows = (Lesson.query.filter(Lesson.library_rank.isnot(None))
            .order_by(Lesson.library_rank.asc()).all())
    return jsonify(videos=[_pinned_dict(l) for l in rows], max=MAX_PINNED)
