# 33 - One phone is one device: the app, its browser, and a reinstall

**Status:** website and API deployed 2026-12-10; the app with its next release.

## Why

The client, 2026-12-10: he reinstalled the Play Store app and was refused with "you have
reached the device limit". A learner also has to open the website on the phone to buy a
course, and the app and that browser counted as two devices. His rule: on the same phone
it is one device.

## What changed

- Every phone client now reports its screen, `X-Baytara-Device-Screen: android 412x892`
  (platform and size in logical pixels). The browser reads `window.screen`; the app reads
  the display's physical size over its pixel ratio, which is the same figure.
- At sign-in the server puts a phone in the account's existing group for that screen
  (same platform, each side within 2 px, either orientation); otherwise in a new group
  named after the screen (`android:412x892`). The limit already counts groups, so the app,
  the phone's browsers and any reinstall of the app share one slot.
- Desktops are unchanged: no screen header, the browser signature does the work.
- Accepted cost: two phones with the same platform and screen size on one account count
  once. That loosens the limit; it never locks anyone out. The website already had the
  same trade-off for identical laptops.
- Devices registered before this (and app builds before the next release) stay as they
  were: an old app row stands alone until it is removed or the account signs in again
  from the new build.

## Acceptance check

- [x] Backend: app then browser on one phone (off by a pixel, sideways) take one slot;
  a reinstalled app keeps its slot; a different screen or an iPhone of the same size is
  still refused as a third device; malformed headers change nothing.
- [x] Website test for the header; app unit test for the reading; app analyze clean.
- [x] Live: laptop, app, Chrome on the same phone and a reinstall took 2 slots; another phone was refused (throwaway account, deleted).
- [ ] With the next app release: the app and Chrome on one Android phone show as one
  device on the profile's devices tab.
