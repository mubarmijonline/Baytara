# 36 - A branded video player, the logo as the loading sign, and play in one press

**Status:** website deployed 2026-12-16; the app with 1.0.3 (22).

## Why

The client and Omar, 2026-12-15: the app's player looked plain, loading showed Material's
spinner, and on both the website and the app a lesson needed two presses of play.

## What changed

### Loading
- The Baytara mark traced to vector loops (`mobile_app/tool/brand/trace_mark.py` from
  `assets/brand/mark_white.png`, under 1% of pixels off) and drawn by `BrandMarkPainter`.
- `BrandLoader`: the pages swing open from the spine, the face pieces come in, a gold light
  crosses the mark, the book closes. Fits its box, one colour, still under reduced motion.
  It replaces every indeterminate spinner in the app (the verification upload keeps its
  percentage, and Google's button keeps Google's spinner).
- `BrandRefresh` replaces all pull-to-refresh: the book opens with the finger. The disc is
  shown only in drag, armed, snap and refresh, and reset on canceled and done (the Loay app's
  stuck-disc bug).
- The splash starts from the still mark at the native image's size, then animates.

### The app's player (self-hosted lessons)
- Branded controls: tap zones beside the buttons with double-tap skip of 10 s, centre
  buttons with a gold-ringed play, a 44 px seek bar that seeks once on release and shows the
  target time, a speed menu (remembered for the session), and a full-screen button that is
  always on screen. Controls hide after 4 s of playback, never while paused, dragging or in
  the menu. Controls run left to right in Arabic too, like the seek bar.
- Plays as soon as it is ready, after the resume seek. Pauses when the app leaves the
  foreground. Disposed after the frame on leaving. "Try again" resumes from the last
  position.
- The screen stays awake while the lesson is open (alongside FLAG_SECURE on Android, the idle
  timer on iOS). `wakelock_plus` was not used: it conflicts with share_plus on win32.
- Unchanged: the capture guard, the moving watermark (now drawn above the controls), the
  capture pause and telemetry.

### Play in one press
- App, VdoCipher lessons: `EmbedInfoOptions(startPosition:, autoplay: true)` instead of a
  seek once the duration was known, which interrupted VdoCipher's autoplay.
- Website: the video page fetches the playback session on the first press, then the player
  now starts by itself (`autoPlay`). On the course page a lesson picked on the page starts by
  itself; the one the page opened on waits for a tap.

## Acceptance check

- [x] App: analyze clean, 299 tests (loader loop, whole frame, pull frame, small box,
  reduced motion). Website: 120 tests.
- [ ] On a phone: loader on the splash and lists, pull to refresh, player controls, full
  screen, one press to play.
- [ ] Website live: a lesson starts on the first press on the video page.
