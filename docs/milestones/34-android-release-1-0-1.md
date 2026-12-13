# 34 - Android release 1.0.1

**Status:** in internal testing on Google Play since 2026-12-13; production still has 1.0.0.

## Goal

Ship to Google Play everything built in the app since the store version (1.0.0, updated
2026-11-20), on top of the store-release work that was still sitting in PR #4.

## What this release carries

- From `feat/mobile-store-release` (PR #4, 2026-10-24), never merged until now: release
  signing from `android/key.properties`, website-only enrolment on every platform, the
  AppCompat theme the VdoCipher player needs on Android 12 and later, public privacy and
  certificate pages, `codemagic.yaml`, and the store listing texts and graphics.
- From main since then: the sonar calculator, phone codes for the whole region, the resume
  fix, Google's own sign-in button, the new end of onboarding, and one phone counting as one
  device (milestone 33).

## Version

`1.0.1+20`. The version code only has to be higher than the last one on Play; the gap is
deliberate and harmless.

## Known, not part of this release

- The iPhone build under review lists free content only. That code is not on GitHub (seen in
  the server logs as `access_type=free,vet_free`), so it must be pushed before anyone else
  builds iOS.
- Google sign-in in the Play version needs an Android OAuth client holding the SHA-1 of
  Play's app signing key. Until it exists the button is shown and the sign-in fails.

## Acceptance check

- [x] `flutter analyze` clean, `flutter test` passes on the merged code (282 tests).
- [x] The bundle is signed with the Baytara upload key (SHA-1 0F:4A:A8:...:F2:BE, the one Play Console shows).
- [x] Play Console accepts the bundle; released to internal testing (2026-12-13).
- [ ] Promoted to production after the phone check below.
- [ ] On a tester's phone: email and Google sign-in, a video and the calculator work on a real Android phone, and
  the app and Chrome on that phone show as one device.
