# 43 - The player cannot be captured on iPhone

**Status:** built on `feat/ios-apple-sign-in`, 2026-12-17. Needs a screenshot on a real
iPhone before it is believed.

| On iPhone | Self-hosted video | VdoCipher video |
|---|---|---|
| Screenshot | black (new), and reported | black (new), and reported |
| Screen recording, mirroring | black (new); pauses, covers, reports | the same |
| Sound in a recording | none, because playback pauses | the same |
| Moving watermark | name, email, phone if given, account id | drawn by VdoCipher |
| Two devices, one stream, expiring link | server, as on Android | the same |
| DRM | none anywhere; AES-128 and a signed link | FairPlay only once the account has Apple's certificate |

Before this, an iPhone screenshot of a lesson came out clear, while the notes to App Review
said it came out black.

`ios/Runner/CaptureGuard.swift` moves the window inside a secure text field's layer, which
iOS leaves out of captures, for as long as the player is open. Apple documents the field,
not this use of it, so it is written to step aside if iOS ever changes, and it should be
tried on each new iOS version. It applies to the player only, like FLAG_SECURE on Android.

## Acceptance check

- [x] Simulator, iOS 26.5: the app stays visible to the viewer with it on, off, and on again.
- [ ] iPhone: a screenshot in the player is black, for a self-hosted and a VdoCipher video;
  one on the home page is normal, also after leaving the player.
- [ ] iPhone: starting a recording pauses the lesson and covers it.
- [ ] iPhone: a VdoCipher video plays at all (39, 40, 27, 28 are free ones).
