from decimal import Decimal, InvalidOperation


ACCESS_TYPES = ("free", "vet_free", "baytarian", "general")


def parse_access_types(raw):
    """`?access_type=free` or `?access_type=free,vet_free` -> the known types in it, in
    order, or an empty list (no filter). Unknown values are dropped rather than
    matching nothing, which is how a single unknown value behaved before."""
    if not raw:
        return []
    return [t for t in dict.fromkeys(p.strip() for p in raw.split(",")) if t in ACCESS_TYPES]
FREE_ACCESS = {"free", "vet_free"}
PAID_ACCESS = {"baytarian", "general"}
SUPPORTED_CURRENCIES = {"EGP"}
CATALOG_STATUSES = ("draft", "published", "unpublished")
PUBLISHED_STATUS = "published"
ACCESS_AUDIENCES = {
    "free": {"veterinarian", "non_veterinarian"},
    "vet_free": {"veterinarian"},
    "baytarian": {"veterinarian"},
    "general": {"non_veterinarian"},
}


class CatalogValidationError(ValueError):
    def __init__(self, errors):
        self.errors = tuple(errors)
        super().__init__(", ".join(self.errors))


def access_is_paid(access_type):
    return access_type in PAID_ACCESS


def capture_protected(video):
    """Does this video enforce the screen-capture rule (macOS Safari only)?

    Paid videos always do. Free ones only when an admin ticks `is_protected`,
    so free content plays in any browser by default.
    """
    if access_is_paid(getattr(video, "access_type", None)):
        return True
    return bool(getattr(video, "is_protected", False))


def audience_error(user, access_type):
    if getattr(user, "role", None) == "admin":
        return None

    # Students and licensed doctors are both verified veterinarians and reach the same
    # content; `is_vet_student` records which kind, and gates nothing.
    is_vet = bool(getattr(user, "is_baytarian", False))
    if access_type in {"vet_free", "baytarian"} and not is_vet:
        return "needs_baytarian"
    if access_type == "general" and is_vet:
        return "non_veterinarians_only"
    return None


def validate_catalog_item(data, current=None, require_category=True):
    """Validate and normalize the shared commerce fields for a course or video."""
    current = current or {}
    if not isinstance(current, dict):
        current = {
            key: getattr(current, key, None)
            for key in ("access_type", "currency", "price", "price_usd", "access_days", "status", "category_id")
        }
    normalized = dict(current)
    normalized.update(data)

    errors = []
    access_type = normalized.get("access_type", "general")
    if access_type not in ACCESS_TYPES:
        errors.append("invalid_access_type")

    currency = normalized.get("currency", "EGP")
    if currency not in SUPPORTED_CURRENCIES:
        errors.append("invalid_currency")

    price = normalized.get("price", 0)
    try:
        price = Decimal(str(price))
    except (InvalidOperation, TypeError, ValueError):
        errors.append("positive_price_required")
    else:
        if access_type in FREE_ACCESS:
            price = Decimal("0")
        elif access_type in PAID_ACCESS and price <= 0:
            errors.append("positive_price_required")

    # The dollar price outside Egypt. Optional: blank means the pound price everywhere.
    price_usd = normalized.get("price_usd")
    if price_usd in (None, "") or access_type in FREE_ACCESS:
        price_usd = None
    else:
        try:
            price_usd = Decimal(str(price_usd))
        except (InvalidOperation, TypeError, ValueError):
            errors.append("invalid_price_usd")
        else:
            if not price_usd.is_finite() or not Decimal("1") <= price_usd <= Decimal("10000"):
                errors.append("invalid_price_usd")

    access_days = normalized.get("access_days")
    if access_days is not None and (isinstance(access_days, bool) or not isinstance(access_days, int) or access_days <= 0):
        errors.append("positive_access_days_required")

    status = normalized.get("status", "draft")
    if status not in CATALOG_STATUSES:
        errors.append("invalid_status")
    # A course always belongs to a section. A video need not: the platform's own promo and
    # how-to clips belong to no specialty, and forcing one put them in front of the wrong
    # audience (the client's were filed under ruminant surgery).
    if require_category and status == PUBLISHED_STATUS and not normalized.get("category_id"):
        errors.append("category_required")

    if errors:
        raise CatalogValidationError(errors)

    # "No section" arrives as 0 from a <select> whose empty option went through Number(),
    # and as "" from a form post. Both mean the same thing as absent, and treating them
    # as a section id is what made every uncategorised upload fail with invalid_category.
    normalized["category_id"] = normalized.get("category_id") or None
    normalized["access_type"] = access_type
    normalized["currency"] = currency
    normalized["price"] = price
    normalized["price_usd"] = price_usd
    normalized["access_days"] = access_days
    normalized["status"] = status
    return normalized


