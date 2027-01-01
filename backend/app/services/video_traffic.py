"""What this server sent for its own videos, and what that costs.

Only self-hosted HLS: VdoCipher's bytes never pass through here. nginx logs every request with
the bytes it really sent, and the request carries a token we signed naming the video and the
viewer, so the log alone says who was sent what. See docs/milestones/68-video-traffic.md.
"""
import glob
import gzip
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from flask import current_app

from ..extensions import db
from ..models import Lesson, Setting, User, VideoTrafficDay
from . import local_video, usd_rate

LOG_DIR = "/var/log/nginx"
READ_KEY = "video_traffic_read_at"
GIB = 2 ** 30

# Google Cloud, Premium tier, Americas to EMEA: dollars per GiB, by GiB sent in the month.
# Read 2026-12-17 on cloud.google.com/vpc/network-pricing; the first band is what the bill shows.
# ponytail: each month starts at the first band, though the server's other sites share the bands.
GOOGLE_BANDS = ((1024, 0.12), (10240, 0.11), (float("inf"), 0.085))

_LINE = re.compile(
    r'^\S+ \S+ \S+ \[(\d{2}/\w{3}/\d{4}):[^\]]+\] '
    r'"GET (/api/v1/video/hls/(\d+)/[^ "?]*)\?t=([\w.-]+)[^ "]* [^"]*" (?:200|206) (\d+) ')


def google_cost(sent):
    """Dollars Google charges for this many bytes in one month."""
    left, done, cost = sent / GIB, 0, 0.0
    for upto, price in GOOGLE_BANDS:
        part = min(left, upto - done)
        cost += part * price
        left, done = left - part, upto
        if left <= 0:
            break
    return cost


def percent():
    """The service percent, or None when it is not set: then no amount is shown at all."""
    try:
        value = float(current_app.config.get("VIDEO_TRAFFIC_PERCENT") or "")
    except ValueError:
        return None
    return value if 0 <= value <= 1000 else None


# ------------------------------ reading the logs ------------------------------

def _count(lines, size=None):
    """{(day, lesson, user): bytes}. `size` replaces the logged byte count, by request path."""
    from ..api.v1.local_hls import verify_token

    sent = Counter()
    for line in lines:
        if "/api/v1/video/hls/" not in line:
            continue
        m = _LINE.match(line)
        # The log is shared with other sites, and anyone can ask for any address. Only a token we
        # signed proves the line is one of our videos going to one of our viewers.
        viewer = m and verify_token(m[4], int(m[3]), allow_expired=True)
        if viewer:
            day = datetime.strptime(m[1], "%d/%b/%Y").date()
            sent[day, viewer["lesson_id"], viewer["user_id"]] += size(m[2]) if size else int(m[5])
    return sent


def _open(path):
    opener = gzip.open if path.endswith(".gz") else open
    return opener(path, "rt", encoding="utf-8", errors="replace")


def _store(sent, estimated=False):
    """Write whole days. A day is replaced only by a bigger total: the logs read may hold just
    part of it, and can never hold more than was sent."""
    days = defaultdict(dict)
    for (day, lesson, user), n in sent.items():
        if n:
            days[day][lesson, user] = n
    changed = 0
    for day, rows in days.items():
        stored = VideoTrafficDay.query.filter_by(day=day)
        if sum(rows.values()) <= sum(row.bytes for row in stored):
            continue
        stored.delete()
        db.session.add_all(VideoTrafficDay(day=day, lesson_id=lesson, user_id=user, bytes=n,
                                           estimated=estimated)
                           for (lesson, user), n in rows.items())
        changed += 1
    return changed


def _last_read():
    row = db.session.get(Setting, READ_KEY)
    try:
        return datetime.fromisoformat(row.value)
    except (AttributeError, TypeError, ValueError):
        return None


