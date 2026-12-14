# 35 - Android release 1.0.2

**Status:** bundle built and verified 2026-12-14; not uploaded to Play yet.

## Goal

Fix what the first phone test of 1.0.1 turned up, and send the result to Google Play.

## What changed

- **Back** no longer closes the app from a tab or from sign-in. It goes to Home, and from Home
  the app goes to the background with its state kept, so reopening it does not reload
  (`lib/router/back_button.dart`). Two causes: the tab shell told Android there was nothing to
  pop, and finishing the activity destroyed the Flutter engine.
- **Language** can be switched without an account: on the tour, on sign-in and on Home.
  Content from the server is refetched in the new language straight away.
- **Sign-in** puts Continue with Google first, then email and password. The button follows
  Google's light button, Roboto label included. A cancel is silent; a real failure says so,
  with Google's code.
- **Launcher icon:** the fox in `icon.png` is a transparent cut-out, so the launcher's dark
  ground showed through it, inside a second square. The adaptive icon is now a white mark on
  brand blue, full bleed, with a themed (monochrome) version.
- **Splash:** one blue screen with the mark, drawn the same by Android and by Flutter. No
  spinner unless the start takes more than two seconds.
- **One account per email:** Google joins the account that already has the address. This was
  already how the server worked; `test_auth.py` now pins it. Registering an address that
  belongs to a Google account stays refused, because registering does not prove ownership.

## Google sign-in: open, outside the code

The test phone fetched `/auth/google-config` and never reached `/auth/google`: Google refuses
before there is a token to send. Project `graceful-castle-344401` needs an **Android** OAuth
client, package `app.baytara.app`, for each app signing SHA-1 Play uses:

- `C4:57:90:C0:62:04:7B:21:14:F6:26:63:37:F0:DD:31:03:A6:C8:D2` (current)
- `77:10:A4:16:22:5B:66:49:DF:04:0C:03:45:6E:68:E9:01:84:EA:24` (previous)

No new build is needed once they exist.

## Acceptance check

- [x] `flutter analyze` clean, `flutter test` passes (294), `tests/test_auth.py` passes (10).
- [x] Bundle `1.0.2+21` signed with the upload key; in the draft GitHub release `v1.0.2-21`.
- [ ] Accepted by Play Console and sent for review.
- [ ] On a real phone: back, language switch, icon, splash.
- [ ] On a real phone: Google sign-in, after the OAuth clients are registered.
