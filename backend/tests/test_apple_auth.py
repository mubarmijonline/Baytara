"""Sign in with Apple: who it lets in, whose account it opens, and undoing it.

Tokens here are really signed and really verified; only the fetch of Apple's public key and
the two calls to Apple's token service are replaced.
"""
import hashlib
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app import create_app
from app.config import BaseConfig
from app.extensions import db
from app.models import User
from app.services import apple_auth

BUNDLE = "app.baytara.test"
APPLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
NONCE = "one-time-value"


def _token(key=APPLE_KEY, **overrides):
    now = int(time.time())
    claims = {"iss": "https://appleid.apple.com", "aud": BUNDLE, "sub": "apple-1",
              "iat": now, "exp": now + 600, "email": "Vet@Example.test",
              "email_verified": "true",
              "nonce": hashlib.sha256(NONCE.encode()).hexdigest(), **overrides}
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key,
                      algorithm="RS256", headers={"kid": "k1"})


@pytest.fixture
def app(tmp_path, monkeypatch):
    signing = ec.generate_private_key(ec.SECP256R1())
    key_file = tmp_path / "AuthKey.p8"
    key_file.write_bytes(signing.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    config = type("AppleConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'apple.sqlite'}", "TESTING": True,
        "APPLE_BUNDLE_IDS": [BUNDLE], "APPLE_TEAM_ID": "TEAM", "APPLE_KEY_ID": "KEY",
        "APPLE_PRIVATE_KEY_FILE": str(key_file)})
    app = create_app(config)
    monkeypatch.setattr(apple_auth._keys, "get_signing_key_from_jwt",
                        lambda token: SimpleNamespace(key=APPLE_KEY.public_key()))
    sent = []

    def post(url, data, timeout):
        claims = jwt.decode(data["client_secret"], signing.public_key(), algorithms=["ES256"],
                            audience="https://appleid.apple.com")
        assert (claims["iss"], claims["sub"]) == ("TEAM", BUNDLE)
        sent.append((url.rsplit("/", 1)[1], data))
        return SimpleNamespace(raise_for_status=lambda: None,
                               json=lambda: {"refresh_token": "apple-refresh"})

    monkeypatch.setattr(apple_auth.requests, "post", post)
    app.apple_calls = sent
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


def _sign_in(client, token=None, device="iphone", **body):
    return client.post("/api/v1/auth/apple", json={
        "identity_token": token or _token(), "nonce": NONCE, "device_id": device, **body})


def test_first_sign_in_creates_the_account_and_the_next_reuses_it(app):
    client = app.test_client()
    first = _sign_in(client, name="Dr Vet")
    assert first.status_code == 201
    user = first.get_json()["user"]
    assert (user["name"], user["email"], user["has_password"]) == (
        "Dr Vet", "vet@example.test", False)

    # Apple sends the name once, and may leave the address out later: the subject is enough.
    again = _sign_in(client, _token(email=None, email_verified=None), name="Somebody Else")
    assert again.status_code == 200
    assert (again.get_json()["user"]["id"], again.get_json()["user"]["name"]) == (
        user["id"], "Dr Vet")


def test_it_opens_the_account_that_already_has_the_address(app):
    client = app.test_client()
    made = client.post("/api/v1/auth/register", json={
        "name": "Buyer", "email": "vet@example.test", "password": "secret12",
        "device_id": "iphone"}).get_json()["user"]
    joined = _sign_in(client, name="Other Name")
    assert joined.status_code == 200
    body = joined.get_json()["user"]
    assert (body["id"], body["name"], body["has_password"]) == (made["id"], "Buyer", True)
    assert User.query.count() == 1


def test_a_hidden_address_is_a_separate_account(app):
    client = app.test_client()
    client.post("/api/v1/auth/register", json={
        "name": "Buyer", "email": "vet@example.test", "password": "secret12"})
    hidden = _sign_in(client, _token(email="abc@privaterelay.appleid.com"))
    assert hidden.status_code == 201
    assert User.query.count() == 2


@pytest.mark.parametrize("token,reason", [
    (lambda: _token(aud="someone.elses.app"), "audience_mismatch"),
    (lambda: _token(iss="https://evil.test"), "invalid_token"),
    (lambda: _token(exp=int(time.time()) - 60), "invalid_token"),
    (lambda: _token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048)),
     "invalid_token"),
    (lambda: _token(nonce="replayed"), "nonce_mismatch"),
    (lambda: _token(nonce=None), "nonce_mismatch"),
    (lambda: _token(email_verified="false"), "email_missing"),
    (lambda: "not-a-token", "invalid_token"),
])
def test_anything_apple_did_not_issue_for_this_sign_in_is_refused(app, token, reason):
    client = app.test_client()
    client.post("/api/v1/auth/register", json={
        "name": "Buyer", "email": "vet@example.test", "password": "secret12"})
    refused = _sign_in(client, token())
    assert (refused.status_code, refused.get_json().get("reason")) == (401, reason)
    assert User.query.filter(User.apple_sub.isnot(None)).count() == 0


def test_deleting_the_account_undoes_the_link_at_apple(app):
    client = app.test_client()
    signed_in = _sign_in(client, authorization_code="code-1").get_json()
    assert User.query.one().apple_refresh_token == "apple-refresh"
    gone = client.delete("/api/v1/auth/account", json={"confirm": True},
                         headers={"Authorization": f"Bearer {signed_in['access_token']}"})
    assert gone.status_code == 200, gone.get_json()
    assert [(path, data.get("code") or data.get("token")) for path, data in app.apple_calls] == [
        ("token", "code-1"), ("revoke", "apple-refresh")]
    user = User.query.one()
    assert user.apple_sub is None and user.apple_refresh_token is None
    assert _sign_in(client).status_code == 201, "the same Apple ID may start again"


def test_apple_being_down_never_blocks_signing_in_or_deleting(app, monkeypatch):
    def broken(*args, **kwargs):
        raise apple_auth.requests.ConnectionError

    monkeypatch.setattr(apple_auth.requests, "post", broken)
    client = app.test_client()
    signed_in = _sign_in(client, authorization_code="code-1")
    assert signed_in.status_code == 201
    assert client.delete(
        "/api/v1/auth/account", json={"confirm": True},
        headers={"Authorization": f"Bearer {signed_in.get_json()['access_token']}"},
    ).status_code == 200


def test_it_is_off_until_it_is_configured(app):
    client = app.test_client()
    assert client.get("/api/v1/auth/apple-config").get_json() == {"enabled": True}
    app.config["APPLE_BUNDLE_IDS"] = []
    assert client.get("/api/v1/auth/apple-config").get_json() == {"enabled": False}
    assert _sign_in(client).status_code == 503
