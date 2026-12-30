# 54 - Meta Pixel and Conversions API

**Status:** live for testers. Switched on for visitors once the client has tested a payment.

## Why

The client, 2026-12-29: measure Meta ads. Dataset 2627683554410607, browser and server, one
event id for both, user data hashed on the server.

## How it works

- `services/meta_events.py` sends to the Conversions API (Graph v27.0) in the background and
  returns the same event in the response's `track`; `lib/metaPixel.js` repeats it with the
  same id. Meta counts it once.

| Event | When | Id |
|---|---|---|
| PageView | every page on the website | random, shared |
| ViewContent | a course page opens | random, shared |
| CompleteRegistration | an account is created (email or first Google sign-in) | `registration-<user>` |
| InitiateCheckout | the hosted payment page is opened | `checkout-<payment>` |
| Purchase | the gateway's signed answer confirms the payment; value and currency EGP | `purchase-<payment>` |
| StartLesson | the first lesson of a free course (or a free lesson on its own) starts | `startlesson-<user>-<course or lesson>` |
| LessonWatched5Min | five minutes of a free lesson are covered in one sitting | `watched5-<user>-<lesson>` |

- Email, phone and account id leave as SHA-256. The buyer's browser details are kept on the
  payment from checkout to confirmation (`payments.meta_context`, migration c2f6a8d1e4b7),
  then dropped.
- `META_CAPI_TOKEN` and `META_PIXEL_ID` are in the server's environment only.

## The switch

Admin, Settings > Integrations > Meta ads, or Setting `meta_tracking` = `on`. The client
approved the privacy text on 2026-12-30, so it is now permanent (web and the app's copy) and
no longer follows the switch. Not tracked in any case: the mobile apps, browsers sending
Global Privacy Control, and practice payments (Kashier test mode).

## Testing

Open `https://baytara.app/?meta_test=TEST12345` with the code from Events Manager > Test
events. Only that browser is tracked, a label shows it, and its events appear in Test events.
`?meta_test=off` ends it. Meta counts test events in the dataset like real ones (its own
documentation), so test before the ads start.

## Acceptance check

- [x] Tests: backend 9 (one Purchase for two notices, hashing, practice payments, app and
  switch, Meta down), website 6 (off by default, shared id, privacy control, test mode).
- [x] The token is accepted by Meta. In a live browser: a visitor makes no request to Facebook
  and gets no cookie; a tester's PageView and ViewContent go from the browser and the server
  with the same ids. The site's Content-Security-Policy had to allow the pixel's hosts
  (`deploy/nginx-security-headers.conf`, installed as `snippets/baytara-security.conf`).
- [x] The client saw CompleteRegistration, ViewContent and LessonWatched5Min in Test events
  (2026-12-30), and approved the privacy text.
- [x] StartLesson was sent twice by the server: the player posts two events in the same second
  and both read the session before either had saved it. The session is now locked first.
- [ ] InitiateCheckout and Purchase seen by the client (test payment is open to their account).
- [ ] `meta_tracking` is on, and the media buyer sees the pixel in Meta Pixel Helper.
