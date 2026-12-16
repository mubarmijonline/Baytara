"""The catalogue as the iPhone app may show it: free content, plus what the viewer owns.

The App Store's reader rule (Guideline 3.1.3(a)) lets an app open video its users bought
elsewhere, as long as the app sells nothing and advertises nothing for sale. So the iOS app
asks with `?reader=1`, and a paid course or video the viewer does not own is left out of
listings, counts and facets, and answers 404 on its own page. It applies to every account
alike. Nothing here grants access: playback still goes through `video_access`.

A query parameter rather than a header because some of these responses are cached at the
edge by URL.
"""
from flask import request

from ..extensions import db
from ..models import Course, CourseVideo, Enrollment, Lesson, VideoEntitlement
from ..models.learning import _now
from .catalog_access import FREE_ACCESS, access_is_paid, video_access


def reader_mode():
    return request.args.get("reader") == "1"


def _live(model):
    return db.and_(
        model.status == "active",
        db.or_(model.expires_at.is_(None), model.expires_at > _now()),
    )


def _owned_courses(user):
    """Ids of courses this user has a live seat in, or teaches."""
    return db.select(Course.id).where(db.or_(
        Course.instructor_id == user.id,
        Course.id.in_(db.select(Enrollment.course_id)
                      .where(Enrollment.user_id == user.id, _live(Enrollment))),
    ))


def visible_courses(user):
    """Filter clause for a Course query."""
    free = Course.access_type.in_(FREE_ACCESS)
    return db.or_(free, Course.id.in_(_owned_courses(user))) if user else free


def visible_videos(user):
    """Filter clause for a Lesson query."""
    free = Lesson.access_type.in_(FREE_ACCESS)
    if not user:
        return free
    owned = _owned_courses(user)
    return db.or_(
        free,
        Lesson.id.in_(db.select(VideoEntitlement.video_id)
                      .where(VideoEntitlement.user_id == user.id, _live(VideoEntitlement))),
        Lesson.course_id.in_(owned),
        Lesson.id.in_(db.select(CourseVideo.video_id).where(CourseVideo.course_id.in_(owned))),
    )


def course_visible(user, course):
    return db.session.query(
        Course.query.filter(Course.id == course.id, visible_courses(user)).exists()
    ).scalar()


def video_visible(user, video):
    return not access_is_paid(video.access_type) or bool(user and video_access(user, video)[0])
