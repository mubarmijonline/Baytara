# 43 - Device reset request from the sign-in refusal, and app-only video on phones

**Status:** live 2026-12-20 (merge ced3c11). The app half ships with the next Android build.

## Why (client, 2026-12-19)

A vet (account 228) who only ever used one phone was refused in the app and then in the
phone's browser: "device limit reached". He could not remove a device, because removing one
and asking an admin both need a session, and the limit kept him out of every session. The
client agreed with Omar: offer the request right on the refusal, and he approves it.

By the time this was built the account had no device rows left (cleared from the admin
side), so he can sign in already.

Same day: paid content on phones should play in the app only, and computers stay on Edge.

## What changed

- **Refusal carries a request token.** `device_limit_reached` (password and Google sign-in)
  now includes `request_token`, signed with the app secret under its own salt and good for an
  hour, and `reset_request` when one is already waiting. Minted only after the credential
  check, so holding it proves what signing in would have. It is not a JWT and opens nothing
  else.
- **`POST /auth/device-reset-requests`**, no session: token plus an optional reason. Refused
  for a bad or expired token (403), or once a slot is free again (409 `not_at_limit`).
  Returns the waiting request instead of a second one. Notifies every admin.
- **Requests have a kind**: `swap` (inside the account, as before; approval buys one more swap)
  or `reset` (from the refusal; approval deletes the account's device rows). Admin list shows
  the kind, the asking device, and "Approve and clear devices" for a reset. Migration
  `c3e9a7d4f1b2` adds `kind` and `device_label` to `device_swap_requests`.
- **Website** `/auth` and **app** device-limit screen: the ask, an optional reason, and the
  sent / slot-freed / expired states. The app part ships with the next Android build.
- **App-only on phones**: the existing `mobile_requires_app` switch now applies to Android at
  once and to iPhone/iPad only when the new `ios_app_live` switch is on. The iPhone app is not
  in the App Store, and refusing Safari before it is would leave iPhone owners nowhere to
  watch what they paid for. Edge-only on Windows is the existing strict-browser switch.

## Lectures missing from the cattle course (client, Thursday)

Not a curriculum bug. Long lectures failed to process (one-hour limit, fixed in milestone 42)
and were re-uploaded. Course 17 now holds the intro and lectures 1 to 4, all processed and
published. Leftover "lecture 2" rows outside any course (48, 49, 50, 57) have no video.

## Acceptance check

- [x] Backend: device swap and limit tests (24), video capability and playback tests (12), full suite.
- [x] Website: `auth-device-reset.test.jsx` (3) and the full suite. Admin builds.
- [x] App: `flutter analyze` clean, `flutter test` (316).
- [x] Live: migration applied, API restarted, website and admin published.
- [x] Live: a refused sign-in returns the token (throwaway account, deleted after); a wrong password gets none; a forged token is refused.
- [ ] Live: a real request reaches the admin list and approval lets the sign-in through. Not sent on the live site, since it would notify the client about a fake account.
- [x] Live: `mobile_requires_app` on. `/video/capabilities` answers Android Chrome `app_required`
  (recommend app), the app shell allowed, Windows Edge allowed, Windows Chrome refused.

## Found while checking: iPhone has nowhere to watch paid video

`strict_browser_policy` (on since the client chose it) refuses iPhone Safari too, because
without the FairPlay certificate iOS is not hardware-protected. The iPhone app is not in the
App Store. So an iPhone owner cannot watch protected video anywhere today, and is told only
"browser not supported". This predates milestone 43; `ios_app_live` changes nothing until the
iPhone app is out. Raised with Omar for the client.

## Follow-up 2026-12-21: iPhone allowed through the strict rule

Omar's call, for now: `strict_refuses()` (utils.py) leaves iPhone and iPad browsers out of the
strict rule, so iPhone Safari plays paid video again (VdoCipher's own iOS encryption, no
hardware DRM). Computers stay on Edge, Android browsers on the app. When the iPhone app is
published, turning on `ios_app_live` sends iPhone browsers to the app.
