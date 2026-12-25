"""Instructor portal API. Every route is scoped to the logged-in instructor.
Foreign resources return 404 (not 403) to avoid existence disclosure (plan §9)."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity

from ...extensions import db
from ...models import User, Course, CourseModule, CourseVideo, Lesson, Enrollment, InstapayPayment
from ...security import require_role
from ...services import exam_authoring
from ...services.catalog_access import (
    CatalogValidationError, validate_catalog_item, validate_course_bundle_compatibility,
)
from ...utils import slugify

bp = Blueprint("instructor", __name__)


def _uid():
    return int(get_jwt_identity())


def _own_course(cid):
    """Course owned by the current instructor, else None (caller returns 404)."""
    c = db.session.get(Course, cid)
    return c if c and c.instructor_id == _uid() else None


def _own_module(mid):
    m = db.session.get(CourseModule, mid)
    return m if m and _own_course(m.course_id) else None


def _own_lesson(lid):
    l = db.session.get(Lesson, lid)
    if not l:
        return None
    if l.module_id and _own_module(l.module_id):
        return l
    if l.course_id and _own_course(l.course_id):
        return l
    assigned = CourseVideo.query.join(Course).filter(
        CourseVideo.video_id == l.id, Course.instructor_id == _uid(),
    ).first()
    return l if assigned else None


def _me():
    return db.session.get(User, _uid())


def _course_video_members(course, module_ids=None):
    """Videos whose membership would be changed by deleting this teaching parent."""
    module_ids = module_ids if module_ids is not None else [module.id for module in course.modules]
    videos = {row.video_id: row.video for row in course.video_assignments}
    for video in Lesson.query.filter_by(course_id=course.id).all():
        videos[video.id] = video
    if module_ids:
        for video in Lesson.query.filter(Lesson.module_id.in_(module_ids)).all():
            videos[video.id] = video
    return list(videos.values())


def _detach_course_video_memberships(course, videos, module_ids):
    """Remove one course's ownership links without deleting canonical Lesson rows."""
    video_ids = {video.id for video in videos}
    assignments = [
        row for row in course.video_assignments
        if row.video_id in video_ids
    ]
    for row in assignments:
        course.video_assignments.remove(row)
    for video in videos:
        if video.course_id == course.id:
            video.course_id = None
        if video.module_id in module_ids:
            video.module_id = None
    db.session.flush()
    return len(assignments)


def _video_delete_forbidden(videos):
    return bool(videos) and not _me().can_delete_video


# ------------------------------ dashboard ------------------------------

@bp.get("/stats")
@require_role("instructor")
def stats():
    my_course_ids = [c.id for c in Course.query.filter_by(instructor_id=_uid()).all()]
    students = (
        db.session.query(Enrollment.user_id)
        .filter(Enrollment.course_id.in_(my_course_ids or [0]), Enrollment.status == "active")
        .distinct().count()
    )
    paid = InstapayPayment.query.filter(
        InstapayPayment.course_id.in_(my_course_ids or [0]), InstapayPayment.status == "approved"
    ).all()
    revenue = sum(float(p.transfer_amount or 0) for p in paid)
    return jsonify(
        courses=len(my_course_ids),
        published=Course.query.filter_by(instructor_id=_uid(), status="published").count(),
        students=students,
        revenue=revenue,
    )


# ------------------------------ courses ------------------------------

@bp.get("/courses")
@require_role("instructor")
def courses_list():
    rows = Course.query.filter_by(instructor_id=_uid()).order_by(Course.created_at.desc()).all()
    return jsonify(courses=[c.to_dict() for c in rows])


@bp.get("/courses/<int:cid>")
@require_role("instructor")
def course_get(cid):
    c = _own_course(cid)
    if not c:
        return jsonify(error="not_found"), 404
    return jsonify(course=c.to_dict(with_content=True))


@bp.post("/courses")
@require_role("instructor")
def course_create():
    d = request.get_json() or {}
    if not d.get("title"):
        return jsonify(error="title_required"), 422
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
        slug=slugify(d.get("slug") or d["title"], lambda s: Course.query.filter_by(slug=s).first() is not None),
        description=d.get("description", ""),
        image=d.get("image"),
        price=catalog["price"], price_usd=catalog["price_usd"],
        currency=catalog["currency"],
        instructor_id=_uid(),  # forced to self — cannot create for another instructor
        category_id=catalog["category_id"],
        duration_minutes=d.get("duration_minutes"),
        access_days=catalog["access_days"],
        access_type=catalog["access_type"],
        status=catalog["status"],
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(course=c.to_dict()), 201


