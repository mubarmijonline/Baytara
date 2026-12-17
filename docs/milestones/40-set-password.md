# 40 - Set a new password from the website profile

**Status:** live, 2026-12-17 (main 7b75010). A real change on the live site is not yet tried.

## Why

There was no way to change or reset a password anywhere, and no email sender to build a
reset link on. It surfaced when the owner, who signs in with Google, could not enter the
iPhone app, which takes only a password for now. Every customer who forgot theirs, or joined
with Google and never had one, was in the same place.

## What it does

Website > profile > Settings > Password. Type the new password, and prove it is you with
either the current password or the Google account linked to this one. Then the email and
that password work on the website and in the app. An account that had no password gets one;
Google keeps working.

A signed-in session alone is not enough, so an unlocked browser is not a way to take an
account. Google's confirmation is accepted for ten minutes. The account gets a security
notification. Other signed-in devices stay signed in; they are managed under Devices.

**Not covered:** an account that forgot its password and has no linked Google. That needs an
email sender, or an admin.

## How

`POST /auth/password` with `new_password` and `current_password` or `credential`. Refusals
are 403, because every client reads a 401 as signed out. `has_google` joins `has_password`
in the user payload. No migration. The form is `components/PasswordSection.jsx`.

## Acceptance check

- [x] `backend/tests/test_set_password.py`, `frontend/web/src/pages/set-password.test.jsx`;
  web suite 125 passed.
- [x] Looked at in Arabic and English, desktop and phone width.
- [ ] Live: a Google account sets a password and signs in with it on the iPhone app.
