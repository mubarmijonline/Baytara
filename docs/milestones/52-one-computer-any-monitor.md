# 52 - One computer is one device, whatever screen it is on

**Status:** done; live 2026-12-28.

## Why

Milestone 51 left one case: a computer is recognised by platform, screen size and timezone,
so a laptop signed in on its own screen in Chrome and on an external monitor in Edge
counted as two. Asked to close it, 2026-12-28.

## What changed

- The website also sends `X-Baytara-Device-Hardware`: a hash of the graphics card's name and
  the processor count, which do not change with the monitor. Chrome and Edge report both alike.
- A computer joins an existing group when its hardware id matches, or its screen signature
  does. This only finds more matches than before, so nobody is newly locked out.
- Browsers already signed in report theirs on the next session refresh, and two groups of
  one computer are joined there. Migration e6b2d9c4a7f1 (two optional columns).

## Accepted

- Two laptops of one model (same card and processor count) on one account count once, as two
  laptops with the same screen size already did.
- A browser that hides its graphics card (Safari, Firefox) goes by the screen alone. It still
  matches any browser on the same screen, but not one seen only on another monitor.

## Acceptance check

- [x] Tests: docked and undocked, a third browser on the monitor, sessions from before the
  change, another laptop and a Mac refused.
- [x] Live: the same requests on baytara.app took two devices; a different laptop was refused
  (throwaway account, deleted).
- [ ] On a real laptop: Chrome on its own screen, Edge on an external monitor.
