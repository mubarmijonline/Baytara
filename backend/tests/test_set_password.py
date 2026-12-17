"""Setting a password from the profile page: by the old one, or by confirming with Google.

Asked for on 2026-12-17: an owner who signs in with Google had forgotten the password, the
iPhone app takes only a password, and there was no way to set a new one.
"""
import time

import pytest

from app import create_app
from app.config import BaseConfig
from app.extensions import db
from app.models import Notification, User

EMAIL, OLD, NEW = "vet@example.test", "old-secret", "new-secret-1"


@pytest.fixture
def client(tmp_path, monkeypatch):
    config = type("PasswordConfig", (BaseConfig,), {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'p.sqlite'}", "TESTING": True,
        "GOOGLE_OAUTH_CLIENT_IDS": ["web-client"]})
    app = create_app(config)

    def verify(credential, *args, **kwargs):
        # The credential names the Google account and how old the confirmation is.
        sub, _, age = credential.partition(":")
        if sub == "forged":
            raise ValueError
        return {"aud": "web-client", "sub": sub, "email": EMAIL, "email_verified": True,
                "name": "Vet", "iat": int(time.time()) - int(age or 0)}

    monkeypatch.setattr("app.services.google_auth.id_token.verify_oauth2_token", verify)
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()


def _register(client):
    return client.post("/api/v1/auth/register", json={
        "name": "Vet", "email": EMAIL, "password": OLD}).get_json()


def _google(client):
    return client.post("/api/v1/auth/google", json={"credential": "mine"}).get_json()


def _set(client, session, new=NEW, **proof):
    return client.post("/api/v1/auth/password", json={"new_password": new, **proof},
                       headers={"Authorization": f"Bearer {session['access_token']}"})


def _login(client, password):
    return client.post("/api/v1/auth/login",
                       json={"email": EMAIL, "password": password}).status_code


def test_the_old_password_sets_a_new_one(client):
    session = _register(client)
    assert _set(client, session, current_password=OLD).status_code == 200
    assert (_login(client, NEW), _login(client, OLD)) == (200, 401)
    assert Notification.query.filter_by(type="security").count() == 1


def test_a_forgotten_password_is_replaced_by_confirming_with_google(client):
    _register(client)
    session = _google(client)
    assert session["user"]["has_password"] and session["user"]["has_google"]
    assert _set(client, session, credential="mine").status_code == 200
    assert (_login(client, NEW), _login(client, OLD)) == (200, 401)


def test_a_google_account_gets_its_first_password_and_keeps_google(client):
    session = _google(client)
    assert session["user"]["has_password"] is False
    changed = _set(client, session, credential="mine")
    assert changed.get_json()["user"]["has_password"] is True
    assert _login(client, NEW) == 200
    assert _google(client)["user"]["id"] == session["user"]["id"]


@pytest.mark.parametrize("proof,error", [
    ({}, "wrong_password"),
    ({"current_password": "guess"}, "wrong_password"),
    ({"credential": "somebody-else"}, "google_account_mismatch"),
    ({"credential": "forged"}, "invalid_google_token"),
    ({"credential": "mine:3000"}, "invalid_google_token"),
    # Google's word is checked when offered, whatever else comes with it.
    ({"credential": "somebody-else", "current_password": OLD}, "google_account_mismatch"),
])
def test_a_session_without_proof_changes_nothing(client, proof, error):
    _register(client)
    refused = _set(client, _google(client), **proof)
    assert (refused.status_code, refused.get_json()["error"]) == (403, error)
    assert (_login(client, OLD), _login(client, NEW)) == (200, 401)


def test_google_proves_nothing_for_an_account_it_is_not_linked_to(client):
    session = _register(client)
    refused = _set(client, session, credential="mine")
    assert refused.get_json()["error"] == "google_account_mismatch"


def test_an_account_with_no_password_is_not_opened_by_an_empty_one(client):
    session = _google(client)
    assert _set(client, session, current_password="").status_code == 403
    assert User.query.one().password_hash is None


@pytest.mark.parametrize("new", ["", "short77", "x" * 129, None])
def test_the_new_password_follows_the_sign_up_rule(client, new):
    session = _register(client)
    assert _set(client, session, new=new, current_password=OLD).status_code == 422


def test_it_needs_a_session(client):
    assert client.post("/api/v1/auth/password", json={"new_password": NEW}).status_code == 401
