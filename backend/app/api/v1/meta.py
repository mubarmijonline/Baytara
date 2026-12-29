"""Page and course views, reported by the browser and passed on to Meta.

Only these two. Everything with a fact behind it is sent by the endpoint that knows the fact
(services/meta_events.py), so nobody can post a purchase here.
"""
import re
import time
from collections import OrderedDict, deque

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from ...extensions import db
from ...models import Course, User
from ...services import meta_events

bp = Blueprint("meta", __name__)

_EVENT_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
PER_MINUTE = 60
_seen = OrderedDict()


def _too_many(ip):
    """A small per-process guard, so this cannot be used to flood the client's dataset."""
    now = time.monotonic()
    hits = _seen.setdefault(ip, deque())
    _seen.move_to_end(ip)
    while len(_seen) > 5000:
        _seen.popitem(last=False)
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= PER_MINUTE:
        return True
    hits.append(now)
    return False


def _viewer():
    try:
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
    except Exception:  # noqa: BLE001  (an expired token is just an anonymous view)
        return None
    return db.session.get(User, int(identity)) if identity else None


@bp.post("/meta/events")
def report():
    data = request.get_json(silent=True) or {}
    name, event_id = data.get("name"), str(data.get("id") or "")
    if name not in ("PageView", "ViewContent") or not _EVENT_ID.match(event_id):
        return jsonify(error="invalid_event"), 422
    ctx = meta_events.context()
    if ctx and not _too_many(ctx["ip"]):
        params = None
        if name == "ViewContent":
            course_id = data.get("course_id")
            course = db.session.get(Course, course_id) if isinstance(course_id, int) else None
            if not course or course.status != "published":
                return jsonify(error="course_not_found"), 404
            params = meta_events.course_params(course)
        meta_events.emit(name, event_id, ctx, _viewer(),
                         url=meta_events.page_url(str(data.get("url") or "")), params=params)
    return "", 204
