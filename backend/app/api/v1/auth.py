import os
import re
import uuid
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request, send_file
from itsdangerous import BadSignature, URLSafeTimedSerializer
from marshmallow import EXCLUDE, Schema, ValidationError, fields, validate
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    jwt_required,
    get_jwt,
    get_jwt_identity,
)

from ...extensions import db
from ...models import Category, DeviceSwapRequest, User, UserDevice, push_notification
from ...security import hash_password, verify_password
from ...services import attempts, certificate_names, device_swaps, meta_events, push
from ...services.google_auth import GoogleAuthError, verify_id_token
from ...services.phone import normalize_mobile
from ...services.vet_card import only_digits, parse_national_id
from ...services.video_monitoring import trusted_request_ip

bp = Blueprint("auth", __name__)

PROFILE_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
PROFILE_IMAGE_MAX_BYTES = 5 * 1024 * 1024   # the 5 MB the profile screen promises


def _device_group():
    """The machine the caller is on, as the client reports it.

    Browsers cannot share storage, so each one generates its own device id; without
    this, Chrome, Firefox and Safari on one laptop were three devices and a learner
    with a laptop and a phone was locked out. Clients that send nothing — the mobile
    app, an old build — fall back to their device id and stand alone, which is the
    behaviour that existed before.
    """
    return (request.headers.get("X-Baytara-Device-Group") or "").strip()[:64] or None


# A phone's screen as the client reports it: "android 412x892". The browser reads
# window.screen and the app reads the display's size over its pixel ratio, which on the
# same phone come out the same, give or take rounding. Phones only: on a desktop the
# browser signature above already does this job and must stay as it is.
_PHONE_SCREEN = re.compile(r"^(android|ios) (\d{3,4})x(\d{3,4})$")
# The browser and the app may round the same screen a pixel apart.
SCREEN_TOLERANCE = 2


def _phone_screen():
    """(platform, short side, long side) from X-Baytara-Device-Screen, or None.

    Sides are sorted, so a phone held sideways at sign-in is still the same phone.
    """
    match = _PHONE_SCREEN.match((request.headers.get("X-Baytara-Device-Screen") or "").strip())
    if not match:
        return None
    a, b = int(match.group(2)), int(match.group(3))
    return match.group(1), min(a, b), max(a, b)


def _same_phone(group, screen):
    """Whether an existing group is a phone group for this screen."""
    match = re.match(r"^(android|ios):(\d+)x(\d+)$", group or "")
    if not match or match.group(1) != screen[0]:
        return False
    return (abs(int(match.group(2)) - screen[1]) <= SCREEN_TOLERANCE
            and abs(int(match.group(3)) - screen[2]) <= SCREEN_TOLERANCE)


# Before 2026-12-10 a phone's browser was stored as a hash of its screen and timezone
# ("android-e8c7b82c"). A sign-in names the same phone "android:360x804", so an old row never
# matched and one phone held two slots: the next device was refused (client, 2026-12-26).
# The hash cannot be reversed, but it can be recomputed for the screen now in hand.
_LEGACY_PHONE = re.compile(r"^(android|ios)-[0-9a-f]{1,8}$")
_LEGACY_TIMEZONES = (
    "Africa/Cairo", "Asia/Riyadh", "Asia/Dubai", "Asia/Kuwait", "Asia/Qatar", "Asia/Bahrain",
    "Asia/Muscat", "Asia/Amman", "Asia/Beirut", "Asia/Damascus", "Asia/Baghdad", "Asia/Gaza",
    "Asia/Hebron", "Asia/Aden", "Africa/Tripoli", "Africa/Tunis", "Africa/Algiers",
    "Africa/Casablanca", "Africa/Khartoum", "Africa/Nouakchott", "Africa/Mogadishu",
    "Africa/Djibouti", "Europe/Istanbul", "Asia/Tehran", "UTC", "",
)


def _fnv1a(text):
    """The website's getDeviceGroup() hash (frontend/web/src/lib/api.js)."""
    value = 0x811C9DC5
    for char in text:
        value = ((value ^ ord(char)) * 0x01000193) & 0xFFFFFFFF
    return f"{value:x}"


