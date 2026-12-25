# 49 - Paid lessons did not open in the Android app

**Status:** server half live 2026-12-25. The fix itself ships in 1.0.6 (25), not built for the store yet.

The client gave three accounts free access (2026-12-24). They were enrolled and notified, but the
lessons did not open.

## Cause

Not the free access. The three enrolments are active and the server allowed every attempt. The
Android app's protected player (VdoCipher) refused to load any video:

- `vdocipher_flutter` 2.8.5 is built on Media3 1.8 and refuses any other major.minor (VdoCipher
  error 1203, "Media3 Not Found or Version Mismatch").
- `video_player`, which plays the free self-hosted lessons, asks for Media3 1.9.2, and Gradle picks
  the highest. The shipped 1.0.4 (23) bundle carries 1.9.2 and the check that rejects it.
- So paid lessons failed for everyone in the app, bought or granted, and free lessons played.
- Nobody saw it on the server: the app dropped a player error that came before the video had a
  duration, and the server refused one.

## Change

- Android: Media3 is held at 1.8.0 in every module (`mobile_app/android/build.gradle.kts`), so
  `video_player` is compiled against it too. `test/media3_version_test.dart` fails if the VdoCipher
  plugin is raised without checking the pair.
- App and server: a load failure is sent and kept with its code. The session stays open, because the
  player offers a retry on the same one.

## Known limits

- Phones with 1.0.5 or older cannot play paid lessons until they update. Until then: Edge on a
  Windows computer.
- Nothing here changes the iPhone app: Media3 is Android only.

## Acceptance check

- [x] Suites: backend 1576, app 335 (analyze clean).
- [x] A release bundle built from this change carries Media3 1.8.0 in all 15 modules, which is what the
  player's check asks for.
- [ ] A granted account and a bought one play a paid lesson, and a free lesson still plays, on a
  phone with 1.0.6.
