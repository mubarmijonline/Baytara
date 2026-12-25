"""Egyptian pounds per US dollar, for charging a dollar price through Kashier.

Kashier charges and settles in pounds, so an outside-Egypt price is set in dollars and
charged as its value in pounds. The rate an admin typed wins. Otherwise it is the daily
market rate from a free public dataset (github.com/fawazahmed0/exchange-api, CC0), kept in
settings and reused for up to a week if the source is down. With neither, nothing is
charged: a made-up rate is worse than a checkout that says to try again.
"""
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models import Setting

MANUAL_KEY = "usd_rate_manual"
AUTO_KEY = "usd_rate_auto"
SOURCES = (
    "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json",
    "https://latest.currency-api.pages.dev/v1/currencies/usd.json",
)
FRESH_FOR = timedelta(hours=12)
USABLE_FOR = timedelta(days=7)
RETRY_AFTER = 600  # seconds a worker waits after the source failed, so buyers do not
# Outside this a number is a typo or a broken feed, not an exchange rate.
LOWEST, HIGHEST = 10.0, 500.0

_failed_at = 0.0


def parse(value):
    """A usable rate, or None."""
    try:
        rate = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return rate if LOWEST <= rate <= HIGHEST else None


def _setting(key):
    row = db.session.get(Setting, key)
    return row.value if row else None


def _fetch():
    for url in SOURCES:
        try:
            with urllib.request.urlopen(url, timeout=4) as response:
                rate = parse(json.load(response)["usd"]["egp"])
        except Exception:  # noqa: BLE001 - any failure means "try the next one"
            continue
        if rate:
            return round(rate, 4)
    return None


def automatic(now=None):
    """The stored daily rate, refreshed when it is getting old. None when there is none
    recent enough to charge with."""
    global _failed_at
    now = now or datetime.now(timezone.utc)
    stored = _setting(AUTO_KEY)
    stored = stored if isinstance(stored, dict) else {}
    rate = parse(stored.get("rate"))
    try:
        age = now - datetime.fromisoformat(stored["fetched_at"])
    except (KeyError, TypeError, ValueError):
        rate, age = None, None
    if rate and age < FRESH_FOR:
        return rate

    may_fetch = current_app.config.get("USD_RATE_FETCH", not current_app.testing)
    if may_fetch and (not _failed_at or time.monotonic() - _failed_at > RETRY_AFTER):
        fetched = _fetch()
        if fetched:
            value = {"rate": fetched, "fetched_at": now.isoformat()}
            try:
                row = db.session.get(Setting, AUTO_KEY)
                if row:
                    row.value = value
                else:
                    db.session.add(Setting(key=AUTO_KEY, value=value))
                db.session.commit()
            except SQLAlchemyError:  # the other worker stored it first
                db.session.rollback()
            return fetched
        _failed_at = time.monotonic()
        current_app.logger.warning("dollar rate source unavailable; last stored rate %s", rate)
    return rate if rate and age < USABLE_FOR else None


def current():
    """The rate to charge with, or None."""
    return parse(_setting(MANUAL_KEY)) or automatic()