def _legacy_phone_groups(screen):
    """Every old-format group this phone could have been stored under."""
    platform, short, long = screen
    near = range(-SCREEN_TOLERANCE, SCREEN_TOLERANCE + 1)
    sizes = [size for a in near for b in near
             for size in (f"{short + a}x{long + b}", f"{long + b}x{short + a}")]
    groups = {f"{platform}-{_fnv1a(f'{platform}|{size}|{zone}')}"
              for size in sizes for zone in _LEGACY_TIMEZONES}
    # A phone's browser still sends its own hash, which settles any other timezone.
    sent = _device_group()
    if sent and _LEGACY_PHONE.match(sent) and sent.startswith(platform):
        groups.add(sent)
    return groups


def _phone_group(user, device_id):
    """The group a phone joins: the one this account already has for this screen, or a new
    one named after the screen. Rows of the same phone in the old format are moved to it.

    The app and the browser on one phone cannot share storage any more than two browsers
    can, so each has its own device id; the screen is what they have in common. The same
    holds for a reinstalled app, whose new id would otherwise take a second slot.
    Two phones of one model on one account count once; that loosens the limit, it never
    locks anyone out.
    """
    screen = _phone_screen()
    if not screen:
        return None
    rows = UserDevice.query.filter(UserDevice.user_id == user.id,
                                   UserDevice.device_id != device_id).all()
    group = next((row.group for row in rows if _same_phone(row.group, screen)),
                 f"{screen[0]}:{screen[1]}x{screen[2]}")
    old = [row for row in rows if _LEGACY_PHONE.match(row.device_group or "")]
    if old:
        same = _legacy_phone_groups(screen)
        for row in old:
            if row.device_group in same:
                row.device_group = group
    return group


_COMPUTER = re.compile(r"^(windows|macos|linux)-[0-9a-f]{1,8}$")
_HARDWARE = re.compile(r"^hw-[0-9a-f]{1,8}$")


def _hardware():
    """The computer's hardware id from X-Baytara-Device-Hardware, or None."""
    value = (request.headers.get("X-Baytara-Device-Hardware") or "").strip()
    return value if _HARDWARE.match(value) else None


def _computer_group(user, device_id):
    """The group a computer already has on this account, or None if it is new here.

    Its signature is made from its screen, so a laptop on an external monitor used to look
    like a second machine. The hardware id does not change with the monitor and decides
    first; the screen signature, stored or as the group, still matches as it always did.
    This only ever finds more matches than the signature alone, so it cannot lock out
    anyone it did not lock out before. Two laptops of one model count once, as they already
    did when their screens agreed.
    """
    sent = _device_group()
    if not sent or not _COMPUTER.match(sent):
        return None
    platform = sent.split("-")[0] + "-"
    rows = [row for row in UserDevice.query.filter(
                UserDevice.user_id == user.id, UserDevice.device_id != device_id,
            ).order_by(UserDevice.id).all()
            if (row.device_group or "").startswith(platform)]
    hardware = _hardware()
    same = [row for row in rows if hardware and row.device_hardware == hardware]
    if same:
        # Browsers that signed in before this was known may sit in two groups: join them.
        for row in same:
            row.device_group = same[0].device_group
        return same[0].device_group
    return next((row.device_group for row in rows
                 if sent in (row.device_group, row.device_signature)), None)


def _note_computer(device):
    """Remember what this browser says about its computer."""
    sent, hardware = _device_group(), _hardware()
    if sent and _COMPUTER.match(sent):
        device.device_signature = sent
        if hardware:
            device.device_hardware = hardware


def _register_device(user, device_id, label, group=None):
    """Device Limit (contract البند2): two devices, counted per machine.

    Every browser still gets its own row — the token is bound to a device id, and the
    playback rules check that. What the cap counts is distinct machines, so opening the
    same laptop in another browser costs nothing.
    """
    if not device_id:
        return True
    group = (group or _phone_group(user, device_id) or _computer_group(user, device_id)
             or _device_group() or device_id)
    now = datetime.now(timezone.utc)
    dev = UserDevice.query.filter_by(user_id=user.id, device_id=device_id).first()
    if dev:
        dev.last_seen = now
        if label:
            dev.label = label[:160]
        # An existing row may predate the signature, or the machine may have changed
        # (a new screen). Keep the latest reading rather than a stale one.
        dev.device_group = group
        _note_computer(dev)
        db.session.commit()
        return True
    known = UserDevice.groups_for(user.id)
    if group not in known and len(known) >= UserDevice.limit_for(user):
        return False
    dev = UserDevice(user_id=user.id, device_id=device_id, device_group=group,
                     label=(label or "")[:160])
    _note_computer(dev)
    db.session.add(dev)
    db.session.commit()
    return True


