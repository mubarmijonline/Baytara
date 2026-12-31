"""A lecture that was watched counts as finished, wherever it was watched.

Finishing used to be something the client had to say (POST /progress, completed=true). The
website said it; the app never did, so a course studied on a phone stayed at 0%, its exam
never opened and its certificate was never issued (found 2026-12-28: 23 lectures watched in
the app by five students, none counted). The server already measures what was watched, from
the playback events both clients send, so it decides here.

Watched means: the viewer has been to within the last tenth of the video, and the seconds
covered over all their sessions add up to nine tenths of it. Over all sessions, because a
lecture is often seen in two sittings and each session starts its own count.
"""
from datetime import datetime, timezone

from sqlalchemy import func

from ..extensions import db
from ..models import Course, CourseVideo, Enrollment, LessonProgress, VideoPlaybackSession
from ..models.learning import (
    issue_certificate_if_earned, issue_completion_certificate_if_earned, issue_free_certificate,
)
from .catalog_access import access_is_paid

WATCHED_SHARE = 0.9


def _watched(user_id, lesson_id):
    """(covered seconds in all, whether that is the whole lecture)."""
    covered, furthest, duration = db.session.query(
        func.coalesce(func.sum(VideoPlaybackSession.covered_seconds), 0),
        func.coalesce(func.max(VideoPlaybackSession.max_position_seconds), 0),
        func.coalesce(func.max(VideoPlaybackSession.duration_seconds), 0),
    ).filter(VideoPlaybackSession.user_id == user_id,
             VideoPlaybackSession.video_id == lesson_id,
             VideoPlaybackSession.first_played_at.isnot(None)).one()
    whole = bool(duration) and covered >= duration * WATCHED_SHARE and furthest >= duration * WATCHED_SHARE
    return min(int(covered), int(duration)), whole


def free_course_progress(user_id, course):
    """(finished lecture ids, how many lectures there are) in a course with no enrollment."""
    ids = [v.id for v in course.content_videos()]
    return [i for i in ids if _watched(user_id, i)[1]], len(ids)


def certify_free_courses(user_id, lesson_id):
    """The certificate of any free course this lecture completes. The caller commits."""
    db.session.flush()
    if not _watched(user_id, lesson_id)[1]:
        return []
    found = []
    for course in (Course.query.join(CourseVideo, CourseVideo.course_id == Course.id)
                   .filter(CourseVideo.video_id == lesson_id, Course.status == "published",
                           Course.has_certificate.is_(True)).distinct()):
        if access_is_paid(course.access_type):
            continue
        done, total = free_course_progress(user_id, course)
        if total and len(done) == total:
            certificate = issue_free_certificate(user_id, course)
            if certificate:
                found.append(certificate)
    return found


def complete_if_watched(user_id, lesson_id):
    """Mark the lecture finished in every course the learner takes it in, once it has been
    watched, and issue whatever that earns. Returns the enrollments changed. The caller
    commits. Never un-finishes a lecture, and does nothing for an expired course."""
    enrollments = [e for e in Enrollment.query.join(
        CourseVideo, CourseVideo.course_id == Enrollment.course_id,
    ).filter(Enrollment.user_id == user_id, Enrollment.status == "active",
             CourseVideo.video_id == lesson_id).distinct().all() if not e.is_expired()]
    if not enrollments:
        return []
    db.session.flush()
    covered, whole = _watched(user_id, lesson_id)
    if not whole:
        return []
    changed = []
    for enrollment in enrollments:
        progress = LessonProgress.query.filter_by(enrollment_id=enrollment.id, lesson_id=lesson_id).first()
        if progress is None:
            progress = LessonProgress(lesson_id=lesson_id, watched_seconds=0)
            enrollment.progress.append(progress)
        progress.watched_seconds = max(progress.watched_seconds or 0, covered)
        if progress.completed_at is not None:
            continue
        progress.completed_at = datetime.now(timezone.utc)
        db.session.flush()
        issue_certificate_if_earned(enrollment)
        issue_completion_certificate_if_earned(enrollment)
        changed.append(enrollment)
    return changed


def backfill():
    """Count what was already watched before the server did this. Safe to run again."""
    pairs = db.session.query(VideoPlaybackSession.user_id, VideoPlaybackSession.video_id).filter(
        VideoPlaybackSession.user_id.isnot(None), VideoPlaybackSession.video_id.isnot(None),
        VideoPlaybackSession.first_played_at.isnot(None)).distinct().all()
    for user_id, lesson_id in pairs:
        certify_free_courses(user_id, lesson_id)
    return sum(len(complete_if_watched(user_id, lesson_id)) for user_id, lesson_id in pairs)