@bp.patch("/courses/<int:cid>")
@require_role("instructor")
def course_update(cid):
    c = _own_course(cid)
    if not c:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    if "status" in d and d["status"] not in ("draft", "published", "unpublished"):
        return jsonify(error="bad_status"), 422
    try:
        catalog = validate_catalog_item({
            key: d[key] for key in ("status", "access_type", "price", "price_usd", "currency", "category_id", "access_days") if key in d
        }, current=c)
        validate_course_bundle_compatibility(c, catalog["access_type"])
    except CatalogValidationError as exc:
        return jsonify(error="catalog_validation_failed", errors=list(exc.errors)), 422
    for f in ("title", "description", "image", "price", "price_usd", "currency", "category_id", "duration_minutes", "access_days", "access_type", "status"):
        if f in d or f in ("price", "price_usd", "currency", "category_id", "access_days", "access_type", "status"):
            setattr(c, f, catalog[f] if f in catalog else d[f])  # instructor_id intentionally not settable
    db.session.commit()
    return jsonify(course=c.to_dict())


@bp.delete("/courses/<int:cid>")
@require_role("instructor")
def course_delete(cid):
    c = _own_course(cid)
    if not c:
        return jsonify(error="not_found"), 404
    module_ids = [module.id for module in c.modules]
    videos = _course_video_members(c, module_ids)
    if _video_delete_forbidden(videos):
        return jsonify(error="video_delete_forbidden"), 403
    _detach_course_video_memberships(c, videos, module_ids)
    for module in c.modules:
        db.session.expire(module, ["lessons"])
    db.session.delete(c)
    db.session.commit()
    return jsonify(deleted=cid)


# ------------------------------ modules / lessons ------------------------------

@bp.post("/courses/<int:cid>/modules")
@require_role("instructor")
def module_create(cid):
    if not _own_course(cid):
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    m = CourseModule(course_id=cid, title=d.get("title", "وحدة"), position=d.get("position", 0))
    db.session.add(m)
    db.session.commit()
    return jsonify(module=m.to_dict()), 201


@bp.patch("/modules/<int:mid>")
@require_role("instructor")
def module_update(mid):
    m = _own_module(mid)
    if not m:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    for f in ("title", "position"):
        if f in d:
            setattr(m, f, d[f])
    db.session.commit()
    return jsonify(module=m.to_dict())


@bp.delete("/modules/<int:mid>")
@require_role("instructor")
def module_delete(mid):
    m = _own_module(mid)
    if not m:
        return jsonify(error="not_found"), 404
    videos = list(m.lessons)
    if _video_delete_forbidden(videos):
        return jsonify(error="video_delete_forbidden"), 403
    _detach_course_video_memberships(m.course, videos, [m.id])
    db.session.expire(m, ["lessons"])
    db.session.delete(m)
    db.session.commit()
    return jsonify(deleted=mid)


@bp.post("/modules/<int:mid>/lessons")
@require_role("instructor")
def lesson_create(mid):
    module = _own_module(mid)
    if not module:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    provider_id = d.get("vdocipher_video_id") or None
    if not _me().can_add_video:
        return jsonify(error="video_add_forbidden"), 403
    if provider_id and Lesson.query.filter_by(vdocipher_video_id=provider_id).first():
        return jsonify(error="duplicate_video"), 409
    l = Lesson(course_id=None, module_id=None, title=d.get("title", "درس"), position=d.get("position", 0),
               duration_minutes=d.get("duration_minutes"), vdocipher_video_id=provider_id,
               is_protected=d.get("is_protected", True))
    db.session.add(l)
    db.session.flush()
    last = CourseVideo.query.filter_by(course_id=module.course_id).order_by(CourseVideo.position.desc()).first()
    db.session.add(CourseVideo(
        course_id=module.course_id, video_id=l.id, position=(last.position + 1 if last else 0),
    ))
    db.session.commit()
    return jsonify(lesson=l.to_dict()), 201


@bp.patch("/lessons/<int:lid>")
@require_role("instructor")
def lesson_update(lid):
    l = _own_lesson(lid)
    if not l:
        return jsonify(error="not_found"), 404
    d = request.get_json() or {}
    mutable_fields = {"title", "position", "duration_minutes", "is_protected", "vdocipher_video_id"}
    assignments = list(l.course_assignments)
    if assignments and mutable_fields.intersection(d):
        me = _me()
        if any(row.course.instructor_id != _uid() for row in assignments):
            return jsonify(error="shared_video_admin_required"), 403
        if not me.can_edit_video:
            return jsonify(error="video_edit_forbidden"), 403
    elif "vdocipher_video_id" in d:
        me = _me()
        new_val = d["vdocipher_video_id"]
        if l.vdocipher_video_id and not new_val and not me.can_delete_video:
            return jsonify(error="video_delete_forbidden"), 403
        if l.vdocipher_video_id and new_val != l.vdocipher_video_id and not me.can_edit_video:
            return jsonify(error="video_edit_forbidden"), 403
        if not l.vdocipher_video_id and new_val and not me.can_add_video:
            return jsonify(error="video_add_forbidden"), 403
    if "vdocipher_video_id" in d:
        new_val = d["vdocipher_video_id"] or None
        duplicate = Lesson.query.filter(
            Lesson.vdocipher_video_id == new_val, Lesson.id != l.id,
        ).first() if new_val else None
        if duplicate:
            return jsonify(error="duplicate_video"), 409
        l.vdocipher_video_id = new_val
    for f in ("title", "position", "duration_minutes", "is_protected"):
        if f in d:
            setattr(l, f, d[f])
    db.session.commit()
    return jsonify(lesson=l.to_dict())