def _mobile(value):
    """Optional (App Store Guideline 5.1.1(v): a phone number is not needed to watch,
    the watermark already carries name, email and account id). A number that is given
    must still be a real mobile, so the watermark never shows a made-up one."""
    if value.strip() and not normalize_mobile(value):
        raise ValidationError("phone_invalid")


class RegisterSchema(Schema):
    class Meta:
        unknown = EXCLUDE  # ignore extra fields like device_id (read from raw body)

    name = fields.Str(required=True, validate=validate.Length(min=1, max=120))
    email = fields.Email(required=True)
    phone = fields.Str(load_default="", validate=validate.And(validate.Length(max=40), _mobile))
    password = fields.Str(required=True, validate=validate.Length(min=8, max=128))


class LoginSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    email = fields.Email(required=True)
    password = fields.Str(required=True)


def _tokens(user: User, device_id=None):
    claims = {"role": user.role}
    if device_id:
        claims["device_id"] = device_id
    ident = str(user.id)
    return {
        "access_token": create_access_token(identity=ident, additional_claims=claims),
        "refresh_token": create_refresh_token(identity=ident, additional_claims=claims),
    }


def _grouped_devices(user_id):
    """One entry per machine, newest first, carrying how many browsers it holds.

    Showing raw rows would list three "devices" against a cap of two and read as a bug.
    """
    machines = {}
    rows = UserDevice.query.filter_by(user_id=user_id).order_by(UserDevice.last_seen.desc()).all()
    for row in rows:
        entry = machines.get(row.group)
        if entry:
            entry["browsers"] += 1
            continue
        data = row.to_dict()
        data["browsers"] = 1
        machines[row.group] = data
    return list(machines.values())


# How long the sign-in refusal's request token stays good. Long enough to type a reason,
# short enough that a token copied out of a log is useless by the time anyone reads it.
DEVICE_REQUEST_TOKEN_SECONDS = 3600


def _device_request_tokens():
    # Its own salt, so this token is nothing else: not a session, not a JWT, and no other
    # signed value in the app can be replayed as one.
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="device-reset-request")


def _device_limit_response(user: User):
    """Cap reached: surface the machines so the user can remove one and retry.

    The refusal also carries a token that lets this person ask an admin to reset their
    devices without a session. It is only ever minted here, after the password or Google
    check has passed, so holding one proves the same thing signing in would have.
    """
    pending = DeviceSwapRequest.query.filter_by(user_id=user.id, status="pending").first()
    return jsonify(error="device_limit_reached", max_devices=UserDevice.limit_for(user),
                   devices=_grouped_devices(user.id),
                   request_token=_device_request_tokens().dumps({"uid": user.id}),
                   reset_request=pending.to_dict() if pending else None), 403


def _user_json(user: User):
    return {"id": user.id, "name": user.name, "email": user.email, "phone": user.phone,
            "name_ar": user.name_ar, "name_en": user.name_en,
            "role": user.role, "locale": user.locale, "is_baytarian": user.is_baytarian,
            "is_vet_student": user.is_vet_student,
            "headline": user.headline, "bio": user.bio, "location": user.location,
            "specialties": user.specialties or [],
            # Own profile only. public_profile() must never carry these.
            "national_id": user.national_id,
            "national_id_locked": bool(user.national_id),
            "has_national_id_image": bool(user.national_id_image),
            "vet_registration_no": user.vet_registration_no,
            "vet_license_no": user.vet_license_no,
            "vet_governorate": user.vet_governorate,
            "vet_card_expires_at": user.vet_card_expires_at.isoformat() if user.vet_card_expires_at else None,
            "avatar_url": user.avatar_url, "cover_url": user.cover_url,
            # Whether a password must be re-entered to close the account.
            "has_password": bool(user.password_hash),
            "has_google": bool(user.google_sub),
            # The address this account's phones register for notifications (services/push.py).
            "push_id": push.push_id(user),
            "created_at": user.created_at.isoformat() if user.created_at else None}


# What a learner may change about themselves, and how long each may be. Role,
# email and verification are deliberately absent — those are not self-service.
EDITABLE_PROFILE_FIELDS = {"name": 120, "name_ar": 120, "name_en": 120, "headline": 200, "location": 120, "bio": 4000}


