from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt, jwt_required, get_jwt_identity

from ...extensions import db
from ...models.catalog import loc
from ...models import (Category, Lesson, User, UserDevice, VideoPlaybackEvent,
                       VideoPlaybackSession, push_notification)
from ...services.catalog_access import (audience_error, capture_protected, parse_access_types,
                                        video_access)
from ...services.lesson_completion import WATCHED_SHARE, certify_free_courses, complete_if_watched
from ...services import meta_events
from ...services.reader_catalogue import reader_mode, video_visible, visible_videos
from ...services.video_provider import provider, watermark_for, VideoProviderError
from .local_hls import issue_token
from ...services.video_monitoring import (
    PlaybackEventError,
    append_playback_event,
    playback_session_state,
    record_playback_event,
    resolve_course_context,
    start_playback_attempt,
    trusted_request_ip,
)
from ...utils import (app_required, baytara_app, fairplay_enabled, inapp_webview, mac_safari,
                      strict_refuses,
                      mac_without_safari,
                      platform_class, protected_browser, req_lang, strict_browser_policy)

bp = Blueprint("video", __name__)

# Sharing limits. They do not stop a viewer recording their own screen — nothing in a
# browser can — but they stop one account from serving a group, which is how a leak
# actually spreads. Admins are exempt so support can always reproduce a report.
LIVE_STATUSES = ("issued", "playing", "paused")
CONCURRENT_GRACE = timedelta(minutes=2)   # the player heartbeats every 15s
OTP_WINDOW = timedelta(hours=1)
OTP_PER_WINDOW = 40                       # a fresh lesson every 90 seconds, all hour
# Escalation: the activity guard reports capture-shaped behaviour (PrintScreen, DevTools,
# save shortcuts...). A few is a curious learner; a stream of them is someone working at it,
# and playback stops until the window passes.
SUSPICIOUS_WINDOW = timedelta(minutes=15)
SUSPICIOUS_LIMIT = 3


def _whitelist_href():
    """The hostname a browser must be on to use an OTP, from SITE_URL.

    Local development runs the site on localhost, where a hostname rule would refuse
    every play, so nothing is sent there. Production is the only place it applies.
    """
    host = (urlparse(current_app.config.get("SITE_URL") or "").hostname or "").lower()
    if not host or host in ("localhost", "127.0.0.1"):
        return None
    return host


def _current_user():
    ident = get_jwt_identity()
    return db.session.get(User, int(ident)) if ident else None


def _public_video_dict(video, user, lang):
    data = video.to_dict(lang=lang, user=user)
    allowed = video_access(user, video)[0]
    data["requires_auth"] = user is None
    # Kept in the payload for older clients; a phone number no longer gates playback.
    data["requires_phone"] = False
    data["can_play"] = bool(user and allowed)
    # «المحاضرة الأولى» says little by itself. Published courses only: a draft's name is not out.
    course = next((c for c in video.courses if c.status == "published"), None)
    data["course_title"] = loc(course.title, course.title_en, lang) if course else None
    return data


def _resume_position_seconds(user, lesson):
    if not user or not lesson:
        return 0
    session = VideoPlaybackSession.query.filter(
        VideoPlaybackSession.user_id == user.id,
        VideoPlaybackSession.video_id == lesson.id,
        VideoPlaybackSession.current_position_seconds > 0,
        VideoPlaybackSession.status.notin_(["denied", "provider_failed", "completed"]),
    ).order_by(
        VideoPlaybackSession.last_event_at.desc(),
        VideoPlaybackSession.id.desc(),
    ).first()
    if not session or session.completion_percent >= 90:
        return 0
    # The player said it reached the end last time: start again rather than at the end,
    # where it would finish at once and report "ended" again, for ever (app, 2026-12-08).
    last = (VideoPlaybackEvent.query.filter_by(session_id=session.id)
            .order_by(VideoPlaybackEvent.id.desc()).first())
    if last and last.event_type == "ended":
        return 0
    duration = session.duration_seconds or ((lesson.duration_minutes or 0) * 60)
    position = max(0, int(session.current_position_seconds or 0))
    if duration and position >= max(duration - 5, 0):
        return 0
    return position


