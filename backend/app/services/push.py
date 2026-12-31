"""Phone notifications through OneSignal (milestone 60).

Every row saved in `notifications` is also sent to its owner's phones. Nothing calls this
module to send: it listens to the database session, so a payment, a verification answer, a
device decision and an admin broadcast are all covered by the line that already saves them,
and a rolled back transaction sends nothing.

Addressing. OneSignal's Flutter SDK cannot prove who is signing in: it takes any name the
phone gives it. A plain account number would let somebody register a phone as another
account and read their notifications. So a phone registers under `push_id`, an HMAC only
this server can produce, handed out in the signed-in user's own profile. It changes when the
account's sessions are closed (a password change, a Google takeover), which leaves a phone
that is no longer the owner's with an address nobody writes to.

The saved notification stays the record. A send that fails is logged and not repeated; the
bell in the app and on the website still has it.
"""
import hashlib
import hmac
import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone

from flask import current_app
from sqlalchemy import event

from ..extensions import db
from ..models import Notification, User

API = "https://api.onesignal.com"
BATCH = 2000
QUEUE = "push_notification_ids"
# What an admin is told carries learners' names and amounts. That stays on our server.
ADMIN_BODY = "افتح بيطرة لمعرفة التفاصيل."

_pool = None
_waiting = threading.BoundedSemaphore(200)


def configured():
    return bool(current_app.config.get("ONESIGNAL_APP_ID") and current_app.config.get("ONESIGNAL_API_KEY"))


def push_id(user):
    """The name this account's phones register under, or None while push is not set up."""
    if not configured():
        return None
    since = user.tokens_valid_from
    if since is not None:
        since = (since if since.tzinfo else since.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    message = f"push:{user.id}:{since.isoformat() if since else ''}"
    return hmac.new(current_app.config["SECRET_KEY"].encode(), message.encode(), hashlib.sha256).hexdigest()[:40]


# ------------------------------ OneSignal ------------------------------

def _request(method, path, key, payload=None):
    req = urllib.request.Request(
        API + path, method=method, data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": f"Key {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read() or b"{}")


def _message(app_id, to, type_, title, body):
    return {
        "app_id": app_id, "target_channel": "push", "include_aliases": {"external_id": to},
        # `en` is OneSignal's required default, shown whatever the phone's language. The
        # text itself is whatever we saved, which is Arabic.
        "headings": {"en": title if body else "بيطرة"}, "contents": {"en": body or title},
        "data": {"type": type_},
    }


def _deliver(app, ids):
    """Reads what was really saved, then sends it: one request per distinct text."""
    with app.app_context():
        try:
            app_id, key = app.config["ONESIGNAL_APP_ID"], app.config["ONESIGNAL_API_KEY"]
            groups = {}
            rows = (db.session.query(Notification, User).join(User, User.id == Notification.user_id)
                    .filter(Notification.id.in_(ids), User.is_active.is_(True)))
            for n, user in rows:
                body = ADMIN_BODY if user.role == "admin" else n.body
                groups.setdefault((n.type, n.title, body), []).append(push_id(user))
            db.session.rollback()
            for (type_, title, body), to in groups.items():
                for start in range(0, len(to), BATCH):
                    _send(app.logger, key, _message(app_id, to[start:start + BATCH], type_, title, body))
        except Exception as exc:  # noqa: BLE001
            app.logger.warning("push not sent: %s", type(exc).__name__)


def _send(log, key, payload):
    try:
        _request("POST", "/notifications", key, payload)
    except urllib.error.HTTPError as exc:
        log.warning("push %s refused: http %s", payload["data"]["type"], exc.code)
    except Exception as exc:  # noqa: BLE001
        log.warning("push %s not sent: %s", payload["data"]["type"], type(exc).__name__)


def _run(job, *args):
    """In the background, so a payment never waits for OneSignal. At once in tests."""
    if current_app.testing:
        job(*args)
        return
    if not _waiting.acquire(blocking=False):
        current_app.logger.warning("push dropped: too many waiting")
        return
    global _pool
    _pool = _pool or ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")
    _pool.submit(job, *args).add_done_callback(lambda _: _waiting.release())


def _forget(app, name):
    path = f"/apps/{app.config['ONESIGNAL_APP_ID']}/users/by/external_id/{name}"
    try:
        _request("DELETE", path, app.config["ONESIGNAL_API_KEY"])
    except urllib.error.HTTPError as exc:
        if exc.code != 404:  # 404: this account never had the app
            app.logger.warning("push address not removed: http %s", exc.code)
    except Exception as exc:  # noqa: BLE001
        app.logger.warning("push address not removed: %s", type(exc).__name__)


def forget(name):
    """Removes a closed account's phones from OneSignal. `name` is its push_id, taken before
    the account was emptied."""
    if name and configured():
        _run(_forget, current_app._get_current_object(), name)


# ------------------------------ listening ------------------------------

@event.listens_for(db.session, "after_flush")
def _remember(session, _ctx):
    ids = [row.id for row in session.new if isinstance(row, Notification)]
    if ids:
        session.info.setdefault(QUEUE, []).extend(ids)


@event.listens_for(db.session, "after_commit")
def _saved(session):
    if session.in_nested_transaction():  # a savepoint: the real commit is still to come
        return
    ids = session.info.pop(QUEUE, None)
    if ids and current_app and configured():
        _run(_deliver, current_app._get_current_object(), ids)


@event.listens_for(db.session, "after_rollback")
def _undone(session):
    if not session.in_nested_transaction():
        session.info.pop(QUEUE, None)