@bp.post("/register")
def register():
    try:
        data = RegisterSchema().load(request.get_json() or {})
    except ValidationError as e:
        return jsonify(error="validation", messages=e.messages), 422

    email = data["email"].lower()
    if User.query.filter_by(email=email).first():
        return jsonify(error="email_taken"), 409

    user = User(name=data["name"], email=email, phone=normalize_mobile(data["phone"]) or None,
                password_hash=hash_password(data["password"]), role="student")
    db.session.add(user)
    db.session.commit()
    body = request.get_json() or {}
    _register_device(user, body.get("device_id"), request.headers.get("User-Agent"))
    device_id = body.get("device_id")
    return jsonify(user=_user_json(user), **_tokens(user, device_id),
                   **meta_events.track(meta_events.registered(user))), 201


@bp.post("/login")
def login():
    try:
        data = LoginSchema().load(request.get_json() or {})
    except ValidationError as e:
        return jsonify(error="validation", messages=e.messages), 422

    email, address = data["email"].lower(), trusted_request_ip(request)
    # Before the password is looked at: a guess that is right must not get in either.
    if attempts.exceeded("login", email, address) or attempts.exceeded("login_address", address):
        return jsonify(error="too_many_requests"), 429
    user = User.query.filter_by(email=email).first()
    if not user or not verify_password(user.password_hash, data["password"]):
        attempts.note("login", email, address)
        attempts.note("login_address", address)
        return jsonify(error="invalid_credentials"), 401
    attempts.forget("login", email, address)
    if not user.is_active:
        return jsonify(error="account_disabled"), 403
    body = request.get_json() or {}
    if not _register_device(user, body.get("device_id"), request.headers.get("User-Agent")):
        return _device_limit_response(user)
    return jsonify(user=_user_json(user), **_tokens(user, body.get("device_id")))


@bp.get("/google-config")
def google_config():
    """Client id for the browser SDK. Empty string when Google sign-in is not
    configured — the frontend reads that as "hide the Google button"."""
    ids = current_app.config.get("GOOGLE_OAUTH_CLIENT_IDS") or []
    return jsonify(client_id=ids[0] if ids else "")


@bp.post("/google")
def google_login():
    """Sign in (or sign up) with a Google ID token from the Sign In With Google
    client. Google never provides a phone number. It is optional, so `needs_phone`
    only tells the client it may offer to collect one; it no longer blocks playback."""
    body = request.get_json(silent=True) or {}
    credential = body.get("credential")
    if not isinstance(credential, str) or not credential.strip():
        return jsonify(error="validation", messages={"credential": ["credential_required"]}), 422
    try:
        claims = verify_id_token(credential, current_app.config.get("GOOGLE_OAUTH_CLIENT_IDS") or [])
    except GoogleAuthError as exc:
        reason = str(exc)
        if reason == "google_not_configured":
            return jsonify(error="google_not_configured"), 503
        return jsonify(error="invalid_google_token", reason=reason), 401

    email = claims["email"].lower()
    user = User.query.filter_by(google_sub=claims["sub"]).first()
    created = False
    if not user:
        user = User.query.filter_by(email=email).first()
        if user:
            user.google_sub = claims["sub"]  # link Google to the existing account
            if user.role == "student" and user.password_hash and not _knows_this_device(user, body.get("device_id")):
                _hand_over(user)
        else:
            user = User(name=(claims.get("name") or email.split("@")[0])[:120], email=email,
                        google_sub=claims["sub"], role="student")
            db.session.add(user)
            created = True
        db.session.commit()
    if not user.is_active:
        return jsonify(error="account_disabled"), 403

    device_id = body.get("device_id")
    if not _register_device(user, device_id, request.headers.get("User-Agent")):
        return _device_limit_response(user)
    return jsonify(user=_user_json(user), needs_phone=not (user.phone or "").strip(),
                   **meta_events.track(meta_events.registered(user) if created else None),
                   **_tokens(user, device_id)), (201 if created else 200)


def _knows_this_device(user, device_id):
    """Whether this browser, or another on the same machine, already signed in to the account."""
    if not device_id:
        return False
    group = _phone_group(user, device_id) or _computer_group(user, device_id)
    return group in UserDevice.groups_for(user.id) or UserDevice.query.filter_by(user_id=user.id, device_id=device_id).first() is not None


