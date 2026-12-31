"""How often something may be tried: password guesses, documents sent to be read.

Counted in the database because the site runs in several processes; a counter in each would
allow its limit several times over. Keys are hashed, so the table names nobody.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from ..extensions import db
from ..models import Attempt

KEEP = timedelta(days=1)  # no limit here looks back further

# scope -> (how many, in how long)
LIMITS = {
    # Someone who forgot their password gets ten goes; a list of passwords does not.
    "login": (10, timedelta(minutes=15)),
    # Many people share one address on mobile networks, so this one is far looser: it is for
    # one machine trying a few passwords on each of many accounts.
    "login_address": (60, timedelta(minutes=15)),
    # Every one costs a paid reading by Google Vision or the document model.
    "document": (20, timedelta(days=1)),
    "contact": (10, timedelta(hours=1)),
}


def _digest(scope, *parts):
    return hashlib.sha256("|".join([scope, *(str(p or "").lower() for p in parts)]).encode()).hexdigest()


def exceeded(scope, *parts):
    many, within = LIMITS[scope]
    since = datetime.now(timezone.utc) - within
    return Attempt.query.filter(Attempt.key == _digest(scope, *parts), Attempt.created_at >= since).count() >= many


def note(scope, *parts):
    """Count one, and commit."""
    now = datetime.now(timezone.utc)
    Attempt.query.filter(Attempt.created_at < now - KEEP).delete(synchronize_session=False)
    db.session.add(Attempt(key=_digest(scope, *parts), created_at=now))
    db.session.commit()


def forget(scope, *parts):
    Attempt.query.filter_by(key=_digest(scope, *parts)).delete(synchronize_session=False)
    db.session.commit()
