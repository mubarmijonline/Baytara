"""Meta Pixel + Conversions API (client, 2026-12-29).

Each event reaches Meta twice, once from the browser's pixel and once from here, with one
event id, so Meta counts it once and still gets it when a browser blocks the pixel.

The server is the source of truth for everything that has a fact behind it: an account was
created, a checkout was opened, a payment was confirmed, a free lesson was started. It sends
those itself and returns the same event in the response's `track` for the browser to repeat.
Page views and course views have no such moment, so the browser reports them (api/v1/meta.py).

Who is included. Nothing is sent unless the browser carries the `baytara_meta` cookie, which
the website sets only when tracking is on (Setting `meta_tracking` = "on", the same switch
that changes the privacy policy) or when a tester opened the site with ?meta_test=TEST1234.
The mobile apps never carry it, so nothing about app use goes to Meta. A tester's events are
marked with their code so they show in Events Manager's Test Events. Meta still counts them
in the dataset like any other, so testing belongs before the ads start.

Email, phone and account id leave here only as SHA-256. The token is read from the
environment and never logged.
"""
import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from flask import current_app, request

from ..extensions import db
from ..models import Setting, VideoPlaybackSession
from ..utils import baytara_app

COOKIE = "baytara_meta"
API = "https://graph.facebook.com/v27.0/%s/events"
CUSTOM_EVENTS = {"StartLesson", "LessonWatched5Min"}
FREE_ACCESS = {"free", "vet_free"}
FIVE_MINUTES = 300

_TEST = re.compile(r"^TEST\d{1,12}$")
_FB_COOKIE = re.compile(r"^fb\.\d\.\d+\.[\w.\-]{1,500}$")

_pool = None
_waiting = threading.BoundedSemaphore(200)


# ------------------------------ who ------------------------------

def tracking_on():
    row = db.session.get(Setting, "meta_tracking")
    return str(getattr(row, "value", "") or "").strip().strip('"').lower() == "on"


def context():
    """What Meta needs to know about this browser, or None when it is not to be tracked."""
    flag = request.cookies.get(COOKIE) or ""
    ua = request.headers.get("User-Agent") or ""
    if baytara_app(ua):
        return None
    test = flag if _TEST.match(flag) else None
    if not test and not (flag == "on" and tracking_on()):
        return None
    forwarded = request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For") or ""
    found = {"ip": forwarded.split(",")[0].strip() or request.remote_addr, "ua": ua[:500], "test": test}
    for name in ("fbp", "fbc"):
        value = request.cookies.get("_" + name) or ""
        if _FB_COOKIE.match(value):
            found[name] = value
    return found


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _user_data(ctx, user):
    data = {"client_ip_address": ctx.get("ip"), "client_user_agent": ctx.get("ua"),
            "fbp": ctx.get("fbp"), "fbc": ctx.get("fbc")}
    if user is not None:
        data["external_id"] = [_hash(str(user.id))]
        if user.email:
            data["em"] = [_hash(user.email.strip().lower())]
        phone = re.sub(r"\D", "", user.phone or "").lstrip("0")
        if phone:
            data["ph"] = [_hash(phone)]
    return {k: v for k, v in data.items() if v}


def page_url(url=None):
    """Our own page the event happened on, without its query: that can hold anything."""
    site = current_app.config["SITE_URL"].rstrip("/")
    url = (url or request.headers.get("Referer") or "").split("?")[0].split("#")[0]
    return url[:500] if url == site or url.startswith(site + "/") else site + "/"


# ------------------------------ sending ------------------------------

def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.status


def _deliver(log, name, url, payload):
    try:
        _post(url, payload)
    except urllib.error.HTTPError as exc:
        try:
            reason = json.loads(exc.read())["error"]
            reason = f"{reason.get('code')}/{reason.get('error_subcode')} {str(reason.get('message'))[:200]}"
        except Exception:  # noqa: BLE001
            reason = ""
        log.warning("meta event %s refused: http %s %s", name, exc.code, reason)
    except Exception as exc:  # noqa: BLE001
        log.warning("meta event %s not sent: %s", name, type(exc).__name__)