def _hand_over(user):
    """Google says who owns this address; the password on the account was set by whoever typed
    the address first, and nothing ever checked that it was theirs. Somebody could register a
    doctor's address, wait for the doctor to arrive through Google, and read their purchases
    and ID card. So the password and every open session go. The owner can set a new password
    from the account page, which asks Google again. A device the account already knows is the
    same person, and is left alone."""
    user.password_hash = None
    user.tokens_valid_from = datetime.now(timezone.utc)
    UserDevice.query.filter_by(user_id=user.id).delete()
    push_notification(user.id, "security", "دخلت بحساب جوجل لأول مرة",
                      "عشان نحمي حسابك، قفلنا كلمة المرور القديمة وأي جهاز كان مفتوح. "
                      "ادخل بجوجل، أو حط كلمة مرور جديدة من صفحة الحساب.")


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    since = user.tokens_valid_from
    # Tokens are stamped in whole seconds, so the cutoff is too.
    if since and get_jwt()["iat"] < int((since if since.tzinfo else since.replace(tzinfo=timezone.utc)).timestamp()):
        return jsonify(error="invalid_user"), 401
    device_id = get_jwt().get("device_id")
    claims = {"role": user.role}
    if device_id:
        device = UserDevice.query.filter_by(user_id=user.id, device_id=device_id).first()
        if not device:
            return jsonify(error="device_not_registered"), 403
        device.last_seen = datetime.now(timezone.utc)
        # Browsers already signed in report their hardware here, without signing in again.
        if _hardware() and device.device_hardware != _hardware():
            _note_computer(device)
            device.device_group = _computer_group(user, device_id) or device.device_group
        claims["device_id"] = device_id
        db.session.commit()
    return jsonify(access_token=create_access_token(identity=str(user.id), additional_claims=claims))


@bp.get("/me")
@jwt_required()
def me():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return jsonify(error="not_found"), 404
    return jsonify(user=_user_json(user))


@bp.patch("/profile")
@jwt_required()
def update_profile():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    data = request.get_json(silent=True) or {}

    # Phone stays required whenever it is touched: it is the video watermark, so an
    # empty one would silently weaken content protection. Fields we do not recognise
    # (role, email, is_baytarian) are ignored rather than applied.
    if "phone" in data:
        phone = data.get("phone")
        if not isinstance(phone, str) or not phone.strip() or len(phone.strip()) > 40:
            return jsonify(error="validation", messages={"phone": ["phone_required"]}), 422
        normalized = normalize_mobile(phone)
        if not normalized:
            return jsonify(error="validation", messages={"phone": ["phone_invalid"]}), 422
        user.phone = normalized

    errors = {}

    # The national ID is the account's identity for verification: it is what a
    # syndicate card is matched against. Write-once, because a learner who could edit
    # it after verifying could point a verified account at someone else. Fourteen ASCII
    # digits — Arabic-Indic input is converted rather than refused.
    if "national_id" in data:
        digits = only_digits(data.get("national_id"))
        if user.national_id and digits != user.national_id:
            errors["national_id"] = ["locked"]
        elif not user.national_id:
            decoded, why = parse_national_id(digits)
            if not decoded:
                errors["national_id"] = [why or "invalid"]
            elif User.query.filter(User.national_id == digits, User.id != user.id).first():
                # One person, one account: the card check downstream relies on this.
                errors["national_id"] = ["already_used"]
            else:
                user.national_id = digits

    # Specialties are picked, not typed: anything that is not a live category slug
    # would show up as a chip nobody can filter or browse by.
    if "specialties" in data:
        picked = data.get("specialties") or []
        if not isinstance(picked, list) or not all(isinstance(s, str) for s in picked):
            errors["specialties"] = ["invalid"]
        else:
            known = {c.slug for c in Category.query.all()}
            # dict.fromkeys: drop duplicates, keep the order the learner picked.
            cleaned = list(dict.fromkeys(s.strip() for s in picked if s.strip()))
            unknown = [s for s in cleaned if s not in known]
            if unknown:
                errors["specialties"] = ["unknown_category"]
            elif len(cleaned) > len(known):
                errors["specialties"] = ["too_many"]
            else:
                user.specialties = cleaned or None

    for field, limit in EDITABLE_PROFILE_FIELDS.items():
        if field not in data:
            continue
        value = data[field]
        if value is None:
            value = ""
        if not isinstance(value, str) or len(value.strip()) > limit:
            errors[field] = ["invalid"]
            continue
        cleaned = value.strip()
        if field == "name" and not cleaned:
            errors[field] = ["required"]      # an account with no name breaks the watermark too
            continue
        # Printed on certificates as the Arabic and the English spelling, so each has to be one.
        script = {"name_ar": certificate_names.ARABIC, "name_en": certificate_names.LATIN}.get(field)
        if script and cleaned and not certificate_names.spelled(cleaned, script):
            errors[field] = ["wrong_alphabet"]
            continue
        setattr(user, field, cleaned or None)
    if errors:
        return jsonify(error="validation", messages=errors), 422

    db.session.commit()
    return jsonify(user=_user_json(user))


