"""Sign in with Apple: verify the identity token the iPhone app hands us.

The signature is checked against Apple's published keys; the audience is the app's bundle
id and the nonce is the one this sign-in generated, so a token captured elsewhere cannot be
replayed here.

Apple also wants the link undone when the account is deleted (App Store 5.1.1(v)), which
takes a refresh token, which takes a signing key from the developer account. Without that
key sign-in still works and the revocation is skipped, with a warning in the log.
"""
import hashlib
import time

import jwt
import requests
from flask import current_app

ISSUER = "https://appleid.apple.com"
_TIMEOUT = 5
# Keeps Apple's keys between sign-ins and refetches for a key id it has not seen.
_keys = jwt.PyJWKClient(f"{ISSUER}/auth/keys", cache_keys=True, timeout=_TIMEOUT)


class AppleAuthError(Exception):
    """Raised with a short machine-readable reason (never shown verbatim)."""


def verify_identity_token(token, bundle_ids, raw_nonce):
    """Return the verified claims dict, or raise AppleAuthError."""
    if not bundle_ids:
        raise AppleAuthError("apple_not_configured")
    try:
        key = _keys.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=bundle_ids,
                            issuer=ISSUER, leeway=10,
                            options={"require": ["exp", "iat", "sub", "aud", "iss"]})
    except jwt.InvalidAudienceError as exc:
        raise AppleAuthError("audience_mismatch") from exc
    except Exception as exc:  # bad signature, expired, unreachable keys, malformed
        raise AppleAuthError("invalid_token") from exc
    if not raw_nonce or claims.get("nonce") != hashlib.sha256(raw_nonce.encode()).hexdigest():
        raise AppleAuthError("nonce_mismatch")
    return claims


def verified_email(claims):
    """The address Apple vouches for, lowercased, or None. It may be a private relay."""
    email = (claims.get("email") or "").strip().lower()
    return email if email and claims.get("email_verified") in (True, "true") else None


def _client():
    """(client_id, client_secret) for Apple's token endpoints, or None when not set up."""
    cfg = current_app.config
    bundle_ids, team = cfg.get("APPLE_BUNDLE_IDS"), cfg.get("APPLE_TEAM_ID")
    key_id, path = cfg.get("APPLE_KEY_ID"), cfg.get("APPLE_PRIVATE_KEY_FILE")
    if not (bundle_ids and team and key_id and path):
        return None
    with open(path, encoding="utf-8") as fh:
        private_key = fh.read()
    now = int(time.time())
    secret = jwt.encode({"iss": team, "iat": now, "exp": now + 300, "aud": ISSUER,
                         "sub": bundle_ids[0]},
                        private_key, algorithm="ES256", headers={"kid": key_id})
    return bundle_ids[0], secret


def _call(path, **data):
    client = _client()
    if not client:
        return None
    response = requests.post(f"{ISSUER}/auth/{path}", timeout=_TIMEOUT, data={
        "client_id": client[0], "client_secret": client[1], **data})
    response.raise_for_status()
    return response


def refresh_token_for(authorization_code):
    """The token that lets us undo the link later, or None. Never blocks a sign-in."""
    if not authorization_code:
        return None
    try:
        response = _call("token", grant_type="authorization_code", code=authorization_code)
        return response.json().get("refresh_token") if response else None
    except Exception:
        current_app.logger.warning("apple: could not exchange the authorization code",
                                   exc_info=True)
        return None


def revoke(refresh_token):
    """Undo the link at Apple's end. Never blocks an account deletion."""
    try:
        done = bool(refresh_token) and _call("revoke", token=refresh_token,
                                             token_type_hint="refresh_token") is not None
    except Exception:
        current_app.logger.warning("apple: revoke failed", exc_info=True)
        return
    if not done:
        current_app.logger.warning("apple: account deleted without revoking (no token or key)")
