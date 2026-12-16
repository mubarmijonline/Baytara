# 37 - App feedback of 2026-12-16: the end of a lesson, retry everywhere, courses views

**Status:** API and admin deployed 2026-12-16; the app with 1.0.4 (23).

## What changed

- **End of a lesson.** The server closes a viewing session on `ended`, so the next event
  (pause, a skip back, play again) was refused as session_closed and the app showed a lock
  with "something unexpected went wrong". The app now notes the end and shows a finished
  panel with Watch again (a new session from the start) and Back. A closed session that
  was not an ending offers Try again; the lock is kept for access problems only.
- **Try again everywhere.** `core/design/ErrorState` (message, Try again, a compact variant
  for sections) on every screen that loads data.
- **Loader.** The book opened toward the right: the perspective was set after the move to
  the spine, so it projected toward the canvas corner. Now turned and projected about the
  spine.
- **Pull to refresh.** RefreshIndicator reports `drag` as soon as a scroll starts at the
  top, even downward, which flashed the disc. It shows only once the pull is real.
- **Player.** The shade over the video sat inside the safe-area padding and stopped short
  of the picture on every side; it now covers it edge to edge. Double-tap skip shows a soft
  half-disc on the tapped side, three arrows lighting toward the skip, and the total
  (10, 20, 30 seconds).
- **Instructors in English.** `users.name_en`, `headline_en`, `bio_en` (migration
  b8d3f1a6c2e9), shown for lang=en when set, Arabic otherwise; the profile carries
  `name_ar` and `name_en`. The app shows the other spelling under the name and titles the
  bio "About the instructor" (it said "About this course"). Editable in the admin portal.
  English filled in for the three instructors.
- **Courses page.** Search and a filter button with an active-filter count on one line;
  results count with a cards / list / grid switch, remembered on the device.
- **Home.** CMS statements with no figure were squeezed into three 11 px columns and cut;
  they are now full-width rows with an icon each.
- **Calculator.** Also offered on My learning, as the same card as on Home.

## Acceptance check

- [x] App: analyze clean, 299 tests. Backend: instructor English tests.
- [ ] On a phone: end of a lesson, skip past the end, retry on a failed load, loader
  centred, no refresh flash when scrolling down, courses views, instructor page in
  English and Arabic.