@bp.post("/profile/image")
@jwt_required()
def upload_profile_image():
    """A learner's own avatar or cover. The target user is the caller — there is no
    user_id parameter, so this cannot be pointed at somebody else's profile."""
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401

    kind = (request.form.get("kind") or "avatar").lower()
    if kind not in ("avatar", "cover"):
        return jsonify(error="bad_kind"), 422

    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    ext = PROFILE_IMAGE_TYPES.get(f.mimetype)
    if not ext:
        return jsonify(error="unsupported_media_type", allowed=sorted(PROFILE_IMAGE_TYPES)), 415

    # Measure the stream rather than trusting Content-Length.
    f.stream.seek(0, os.SEEK_END)
    size = f.stream.tell()
    f.stream.seek(0)
    if size > PROFILE_IMAGE_MAX_BYTES:
        return jsonify(error="file_too_large", max_bytes=PROFILE_IMAGE_MAX_BYTES), 413

    folder = current_app.config["UPLOAD_IMAGE_DIR"]
    os.makedirs(folder, exist_ok=True)
    # The stored name is generated, never taken from the upload, so a crafted
    # filename cannot escape the folder or collide with someone else's file.
    name = f"u{user.id}_{kind}_{uuid.uuid4().hex[:8]}{ext}"
    f.save(os.path.join(folder, name))

    url = f"/api/v1/uploads/{name}"
    if kind == "avatar":
        user.avatar_url = url
    else:
        user.cover_url = url
    db.session.commit()
    return jsonify(user=_user_json(user), url=url), 201


@bp.post("/logout")
@jwt_required()
def logout():
    # ponytail: stateless logout — client discards tokens. Server-side revocation
    # (Redis JWT denylist + refresh rotation) lands in Phase 4 when Redis is wired.
    # If the client names its device, free that slot so a re-login elsewhere fits.
    device_id = (request.get_json(silent=True) or {}).get("device_id")
    if device_id:
        UserDevice.query.filter_by(user_id=int(get_jwt_identity()), device_id=device_id).delete()
        db.session.commit()
    return jsonify(status="logged_out")


# How long after Google vouched for someone the answer still counts as "they are here now".
# The token itself lives an hour, which is long enough to be picked up by somebody else.
GOOGLE_CONFIRMATION_SECONDS = 600


@bp.post("/password")
@jwt_required()
def set_password():
    """Set the caller's password, knowing the old one or not.

    There is no email to send a reset link from, so an account that has forgotten its
    password, or joined with Google and never had one, proves itself by confirming with the
    Google account linked to it. A signed-in session alone is not enough: that would let
    anyone at an unlocked browser take the account.

    Refusals are 403, never 401: every client reads a 401 as "signed out".
    """
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    body = request.get_json(silent=True) or {}
    new, current, credential = (v if isinstance(v := body.get(k), str) else ""
                                for k in ("new_password", "current_password", "credential"))
    if not 8 <= len(new) <= 128:
        return jsonify(error="validation", messages={"new_password": ["length"]}), 422

    if credential:
        try:
            claims = verify_id_token(
                credential, current_app.config.get("GOOGLE_OAUTH_CLIENT_IDS") or [])
        except GoogleAuthError as exc:
            return jsonify(error="invalid_google_token", reason=str(exc)), 403
        if not user.google_sub or claims["sub"] != user.google_sub:
            return jsonify(error="google_account_mismatch"), 403
        age = datetime.now(timezone.utc).timestamp() - int(claims.get("iat") or 0)
        if age > GOOGLE_CONFIRMATION_SECONDS:
            return jsonify(error="invalid_google_token", reason="stale"), 403
    elif not verify_password(user.password_hash, current):
        return jsonify(error="wrong_password"), 403

    user.password_hash = hash_password(new)
    user.tokens_valid_from = datetime.now(timezone.utc)
    push_notification(user.id, "security", "تم تغيير كلمة المرور",
                      "لو مش إنت اللي غيّرتها، تواصل معانا فوراً.")
    db.session.commit()
    # Every session ends with the old password, this one included, so it is handed new tokens.
    return jsonify(user=_user_json(user), **_tokens(user, get_jwt().get("device_id")))


