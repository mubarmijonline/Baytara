# 39 - Sign in with Apple, and Google beside it, on iPhone

**Status:** built and tested on `feat/ios-apple-sign-in`, 2026-12-17. Off until set up: both
buttons stay hidden. Not merged, not deployed.

## Why

The iPhone app offered email and password only. Anyone who joined with Google has no
password, so on iPhone they could not reach the courses they bought (found by the owner on
the first xtool install). Google alone is not allowed there: Guideline 4.8 wants an
equivalent private login beside it, which is Sign in with Apple.

## What it does

- "Continue with Apple", then "Continue with Google", above the form. Apple appears when
  the server has `APPLE_BUNDLE_IDS`; Google on iOS appears only when Apple does and
  `kGoogleIosClientId` is set. Android is unchanged.
- Apple joins the account with the same verified address, or makes a new one. Hiding the
  address makes a separate, empty account, so the screen says to choose Share My Email.
- Deleting an account revokes Apple's token, which Apple requires. It needs the signing key
  below; without it deletion still works and the log carries a warning.
- The onboarding line about free content now speaks of verification only (iOS).

## How

`services/apple_auth.py` checks signature, issuer, audience and nonce. `POST /auth/apple`
and `POST /auth/google` share `_federated_login`. Migration `c6f1b4e8a2d7` adds
`users.apple_sub` and `users.apple_refresh_token`. On the phone,
`ios/Runner/AppleSignIn.swift` is one channel, so Android gains no native code.

## Set up, in order

1. Apple developer portal: App ID `app.baytara.app` > enable **Sign in with Apple**. Then
   regenerate the App Store profile, or signing fails on the new entitlement.
2. Same portal: Keys > new key with Sign in with Apple, primary App ID `app.baytara.app`.
   Keep the `.p8`, its key id and the team id.
3. Google Cloud project `graceful-castle-344401`: Clients > create, type **iOS**, bundle id
   `app.baytara.app`.
4. Code: the iOS client id in `kGoogleIosClientId` and its reversed form as a URL scheme in
   `ios/Runner/Info.plist` (a test fails if only one is there).
5. Server `.env`: `APPLE_BUNDLE_IDS=app.baytara.app`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`,
   `APPLE_PRIVATE_KEY_FILE`; add the iOS client id to the end of `GOOGLE_OAUTH_CLIENT_IDS`
   (the web one stays first). `flask db upgrade`, then restart, with no video processing.

Sign in with Apple needs the paid membership, so it is tested through TestFlight. An xtool
install signed with a free Apple ID shows the button, and it fails.

## Acceptance check

- [x] Backend: `tests/test_apple_auth.py`, with the existing auth and deletion tests.
- [x] App: `test/apple_sign_in_test.dart`.
- [ ] The Swift compiles and the button draws (GitHub build and simulator shot).
- [ ] TestFlight: Apple and Google each open an existing buyer's account and its courses.
- [ ] Deleting an Apple account removes Baytara from the phone's Sign in with Apple list.
