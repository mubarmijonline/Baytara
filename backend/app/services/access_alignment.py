"""Who may watch a course, and who may watch each lecture in it, kept in step.

The two are set in two places. The client closed four lectures to verified vets while their
course stayed free for everyone, and the lectures stayed open (2027-01-01). Playback now goes by
the stricter of the two (catalog_access.video_access); this is the other half: saying when they
differ, and setting both at once.

A paid lecture is never made free from here. It may be sold in another course, and a free course
plays it to its own audience without that.
"""
from .catalog_access import (
    FREE_ACCESS, CatalogValidationError, access_is_paid, validate_catalog_item,
    validate_course_bundle_compatibility, validate_video_bundle_compatibility,
)


def _why_not(lecture, access_type):
    """Why this lecture cannot take the setting, or None."""
    if access_is_paid(access_type) and lecture.source == "local":
        return "paid_requires_vdocipher"   # no DRM on our own server
    try:
        validate_video_bundle_compatibility(lecture, access_type=access_type)
    except CatalogValidationError:
        return "bundle"
    return None


def differing(course, access_type):
    """The course's lectures that would not match `access_type`, in order."""
    rows = []
    for row in sorted(course.video_assignments, key=lambda r: r.position or 0):
        lecture = row.video
        if lecture.access_type == access_type:
            continue
        if access_type in FREE_ACCESS and access_is_paid(lecture.access_type):
            continue
        rows.append({
            "id": lecture.id, "title": lecture.title, "title_en": lecture.title_en,
            "access_type": lecture.access_type, "blocked": _why_not(lecture, access_type),
            "other_courses": [a.course.title for a in lecture.course_assignments if a.course_id != course.id],
        })
    return rows


def set_lecture(lecture, access_type, course):
    """One lecture's setting, priced from its course so nobody has to type a price for it."""
    reason = _why_not(lecture, access_type)
    if reason:
        raise CatalogValidationError([reason])
    was_paid = access_is_paid(lecture.access_type)
    fields = validate_catalog_item(
        {"access_type": access_type, "price": course.price, "price_usd": course.price_usd},
        current=lecture, require_category=False,
    )
    for name in ("access_type", "price", "price_usd"):
        setattr(lecture, name, fields[name])
    if was_paid and access_type in FREE_ACCESS:
        # A preview has to play in whatever browser the visitor has.
        lecture.is_protected = False


def align(course, access_type):
    """The course and every lecture that can follow it. Returns (changed, left) ids."""
    fields = validate_catalog_item({"access_type": access_type}, current=course)
    validate_course_bundle_compatibility(course, access_type)
    for name in ("access_type", "price", "price_usd"):
        setattr(course, name, fields[name])
    by_id = {row.video_id: row.video for row in course.video_assignments}
    changed, left = [], []
    for item in differing(course, access_type):
        if item["blocked"]:
            left.append(item["id"])
            continue
        set_lecture(by_id[item["id"]], access_type, course)
        changed.append(item["id"])
    return changed, left