@bp.delete("/account")
@jwt_required()
def delete_own_account():
    """Close the caller's own account. See services/account_deletion.py for what goes.

    `confirm: true` is required from everyone. An account with a password must also
    re-enter it, so a phone left unlocked is not enough. A Google-only account has no
    password to ask for; for it the signed-in session and the confirmation are the proof.
    """
    from ...services.account_deletion import delete_account, may_self_delete

    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401
    if not may_self_delete(user):
        return jsonify(error="staff_account"), 403
    body = request.get_json(silent=True) or {}
    if body.get("confirm") is not True:
        return jsonify(error="confirmation_required"), 422
    if user.password_hash and not verify_password(user.password_hash, body.get("password") or ""):
        # 403, not 401: every client reads a 401 as "signed out" and drops the session,
        # which is the wrong answer to a mistyped password.
        return jsonify(error="wrong_password"), 403
    delete_account(user)
    return jsonify(status="deleted")


@bp.get("/devices")
@jwt_required()
def list_devices():
    uid = int(get_jwt_identity())
    user = db.session.get(User, uid)
    used, allowed, resets_at = device_swaps.allowance(user)
    pending = DeviceSwapRequest.query.filter_by(user_id=uid, status="pending").first()
    return jsonify(devices=_grouped_devices(uid), max_devices=UserDevice.limit_for(user),
                   swaps_used=used, swaps_allowed=allowed,
                   swaps_reset_at=resets_at.isoformat() if resets_at else None,
                   swap_request=pending.to_dict() if pending else None)


@bp.post("/devices/swap-requests")
@jwt_required()
def request_device_swap():
    """Ask an admin to free a slot once the self-service swap is spent."""
    uid = int(get_jwt_identity())
    user = db.session.get(User, uid)
    if device_swaps.may_swap(user):
        # Nothing to ask for; sending them back to the button is kinder than a queue.
        return jsonify(error="swap_still_available"), 409
    existing = DeviceSwapRequest.query.filter_by(user_id=uid, status="pending").first()
    if existing:
        return jsonify(request=existing.to_dict()), 200
    body = request.get_json(silent=True) or {}
    row = DeviceSwapRequest(user_id=uid, reason=(body.get("reason") or "").strip()[:500])
    db.session.add(row)
    db.session.flush()
    for admin in User.query.filter_by(role="admin", is_active=True).all():
        push_notification(admin.id, "devices", "طلب تغيير جهاز",
                          f"{user.name} ({user.email}) طلب تغيير جهاز.")
    db.session.commit()
    return jsonify(request=row.to_dict()), 201


@bp.post("/device-reset-requests")
def request_device_reset():
    """Ask an admin to reset this account's devices, from the sign-in refusal.

    Someone the cap keeps out of every device has no session, so the swap request above is
    out of reach for them (client, 2026-12-19: a vet whose one phone counted twice). The
    proof of identity is the token the refusal handed over after checking the password or
    the Google account. A pending request of either kind is returned rather than repeated.
    """
    body = request.get_json(silent=True) or {}
    token = body.get("request_token")
    try:
        data = _device_request_tokens().loads(
            token if isinstance(token, str) else "", max_age=DEVICE_REQUEST_TOKEN_SECONDS)
        user = db.session.get(User, int(data["uid"]))
    except (BadSignature, KeyError, TypeError, ValueError):
        return jsonify(error="invalid_request_token"), 403
    if not user or not user.is_active:
        return jsonify(error="invalid_request_token"), 403
    if len(UserDevice.groups_for(user.id)) < UserDevice.limit_for(user):
        # A slot has freed up since the refusal; signing in again is all it takes.
        return jsonify(error="not_at_limit"), 409
    existing = DeviceSwapRequest.query.filter_by(user_id=user.id, status="pending").first()
    if existing:
        return jsonify(request=existing.to_dict()), 200
    reason = body.get("reason") if isinstance(body.get("reason"), str) else ""
    row = DeviceSwapRequest(user_id=user.id, kind="reset", reason=reason.strip()[:500],
                            device_label=(request.headers.get("User-Agent") or "")[:160])
    db.session.add(row)
    db.session.flush()
    for admin in User.query.filter_by(role="admin", is_active=True).all():
        push_notification(admin.id, "devices", "طلب إعادة تعيين الأجهزة",
                          f"{user.name} ({user.email}) وصل للحد الأقصى من الأجهزة ومش قادر يدخل.")
    db.session.commit()
    return jsonify(request=row.to_dict()), 201