@bp.get("/videos")
@jwt_required(optional=True)
def videos():
    """Published video catalog, localized and filterable by category/access type."""
    user = _current_user()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 12, type=int), 1), 50)
    query = Lesson.query.filter(
        Lesson.status == "published",
        db.or_(Lesson.vdocipher_video_id.isnot(None),
               db.and_(Lesson.source == "local", Lesson.local_status == "ready")),
    )
    # The iOS app: free videos plus the caller's own. See services/reader_catalogue.py.
    if reader_mode():
        query = query.filter(visible_videos(user))
    # The platform's own promo and how-to clips: published, free to watch, and filed under
    # no specialty. `uncategorized=1` is what the home page strip asks for.
    if request.args.get("uncategorized") == "1":
        # A vets-only lecture may have no specialty either, and has its own section.
        query = query.filter(Lesson.category_id.is_(None), Lesson.access_type != "vet_free")
    # The other half of the shelf: what is filed under a specialty. The home page asks for it
    # so its free lectures never repeat the platform's clips (client, 2026-12-31).
    if request.args.get("categorized") == "1":
        query = query.filter(Lesson.category_id.isnot(None))
    category = request.args.get("category")
    if category:
        query = query.join(Category).filter(Category.slug == category)
    # One type or a comma-separated list: the iOS app asks for `free,vet_free` only.
    access_types = parse_access_types(request.args.get("access_type"))
    if access_types:
        query = query.filter(Lesson.access_type.in_(access_types))
    search = (request.args.get("q") or "").strip()
    if search:
        like = f"%{search}%"
        query = query.filter(db.or_(Lesson.title.ilike(like), Lesson.title_en.ilike(like)))
    # Length bands rather than a free-form range: the library filter offers three
    # buckets, and a minutes-from/to pair would be a wider contract than the UI uses.
    duration = request.args.get("duration")
    if duration == "short":
        query = query.filter(Lesson.duration_minutes < 10)
    elif duration == "medium":
        query = query.filter(Lesson.duration_minutes >= 10, Lesson.duration_minutes <= 30)
    elif duration == "long":
        query = query.filter(Lesson.duration_minutes > 30)

    # Every video is listed to everyone. can_play and lock_reason say whether this viewer
    # may watch it; the playback endpoint is what actually refuses.

    # Pinned videos lead the default order, in the order the admin set, and everything
    # else follows newest first. An explicit sort a visitor picks -- oldest, longest,
    # shortest -- is honoured as asked instead: forcing pinned videos to the top of
    # "longest first" would make the sort they chose look broken.
    order = {
        "oldest": (Lesson.created_at.asc(), Lesson.id.asc()),
        "longest": (Lesson.duration_minutes.desc().nullslast(), Lesson.id.desc()),
        "shortest": (Lesson.duration_minutes.asc().nullslast(), Lesson.id.desc()),
    }.get(request.args.get("sort"),
          (Lesson.library_rank.asc().nullslast(), Lesson.created_at.desc(), Lesson.id.desc()))

    result = db.paginate(
        query.order_by(*order),
        page=page, per_page=per_page, error_out=False,
    )
    lang = req_lang()
    return jsonify(
        videos=[_public_video_dict(video, user, lang) for video in result.items],
        total=result.total,
        page=result.page,
        per_page=result.per_page,
        pages=result.pages,
    )


@bp.get("/videos/<int:video_id>")
@jwt_required(optional=True)
def video_detail(video_id):
    user = _current_user()
    video = db.session.get(Lesson, video_id)
    playable = video and (video.vdocipher_video_id
                          or (video.source == "local" and video.local_status == "ready"))
    if not video or video.status != "published" or not playable:
        return jsonify(error="not_found"), 404
    if reader_mode() and not video_visible(user, video):
        return jsonify(error="not_found"), 404
    return jsonify(video=_public_video_dict(video, user, req_lang()))


