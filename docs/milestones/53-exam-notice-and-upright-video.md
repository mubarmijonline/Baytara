# 53 - Lectures watched in the app count, the exam says when it opens, upright video

**Status:** in progress.

## Why

The client, 2026-12-28: the final exam did not appear on his son's account, and nothing on
the course page said why; and many cattle lectures were filmed upright, so full screen in the
app turned the phone sideways and showed them as a strip.

## What was found

- The exam opens when every lecture is finished, by design. But only the website ever said a
  lecture was finished. In the app 23 lectures had been watched by five students and none
  counted, so a course studied on a phone could never open its exam or earn its certificate.
- VdoCipher's Android player already opens an upright video upright. Our own full screen
  (milestone 36) then forced landscape over it. 9 of the 14 main cattle lectures are upright.

## What changed

- `services/lesson_completion.py`: the server marks a lecture finished from the playback
  events both clients send, once the viewer has reached its last tenth and has covered nine
  tenths of it over all their sessions. Works for apps already installed. `flask
  count-watched-lessons` counts what was watched before.
- `ExamNotice` on the course page (website and app) and in the website's course player: what
  opens the exam, lectures finished and left, and the way in once it is open.
- `lessons.video_aspect` (migration a9c4e7f2b1d6), learned from the provider's poster on the
  first play and sent with the playback session. The app gives an upright video an upright
  frame, holds the phone upright, and goes full screen upright. Wide videos are unchanged.

## Not changed

- The website's "complete and next" button marks a lecture finished without watching it. Left
  as it is, for the client to decide.

## Acceptance check

- [x] Tests: backend completion (app, two sittings, skipping, certificate, expired, backfill),
  video shape; website notice; app shape and notice.
- [ ] Live: a lecture watched as the app does counts, and the notice shows on the course page.
- [ ] On a phone with 1.0.7 (26): an upright lecture full screen, and a wide one.
