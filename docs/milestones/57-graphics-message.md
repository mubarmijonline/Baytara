# 57 - The graphics acceleration message

**Status:** live 2026-12-31. Website only.

**Goal:** on an old laptop Edge switches the graphics card off by itself while its setting still
says on, so "turn it on" sent students in circles. The message now has the client's three steps:
update Edge, turn the option on, and if it is already on, the card is too old: use the Android app.

- The app is a link to `/app`. The client's text also named Safari on iPhone; that was left out,
  because paid videos do not play there.
- When the message appears has not changed. Browsers other than Edge keep the short message.
- The text scrolls when the player is shorter than it.

## Acceptance check

- [x] Website tests, with `BrowserGuidance.test.jsx` for the steps and the link.
- [x] Seen as Edge on Windows without a graphics card: Arabic and English, wide and narrow.