@bp.get("/video/progress")
@jwt_required()
def video_progress():
    """{video id: percent}, for the bar on a thumbnail: where this viewer stopped, which is
    where the video will resume, or 100 once it was finished. Videos never really started
    are left out. `/video/my-progress` below is the watch history: ten rows, with titles,
    and how much was covered rather than how far in."""
    rows = (db.session.query(
        VideoPlaybackSession.video_id, VideoPlaybackSession.current_position_seconds,
        VideoPlaybackSession.duration_seconds, VideoPlaybackSession.status)
        .filter(VideoPlaybackSession.user_id == int(get_jwt_identity()),
                VideoPlaybackSession.video_id.isnot(None),
                VideoPlaybackSession.duration_seconds > 0,
                VideoPlaybackSession.current_position_seconds > 0,
                VideoPlaybackSession.status.notin_(["denied", "provider_failed"]))
        .order_by(VideoPlaybackSession.last_event_at.desc(), VideoPlaybackSession.id.desc())
        .limit(2000).all())
    progress = {}
    for video_id, position, duration, status in rows:
        if video_id in progress:
            continue
        # The same "that was the end" as _resume_position_seconds, so the bar is full exactly
        # when the next play starts over.
        finished = status == "completed" or position >= duration - 5
        progress[video_id] = 100 if finished else max(1, min(99, position * 100 // duration))
    return jsonify(progress=progress)


@bp.get("/video/my-progress")
@jwt_required()
def my_video_progress():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    rows = VideoPlaybackSession.query.filter(
        VideoPlaybackSession.user_id == user.id,
        VideoPlaybackSession.video_id.isnot(None),
        VideoPlaybackSession.status.notin_(["denied", "provider_failed"]),
    ).order_by(VideoPlaybackSession.last_event_at.desc(), VideoPlaybackSession.id.desc()).limit(80).all()
    latest = []
    seen = set()
    for session in rows:
        if session.video_id in seen:
            continue
        seen.add(session.video_id)
        video = session.video
        latest.append({
            "id": session.video_id,
            "title": video.to_dict(lang=req_lang(), user=user)["title"] if video else session.video_title,
            "category": video.category.slug if video and video.category else session.category_slug,
            "access_type": session.access_type,
            "status": session.status,
            "completion_percent": session.completion_percent,
            "watched_seconds": session.watched_seconds,
            "duration_seconds": session.duration_seconds,
            "last_event_at": session.last_event_at.isoformat() if session.last_event_at else None,
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        })
        if len(latest) >= 10:
            break
    return jsonify(videos=latest)


def _recommended_browser(ua):
    """A browser this viewer could actually switch to and be allowed, or None if none.

    Naming a browser the policy would then refuse is how a viewer ends up going round in
    circles: without a FairPlay certificate, Safari on a Mac sends them to Chrome, and a
    strict policy refuses Chrome for being software DRM. When nothing on the platform
    passes, the honest answer is to say so rather than to name somewhere else to try.
    """
    if baytara_app(ua):
        return None
    platform = platform_class(ua)
    if platform in ("ios", "android"):
        if app_required(ua):
            return "app"
        # An iPhone refused for want of the Apple certificate, with no iPhone app yet: the
        # one place it can watch is Edge on a computer (client, 2026-12-22).
        return "computer_edge" if platform == "ios" and strict_refuses(ua) else None
    strict = strict_browser_policy()
    if platform == "mac":
        if fairplay_enabled():
            return "safari"
        # Safari cannot play at all; Chrome can, but only where software DRM is accepted.
        return None if strict else "chrome"
    if platform == "windows":
        # Edge is the only Windows browser the strict rule admits -- and that rests on an
        # unverified PlayReady assumption (see protected_browser).
        return "edge" if strict else None
    return None


@bp.get("/video/capabilities")
def capabilities():
    """What this browser would be told if it asked for a protected lesson, before it asks.

    Same rules in the same order as the mint below, so a page can show the guidance
    screen instead of a failed player. It is a preview, not permission: the mint still
    decides, and a spoofed User-Agent gets exactly as far here as it does there.

    `protected` says whether the picture is hardware-DRM on this browser regardless of
    policy; free videos use it to suggest a better browser without refusing anyone.
    """
    ua = request.headers.get("User-Agent") or ""
    blocked = None
    if not baytara_app(ua):
        if app_required(ua):
            blocked = "app_required"
        elif mac_without_safari(ua) and fairplay_enabled():
            blocked = "mac_needs_safari"
        elif mac_safari(ua) and not fairplay_enabled():
            blocked = "mac_needs_chrome"
        elif inapp_webview(ua):
            blocked = "unsupported_browser"
        elif strict_refuses(ua):
            blocked = "browser_not_supported"
    return jsonify(protected=protected_browser(ua), blocked=blocked,
                   platform=platform_class(ua), recommend=_recommended_browser(ua))


@bp.post("/video/playback")
@jwt_required(optional=True)
def playback():
    """Validate enrollment for the lesson's course, then mint a short-lived, watermarked
    VdoCipher OTP. Access is granted here and only here — no public URLs."""
    body = request.get_json(silent=True) or {}
    identity = get_jwt_identity()
    lesson_id = body.get("lesson_id")
    lesson = db.session.get(Lesson, lesson_id) if lesson_id else None
    user = db.session.get(User, int(identity)) if identity else None
    requested_course = resolve_course_context(lesson, body.get("course_id"))
    device_id = request.headers.get("X-Baytara-Device-ID")
    ip_address = trusted_request_ip(request)
    user_agent = request.headers.get("User-Agent")

    def deny(reason, status_code):
        session = start_playback_attempt(
            user, lesson, requested_course, device_id, ip_address, user_agent,
            status="denied", reason=reason,
        )
        db.session.commit()
        return jsonify(error=reason), status_code

    if not user:
        return deny("authentication_required", 401)
    if not user.is_active:
        return deny("account_disabled", 403)

    token_device = get_jwt().get("device_id")
    if not token_device or not device_id:
        return deny("device_required", 403)
    if token_device != device_id:
        return deny("device_mismatch", 403)
    device = UserDevice.query.filter_by(user_id=user.id, device_id=device_id).first()
    if not device:
        return deny("device_not_registered", 403)
    # Machines, not browser rows: several browsers on one laptop are one device, and
    # counting rows here would refuse playback the login had just allowed.
    if len(UserDevice.groups_for(user.id)) > UserDevice.limit_for(user):
        return deny("device_limit_reached", 403)

    if not lesson:
        return deny("lesson_not_found", 404)
    if body.get("course_id") and not requested_course:
        return deny("invalid_course_context", 422)
    if lesson.source == "local":
        if lesson.local_status != "ready":
            return deny("no_video", 409)
    elif not lesson.vdocipher_video_id:
        return deny("no_video", 409)

    privileged = user is not None and user.role == "admin"
    if lesson.status != "published" and not privileged:
        return deny("not_entitled", 403)
    allowed, reason = video_access(user, lesson)
    if not allowed:
        return deny(reason, 403)
    if capture_protected(lesson) and not baytara_app(user_agent):
        # No OTP is minted at all for a client that cannot defend the stream. On a phone
        # that means the app only: a mobile browser hands the audio track to any screen
        # recorder and cannot be told a recording started. On a Mac only Safari + FairPlay
        # blocks recording, and a social in-app webview has no dependable DRM anywhere.
        # A UA can be spoofed, so the dynamic watermark below stays on regardless.
        if app_required(user_agent):
            # Admin chose app-only for phones. Off by default: a mobile browser plays,
            # it just cannot stop a recorder taking the audio.
            return deny("app_required", 403)
        if mac_without_safari(user_agent) and fairplay_enabled():
            return deny("mac_needs_safari", 403)
        if mac_safari(user_agent) and not fairplay_enabled():
            # Without the certificate VdoCipher's own player refuses Safari and tells the
            # viewer to use Chrome. Saying so ourselves beats handing them that message.
            return deny("mac_needs_chrome", 403)
        if inapp_webview(user_agent):
            return deny("unsupported_browser", 403)
        if strict_refuses(user_agent):
            # Strictest web setting: only browsers whose DRM is hardware-enforced. Keeps
            # Windows Chrome/Firefox and Linux out, where a desktop recorder captures
            # picture and sound at full quality.
            return deny("browser_not_supported", 403)

    if not privileged:
        now = datetime.now(timezone.utc)
        # one stream at a time per account (a reload from the same device is not a second stream)
        live = VideoPlaybackSession.query.filter(
            VideoPlaybackSession.user_id == user.id,
            VideoPlaybackSession.status.in_(LIVE_STATUSES),
            VideoPlaybackSession.last_event_at >= now - CONCURRENT_GRACE,
            VideoPlaybackSession.device_id.isnot(None),
            VideoPlaybackSession.device_id != device_id,
        ).first()
        if live:
            return deny("already_playing", 409)
        minted = VideoPlaybackSession.query.filter(
            VideoPlaybackSession.user_id == user.id,
            VideoPlaybackSession.started_at >= now - OTP_WINDOW,
        ).count()
        if minted >= OTP_PER_WINDOW:
            return deny("too_many_requests", 429)

        flagged = (VideoPlaybackEvent.query
                   .join(VideoPlaybackSession, VideoPlaybackEvent.session_id == VideoPlaybackSession.id)
                   .filter(VideoPlaybackSession.user_id == user.id,
                           VideoPlaybackEvent.event_type == "suspicious",
                           VideoPlaybackEvent.created_at >= now - SUSPICIOUS_WINDOW)
                   .count())
        # The store reviewers' account keeps its events on record but is never blocked:
        # a reviewer trying screenshot keys must not see playback refused.
        if flagged >= SUSPICIOUS_LIMIT and not user.is_review_account:
            # tell the admins once per block so a repeat offender is not just a log line
            minutes = int(SUSPICIOUS_WINDOW.total_seconds() // 60)
            for admin in User.query.filter_by(role="admin", is_active=True).all():
                push_notification(
                    admin.id, "security", "نشاط مشبوه أثناء مشاهدة الفيديو",
                    f"{user.name} ({user.email}) — {flagged} محاولة خلال {minutes} دقيقة.",
                )
            return deny("suspicious_activity", 403)

    resume_position_seconds = _resume_position_seconds(user, lesson)
    session = start_playback_attempt(
        user, lesson, requested_course, device_id, ip_address, user_agent,
    )

    if lesson.source == "local":
        # Self-hosted: no vendor call. The watermark text is rendered by our own player,
        # so hand it over with the token (docs/SELF_HOSTED_VIDEO.md).
        append_playback_event(session, "otp_issued")
        device.last_seen = session.started_at
        db.session.commit()
        return jsonify(
            kind="local",
            # Whether this lesson enforces the capture rule at all. The player runs its
            # activity guard only when it does; on a free lesson the guard reported
            # ordinary tab-switching and spent the account's block allowance on it.
            capture_protected=capture_protected(lesson),
            url=f"/api/v1/video/hls/{lesson.id}/master.m3u8?t={issue_token(lesson.id, user.id, session.public_id)}",
            session_id=session.public_id,
            resume_position_seconds=resume_position_seconds,
            audio_mark=user.id,
            watermark=" · ".join(filter(None, [user.name, user.email, user.phone, f"ID {user.id}"])),
        )

    try:
        res = provider.issue_otp(
            lesson.vdocipher_video_id,
            annotate=watermark_for(user, ip_address, session.public_id),
            # Pin the OTP to this address and, for a browser, to our own pages. The app
            # sends no referrer, so a hostname rule would refuse every native play.
            ip_address=ip_address,
            whitelist_href=None if baytara_app(user_agent) else _whitelist_href(),
        )
    except VideoProviderError as e:
        session.status = "provider_failed"
        session.reason = str(e)[:80]
        append_playback_event(session, "provider_failed", reason=session.reason)
        db.session.commit()
        return jsonify(error=str(e)), 503

    device.last_seen = session.started_at
    append_playback_event(session, "otp_issued")
    db.session.commit()
    return jsonify(
        otp=res["otp"],
        playbackInfo=res["playbackInfo"],
        # Width over height, or null. The app opens an upright video upright (milestone 53).
        aspect_ratio=_video_aspect(lesson),
        capture_protected=capture_protected(lesson),
        session_id=session.public_id,
        resume_position_seconds=resume_position_seconds,
        # Inaudible audio watermark payload (docs/AUDIO_WATERMARK.md). A screen recorder
        # captures the digital audio mix, so this rides along in any rip of the lesson and
        # names the account afterwards. It cannot stop the recording.
        audio_mark=user.id,
    )


# Lessons whose shape could not be learned, and when to ask again, so a provider hiccup does
# not add its timeout to every play.
_ASPECT_RETRY = {}


def _video_aspect(lesson):
    """The lesson's shape, asked of the provider once and kept on the lesson."""
    if lesson.video_aspect is None:
        ask = getattr(provider, "aspect_ratio", None)
        now = datetime.now(timezone.utc)
        if ask and _ASPECT_RETRY.get(lesson.vdocipher_video_id, now) <= now:
            aspect = ask(lesson.vdocipher_video_id)
            if aspect:
                lesson.video_aspect = aspect
                db.session.commit()
            else:
                _ASPECT_RETRY[lesson.vdocipher_video_id] = now + timedelta(minutes=30)
    return lesson.video_aspect


@bp.post("/video/playback-sessions/<session_id>/events")
@jwt_required()
def playback_event(session_id):
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    token_device = get_jwt().get("device_id")
    device_id = request.headers.get("X-Baytara-Device-ID")
    if not token_device or not device_id:
        return jsonify(error="device_required"), 403
    if token_device != device_id:
        return jsonify(error="device_mismatch"), 403
    device = UserDevice.query.filter_by(user_id=user.id, device_id=device_id).first()
    if not device:
        return jsonify(error="device_not_registered"), 403
    # Locked before anything is read from it: the player can send two events in the same second,
    # and both would otherwise see a lesson not started yet and announce its start.
    session = VideoPlaybackSession.query.filter_by(public_id=session_id).with_for_update().first()
    if not session or session.user_id != user.id:
        return jsonify(error="session_not_found"), 404
    covered_before, started_before = session.covered_seconds, session.first_played_at is not None
    try:
        session = record_playback_event(
            session, user, device_id, request.get_json(silent=True) or {},
        )
    except PlaybackEventError as exc:
        db.session.rollback()
        return jsonify(error=exc.code), exc.status
    device.last_seen = session.last_event_at
    # Near the end is the only time a lecture can become finished, so the check costs
    # nothing for the rest of it.
    duration = session.duration_seconds or 0
    if duration and session.max_position_seconds >= duration * WATCHED_SHARE:
        complete_if_watched(user.id, session.video_id)
        certify_free_courses(user.id, session.video_id)
    db.session.commit()
    watched = meta_events.lesson_watched(session, user, covered_before, started_before)
    return jsonify(session=playback_session_state(session), **meta_events.track(*watched))
