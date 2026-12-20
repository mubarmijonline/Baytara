# 44 - Play from the picture, progress on thumbnails, whole pictures

**Status:** built and tested 2026-12-17; merged into main 2026-12-21 with milestone 43, API
live that day. Ships in Android 1.0.5 (24).

The owner's notes from the iPhone, applied to the whole app:

- **Pictures are never cut.** Covers carry their title in the artwork. The course header is
  sized to the cover (16:9), edge to edge, and starts below the clock. Everywhere else a
  picture that does not match its space stays whole over its own blurred colours
  (`core/design/whole_image.dart`): course, video and library cards, and the preview of a
  verification photo.
- **The picture plays.** Tapping a video's picture or its play icon starts it, like the
  button. The icon sits on a dark disc; it was white on white slides.
- **Progress on every video thumbnail**, on the video page, the course page and all lists.
  It is where the viewer stopped, which is where the video resumes, and it is full once
  finished. `GET /video/progress`; an older server simply shows no bars.
- **No empty top bar**: the video, article and learning-path pages carry the logo and a title.
- **No page pulls down to white.** Scrolling stops at its ends app-wide
  (`core/design/no_bounce.dart`). Pull to refresh still works.

`test/play_and_progress_test.dart` fails if a screen goes back to any of these.

## Release

Deploy the API first (no migration), then the apps.

- [x] Backend and app tests; analyze clean. Again after the merge with milestone 43: app 327, full backend suite.
- [x] API deployed 2026-12-21 (`GET /video/progress`).
- [x] Looked at on an iPhone and an iPad simulator.
- [ ] On a phone: stop a video part way, go back, and the bar is there; tap the picture.