def read_nginx(log_dir=LOG_DIR, everything=False, now=None):
    """Bring the stored days up to date. Returns how many days changed."""
    now = now or datetime.now(timezone.utc)
    last = _last_read()
    everything = everything or last is None or now - last > timedelta(days=1)
    pattern = "access.log*" if everything else "access.log"
    paths = sorted(glob.glob(os.path.join(log_dir, pattern)))
    if not everything:
        paths += glob.glob(os.path.join(log_dir, "access.log.1"))
    if os.path.join(log_dir, "access.log") not in paths:
        raise FileNotFoundError(f"no access.log in {log_dir}")

    sent, seen = Counter(), set()
    for path in paths:
        with _open(path) as log:
            # Logs rotate at midnight. If that happens while we read, the same file turns up again
            # under its next name; counted twice, the day would stay too high for good.
            file_id = os.fstat(log.fileno()).st_ino
            if file_id not in seen:
                seen.add(file_id)
                sent += _count(log)
    changed = _store(sent)
    row = db.session.get(Setting, READ_KEY)
    if row:
        row.value = now.isoformat()
    else:
        db.session.add(Setting(key=READ_KEY, value=now.isoformat()))
    db.session.commit()
    return changed


def read_history(path):
    """Days before nginx's oldest log, from the API's own log. It records no bytes for a file it
    hands over, so each request counts as its whole file (about 8% high, measured 2026-12-17). A
    file deleted since counts as the average piece of video at that quality."""
    root = local_video.video_root(current_app)
    sizes, averages = {}, {}

    def average(quality):
        if quality not in averages:
            found = [file.stat().st_size for file in root.glob(f"*/{quality}/*.ts")]
            averages[quality] = round(sum(found) / len(found)) if found else 0
        return averages[quality]

    def size(url):
        name = url.removeprefix("/api/v1/video/hls/")
        if not name.endswith(".ts"):
            return 0
        if name not in sizes:
            file = root / name
            sizes[name] = file.stat().st_size if file.is_file() else average(file.parent.name)
        return sizes[name]

    with _open(path) as log:
        sent = _count(log, size)
    measured = db.session.query(db.func.min(VideoTrafficDay.day)).filter_by(estimated=False).scalar()
    changed = _store({k: n for k, n in sent.items() if measured is None or k[0] < measured},
                     estimated=True)
    db.session.commit()
    return changed


# ------------------------------ the page ------------------------------

def report(month=None, parts=False):
    """One month in detail, and every month's total. `parts` adds Google's cost and our percent:
    only for the accounts in VIDEO_TRAFFIC_OWNERS."""
    rows = VideoTrafficDay.query.all()  # ponytail: a few rows a day; sum in SQL past ~100k rows
    service, rate = percent(), usd_rate.current()

    def money(sent, month_total):
        """This much traffic's share of its month's amount."""
        if service is None:
            return {"charge_usd": None, "charge_egp": None}
        cost = google_cost(month_total) * (sent / month_total) if month_total else 0.0
        charge = cost * (1 + service / 100)
        out = {"charge_usd": round(charge, 4), "charge_egp": round(charge * rate, 2) if rate else None}
        if parts:
            out["google_usd"] = round(cost, 4)
        return out

    totals, estimated = Counter(), set()
    for row in rows:
        key = row.day.strftime("%Y-%m")
        totals[key] += row.bytes
        if row.estimated:
            estimated.add(key)
    months = [{"month": key, "bytes": totals[key], "estimated": key in estimated,
               **money(totals[key], totals[key])} for key in sorted(totals, reverse=True)]

    month = month or (months[0]["month"] if months else datetime.now().strftime("%Y-%m"))
    by_video, by_user, viewers = Counter(), Counter(), defaultdict(set)
    for row in rows:
        if row.day.strftime("%Y-%m") == month:
            by_video[row.lesson_id] += row.bytes
            by_user[row.user_id] += row.bytes
            viewers[row.lesson_id].add(row.user_id)
    titles = dict(db.session.query(Lesson.id, Lesson.title).filter(Lesson.id.in_(by_video)))
    people = {u.id: u for u in User.query.filter(User.id.in_(by_user))}
    total = totals[month]
    last = _last_read()
    out = {
        "month": month, "bytes": total, "estimated": month in estimated, **money(total, total),
        "viewers": len(by_user), "usd_rate": rate, "months": months,
        "read_at": last.isoformat() if last else None,
        "videos": [{"id": i, "title": titles.get(i), "bytes": n, "viewers": len(viewers[i]),
                    **money(n, total)} for i, n in by_video.most_common()],
        "students": [{"id": i, "name": people[i].name if i in people else None,
                      "email": people[i].email if i in people else None, "bytes": n,
                      **money(n, total)} for i, n in by_user.most_common()],
    }
    if parts:
        out["percent"] = service
    return out