def emit(name, event_id, ctx, user=None, url=None, params=None):
    """Send one event to Meta in the background and return its twin for the browser, or None
    when this browser is not tracked. Never raises, never waits: ads must not break a sale."""
    if not ctx:
        return None
    params = {k: v for k, v in (params or {}).items() if v is not None}
    twin = {"name": name, "id": event_id, "custom": name in CUSTOM_EVENTS, "params": params}
    token, pixel = current_app.config.get("META_CAPI_TOKEN"), current_app.config.get("META_PIXEL_ID")
    if not token or not pixel:
        return twin
    payload = {"data": [{
        "event_name": name, "event_time": int(time.time()), "event_id": event_id,
        "event_source_url": url or page_url(), "action_source": "website",
        "user_data": _user_data(ctx, user), "custom_data": params,
    }], "access_token": token}
    if ctx.get("test"):
        payload["test_event_code"] = ctx["test"]
    log = current_app.logger
    if current_app.testing:
        _deliver(log, name, API % pixel, payload)
        return twin
    if not _waiting.acquire(blocking=False):
        log.warning("meta event %s dropped: too many waiting", name)
        return twin
    global _pool
    _pool = _pool or ThreadPoolExecutor(max_workers=2, thread_name_prefix="meta")
    _pool.submit(_deliver, log, name, API % pixel, payload).add_done_callback(lambda _: _waiting.release())
    return twin


def track(*twins):
    """The `track` field of a response: present only when there is something to repeat."""
    found = [t for t in twins if t]
    return {"track": found} if found else {}


# ------------------------------ the events ------------------------------

def course_params(course):
    return {"content_ids": [f"course-{course.id}"], "content_type": "product",
            "content_name": course.title, "value": float(course.price or 0), "currency": "EGP"}


def registered(user):
    return emit("CompleteRegistration", f"registration-{user.id}", context(), user,
                params={"status": True})


def _payment_params(p):
    kind, ref = next((k, i) for k, i in (("course", p.course_id), ("bundle", p.bundle_id),
                                         ("video", p.video_id), ("payment", p.id)) if i)
    return {"content_ids": [f"{kind}-{ref}"], "content_type": "product",
            "value": float(p.amount), "currency": p.currency}


def checkout_started(p, user):
    """Also remembers the browser on the payment: the gateway's notice that confirms it
    comes from the gateway's server, which knows nothing about the buyer's browser."""
    ctx = context()
    p.meta_context = ctx
    return emit("InitiateCheckout", f"checkout-{p.id}", ctx, user, params=_payment_params(p))


def _counts(p):
    """Practice payments are not sales. They reach Meta only inside a tester's session."""
    ctx = p.meta_context
    return bool(ctx) and (bool(ctx.get("test")) or p.invoice_key != "test")


def purchased(p, user):
    """Once, when the payment is confirmed. The address and browser are then forgotten."""
    if not _counts(p):
        return
    emit("Purchase", f"purchase-{p.id}", p.meta_context, user,
         url=page_url(current_app.config["SITE_URL"].rstrip("/") + "/payment/callback"),
         params=_payment_params(p))
    p.meta_context = {"test": p.meta_context.get("test"), "sent": True}
    db.session.commit()


def purchase_twin(p):
    """What the result page repeats. Only while Meta would still match it to ours."""
    if p.status != "paid" or not _counts(p) or not p.paid_at:
        return None
    paid = p.paid_at if p.paid_at.tzinfo else p.paid_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - paid > timedelta(hours=24):
        return None
    return {"name": "Purchase", "id": f"purchase-{p.id}", "custom": False, "params": _payment_params(p)}


def lesson_watched(session, user, covered_before, started_before):
    """StartLesson when a student starts the first lesson of a free course (or a free lesson
    that stands alone), LessonWatched5Min when five minutes of one are covered. Once each."""
    if session.access_type not in FREE_ACCESS:
        return []
    starts = session.first_played_at is not None and not started_before
    reaches = (covered_before or 0) < FIVE_MINUTES <= (session.covered_seconds or 0)
    if not starts and not reaches:
        return []
    ctx = context()
    if not ctx:
        return []
    others = VideoPlaybackSession.query.filter(VideoPlaybackSession.user_id == user.id,
                                               VideoPlaybackSession.id != session.id)
    params = {"content_ids": [f"lesson-{session.video_id}"], "content_name": session.video_title}
    out = []
    if starts:
        same = others.filter(VideoPlaybackSession.first_played_at.isnot(None))
        same = (same.filter(VideoPlaybackSession.course_id == session.course_id) if session.course_id
                else same.filter(VideoPlaybackSession.video_id == session.video_id))
        if not db.session.query(same.exists()).scalar():
            scope = f"course-{session.course_id}" if session.course_id else f"lesson-{session.video_id}"
            out.append(emit("StartLesson", f"startlesson-{user.id}-{scope}", ctx, user, params=params))
    if reaches and not db.session.query(others.filter(
            VideoPlaybackSession.video_id == session.video_id,
            VideoPlaybackSession.covered_seconds >= FIVE_MINUTES).exists()).scalar():
        out.append(emit("LessonWatched5Min", f"watched5-{user.id}-{session.video_id}", ctx, user, params=params))
    return out