@bp.delete("/devices/<int:did>")
@jwt_required()
def remove_device(did):
    uid = int(get_jwt_identity())
    user = db.session.get(User, uid)
    dev = UserDevice.query.filter_by(id=did, user_id=uid).first()
    if not dev:
        return jsonify(error="not_found"), 404
    # One self-service swap per window. Beyond that an admin decides, because a learner
    # who keeps freeing slots is how one account ends up serving several people.
    if not device_swaps.may_swap(user):
        used, allowed, resets_at = device_swaps.allowance(user)
        return jsonify(error="device_swap_limit_reached", used=used, allowed=allowed,
                       resets_at=resets_at.isoformat() if resets_at else None), 403
    # The list shows machines, so removing one frees the whole machine — every browser
    # signed in on it. Deleting a single browser row would leave the slot occupied and
    # the user still blocked.
    freed = [row for row in UserDevice.query.filter_by(user_id=uid).all() if row.group == dev.group]
    for row in freed:
        db.session.delete(row)
    device_swaps.record_swap(user)
    db.session.commit()
    used, allowed, resets_at = device_swaps.allowance(user)
    return jsonify(deleted=did, browsers_removed=len(freed), swaps_used=used,
                   swaps_allowed=allowed,
                   swaps_reset_at=resets_at.isoformat() if resets_at else None)


# ------------------------- national ID card (private) -------------------------

@bp.post("/national-id")
@jwt_required()
def upload_national_id():
    """Read the learner's national ID from a photo of their card and record both.

    The image is evidence, so it is stored with the verification documents rather than
    in the public uploads folder — it is served back only to its owner and to admins.
    """
    from ...services.instapay_ocr import extract_text
    from ...services.vet_card import read_national_id

    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        return jsonify(error="invalid_user"), 401

    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(error="file_required"), 400
    ext = PROFILE_IMAGE_TYPES.get(f.mimetype)
    if not ext:
        return jsonify(error="unsupported_media_type", allowed=sorted(PROFILE_IMAGE_TYPES)), 415
    f.stream.seek(0, os.SEEK_END)
    if f.stream.tell() > PROFILE_IMAGE_MAX_BYTES:
        return jsonify(error="file_too_large", max_bytes=PROFILE_IMAGE_MAX_BYTES), 413
    f.stream.seek(0)
    if attempts.exceeded("document", user.id):
        return jsonify(error="too_many_requests"), 429
    attempts.note("document", user.id)

    try:
        decoded = read_national_id(extract_text(f))
    except Exception:  # noqa: BLE001 — a Vision outage is not a validation failure
        current_app.logger.exception("vision failed reading a national ID card")
        return jsonify(error="ocr_unavailable"), 503
    if not decoded:
        return jsonify(error="national_id_unreadable"), 422

    number = decoded["national_id"]
    # Already on file: the photo has to be of that same person, which is what makes
    # the image evidence rather than decoration.
    if user.national_id and number != user.national_id:
        return jsonify(error="does_not_match_profile"), 422
    if User.query.filter(User.national_id == number, User.id != user.id).first():
        return jsonify(error="already_used"), 409

    folder = os.path.join(current_app.config["BAYTARIAN_DOC_DIR"], str(user.id))
    os.makedirs(folder, exist_ok=True)
    # Generated name: a crafted filename must not escape the folder.
    path = os.path.join(folder, f"nid_{uuid.uuid4().hex[:8]}{ext}")
    f.stream.seek(0)
    f.save(path)

    user.national_id = number
    user.national_id_image = path
    db.session.commit()
    return jsonify(user=_user_json(user), national_id=number, born=decoded["born"],
                   governorate=decoded["governorate"]), 201


@bp.get("/national-id/image")
@jwt_required()
def my_national_id_image():
    """The owner's own card image. There is no user_id parameter, so this cannot be
    pointed at anybody else's."""
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.national_id_image or not os.path.exists(user.national_id_image):
        return jsonify(error="not_found"), 404
    return send_file(os.path.abspath(user.national_id_image))