@bp.delete("/lessons/<int:lid>")
@require_role("instructor")
def lesson_delete(lid):
    l = _own_lesson(lid)
    if not l:
        return jsonify(error="not_found"), 404
    if not _me().can_delete_video:
        return jsonify(error="video_delete_forbidden"), 403
    owned_course_ids = {
        course_id for (course_id,) in db.session.query(Course.id).filter_by(instructor_id=_uid()).all()
    }
    owned_assignments = [
        row for row in l.course_assignments if row.course_id in owned_course_ids
    ]
    for row in owned_assignments:
        db.session.delete(row)
    if l.course_id in owned_course_ids:
        l.course_id = None
    if l.module_id:
        module_course_id = db.session.query(CourseModule.course_id).filter_by(id=l.module_id).scalar()
        if module_course_id in owned_course_ids:
            l.module_id = None
    db.session.commit()
    return jsonify(deleted=lid, removed_assignments=len(owned_assignments), video_preserved=True)


# ------------------------------ students / revenue ------------------------------

# ------------------------------ course exam ------------------------------
# Same service as the admin portal, so a question written here is validated identically.
# Ownership is the only difference: an instructor may only touch their own course's exam.

def _own_exam_question(qid):
    from ...models import ExamQuestion

    question = db.session.get(ExamQuestion, qid)
    if not question or not question.exam:
        return None
    return question if _own_course(question.exam.course_id) else None


@bp.get("/courses/<int:cid>/exam")
@require_role("instructor")
def exam_get(cid):
    from ...models import CourseExam

    if not _own_course(cid):
        return jsonify(error="not_found"), 404
    exam = CourseExam.query.filter_by(course_id=cid).first()
    return jsonify(exam=exam.to_dict(with_answers=True) if exam else None)


@bp.put("/courses/<int:cid>/exam")
@require_role("instructor")
def exam_upsert(cid):
    if not _own_course(cid):
        return jsonify(error="not_found"), 404
    exam = exam_authoring.get_or_create(cid)
    try:
        exam_authoring.update_exam(exam, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return jsonify(error=exc.code), 422
    db.session.commit()
    return jsonify(exam=exam.to_dict(with_answers=True))


@bp.post("/courses/<int:cid>/exam/questions")
@require_role("instructor")
def exam_question_create(cid):
    if not _own_course(cid):
        return jsonify(error="not_found"), 404
    exam = exam_authoring.get_or_create(cid)
    try:
        question = exam_authoring.create_question(exam, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return jsonify(error=exc.code), 422
    db.session.commit()
    return jsonify(question=question.to_dict(with_answers=True)), 201


@bp.patch("/exam-questions/<int:qid>")
@require_role("instructor")
def exam_question_update(qid):
    question = _own_exam_question(qid)
    if not question:
        return jsonify(error="not_found"), 404
    try:
        exam_authoring.update_question(question, request.get_json() or {})
    except exam_authoring.ExamValidationError as exc:
        db.session.rollback()
        return jsonify(error=exc.code), 422
    db.session.commit()
    return jsonify(question=question.to_dict(with_answers=True))


@bp.delete("/exam-questions/<int:qid>")
@require_role("instructor")
def exam_question_delete(qid):
    question = _own_exam_question(qid)
    if not question:
        return jsonify(error="not_found"), 404
    exam = exam_authoring.delete_question(question)
    db.session.commit()
    return jsonify(deleted=qid, exam=exam.to_dict(with_answers=True) if exam else None)


@bp.get("/students")
@require_role("instructor")
def students():
    my_course_ids = [c.id for c in Course.query.filter_by(instructor_id=_uid()).all()]
    rows = (
        db.session.query(User, Course.title)
        .join(Enrollment, Enrollment.user_id == User.id)
        .join(Course, Course.id == Enrollment.course_id)
        .filter(Enrollment.course_id.in_(my_course_ids or [0]), Enrollment.status == "active")
        .all()
    )
    return jsonify(students=[{"id": u.id, "name": u.name, "email": u.email, "course": title} for u, title in rows])


@bp.get("/payments")
@require_role("instructor")
def payments():
    my_course_ids = [c.id for c in Course.query.filter_by(instructor_id=_uid()).all()]
    rows = InstapayPayment.query.filter(
        InstapayPayment.course_id.in_(my_course_ids or [0]), InstapayPayment.status == "approved"
    ).order_by(InstapayPayment.reviewed_at.desc()).all()
    return jsonify(payments=[p.to_dict() for p in rows],
                   total=sum(float(p.transfer_amount or 0) for p in rows))


@bp.get("/permissions")
@require_role("instructor")
def my_permissions():
    me = _me()
    return jsonify(can_add_video=me.can_add_video, can_edit_video=me.can_edit_video,
                   can_delete_video=me.can_delete_video)