def video_is_standalone(video):
    """Whether a canonical video has no current or legacy course membership."""
    return not video.course_id and not video.module_id and not video.course_assignments


def validate_bundle_compatibility(
    access_type, courses, videos, *, course_access=None, video_access_types=None,
    video_standalone=None,
):
    """Validate package contents, optionally against prospective child state."""
    course_access = course_access or {}
    video_access_types = video_access_types or {}
    video_standalone = video_standalone or {}

    if any(not video_standalone.get(video.id, video_is_standalone(video)) for video in videos):
        raise CatalogValidationError(["video_not_standalone"])

    package_audience = ACCESS_AUDIENCES[access_type]
    errors = []
    if any(
        not package_audience <= ACCESS_AUDIENCES[course_access.get(course.id, course.access_type)]
        for course in courses
    ):
        errors.append("incompatible_course_audience")
    if any(
        not package_audience <= ACCESS_AUDIENCES[video_access_types.get(video.id, video.access_type)]
        for video in videos
    ):
        errors.append("incompatible_video_audience")
    if errors:
        raise CatalogValidationError(errors)


def validate_course_bundle_compatibility(course, access_type):
    """Reject a prospective course audience that breaks a containing package."""
    from ..models.catalog import Bundle, Course

    bundles = Bundle.query.filter(Bundle.courses.any(Course.id == course.id)).all()
    for bundle in bundles:
        validate_bundle_compatibility(
            bundle.access_type, bundle.courses, bundle.videos,
            course_access={course.id: access_type},
        )


def validate_video_bundle_compatibility(video, *, access_type=None, standalone=None):
    """Reject prospective video criteria/assignment state that breaks a package."""
    from ..models.catalog import Bundle, Lesson

    bundles = Bundle.query.filter(Bundle.videos.any(Lesson.id == video.id)).all()
    for bundle in bundles:
        validate_bundle_compatibility(
            bundle.access_type, bundle.courses, bundle.videos,
            video_access_types={video.id: access_type or video.access_type},
            video_standalone={video.id: video_is_standalone(video) if standalone is None else standalone},
        )


def video_access(user, video):
    """Return whether a user may play a video without exposing provider credentials."""
    if getattr(user, "role", None) == "admin":
        return True, None

    user_id = getattr(user, "id", None)
    assignments = getattr(video, "course_assignments", ())
    course_ids = [assignment.course_id for assignment in assignments]
    if video.course_id:
        course_ids.append(video.course_id)
    if video.module_id:
        course_id = video.resolve_course_id()
        if course_id:
            course_ids.append(course_id)
    course_ids = set(course_ids)
    if user_id and course_ids:
        from ..models.catalog import Course

        assigned_course = Course.query.filter(
            Course.id.in_(course_ids), Course.instructor_id == user_id
        ).first()
        if assigned_course:
            return True, None

    from ..models.learning import Enrollment, VideoEntitlement

    entitlement = VideoEntitlement.query.filter_by(
        user_id=user_id, video_id=video.id, status="active"
    ).first()
    if entitlement and entitlement.has_access():
        return True, None
    expired_entitlement = bool(entitlement and entitlement.is_expired())

    # A course with no fee is watched, not joined: there is no enrollment to look for,
    # so belonging to one is enough on its own. The audience rule still applies —
    # vet_free costs nothing but is still for verified vets only, and that holds for the
    # video as much as for the course: a lecture marked for verified vets stays theirs
    # inside a course that is free for everyone.
    vets_only = audience_error(user, video.access_type) == "needs_baytarian"
    if course_ids and not vets_only:
        from ..models.catalog import Course as _Course

        free_courses = _Course.query.filter(
            _Course.id.in_(course_ids), _Course.access_type.in_(FREE_ACCESS),
        ).all()
        if any(audience_error(user, c.access_type) is None for c in free_courses):
            return True, None

    expired_course_access = False
    if course_ids:
        enrollments = Enrollment.query.filter(
            Enrollment.user_id == user_id,
            Enrollment.course_id.in_(course_ids),
            Enrollment.status == "active",
        ).all()
        eligible = [
            enrollment for enrollment in enrollments
            # Someone who bought a general course and was verified as a vet afterwards still
            # owns it; the audience of that tier decides who may buy, not who may keep.
            if enrollment.course.access_type == "general"
            or audience_error(user, enrollment.course.access_type) is None
        ]
        if any(enrollment.has_access() for enrollment in eligible):
            return True, None
        expired_course_access = any(enrollment.is_expired() for enrollment in eligible)

    reason = audience_error(user, video.access_type)
    if reason:
        return False, reason
    if video.access_type in FREE_ACCESS:
        return True, None
    if expired_entitlement or expired_course_access:
        return False, "access_expired"

    return False, "not_entitled"
