# 62. The home page's two free video sections, and choosing a thumbnail

**Status:** live 2026-12-31.

## Why

The client: «تعرّف على المنصة» and «فيديوهات مجانية للجميع» looked like one section shown twice.
The platform's clips are free too, and pinned, so they led both lists, in the same cards.

## What changed

- The free section asks for videos filed under a specialty (`GET /videos?categorized=1`), the
  clips section for those filed under none. They cannot share a video.
- The clips are a sideways strip of upright 9:16 reels. The free lectures keep the wide cards and
  now name their course.
- `lessons.poster_tall`: an upright video's still without the navy bars, made at upload. Choosing
  another picture in the admin clears it.
- Order in both is the admin's pin list («المثبّت في المقدمة»), then newest first. Three lectures of
  the free course were pinned after the clips so the free section opens on real lectures.

2027-01-01, asked for by the owner: the row runs to the edges of the screen and goes behind frosted
glass past the page's margin, so the next card shows through; and a card glows under the pointer, with a light that follows it. The same glow is on
every video card.

## Choosing a thumbnail

Asked for by the owner the same day: the picture was always cut from the video three seconds in,
which gave every lecture the same opening logo, and nobody could change it.

- One picker (`ThumbnailPicker.jsx`) on the upload page (per video, even while it uploads), on a
  video's own page, and in "add a video to this course".
- `POST /admin/uploads/poster` fits any JPG, PNG or WebP: 1280x720 for cards, and for an upright
  picture also its own shape for the reels.
- A chosen picture wins over the automatic one and over the video host's. The packaging job looks
  again before it saves its own.

## Acceptance

No video in both sections; the strip fills its cards; both checked live on a phone and a desktop.
