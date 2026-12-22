# 46 - Launch checks of 2026-12-22

**Status:** live 2026-12-22 (merge 2999f8d). No app change.

What the client found trying the site as a buyer, plus his iPhone decision.

## What changed

- **iPhone browsers refused again for protected video** (client: no way to record at launch).
  The one-day exemption of 2026-12-21 is withdrawn: `strict_refuses()` is the plain strict rule
  again. An iPhone is told paid courses do not play in its browser and to use Edge on a
  computer until the iPhone app is out (`recommend: computer_edge`). It plays again on its own
  once the FairPlay certificate is in and `fairplay_enabled` is on, or the app is published
  and `ios_app_live` is on.
- **Free lectures on the home page:** a dark spotlight band under the stats with up to three
  lectures, the "free for verified vets" badge, "verify to watch them free" for anyone not
  verified, and "see all free lectures". The free videos follow it; the rest keeps its order.
- **Buy button on the course page by state:** "pay and subscribe · price" for a paid course not
  bought, "start course" once bought (it used to offer to sell it again), renew when expired,
  free otherwise. The course list says "pay and subscribe" on paid courses the viewer does not
  hold, instead of "start course" on everything.
- **A verified vet was told to verify on every vets-only course.** The website asked for courses
  without the viewer's token (videos already sent it), so the server worded them for a visitor:
  `lock_reason: needs_baytarian`, "verify now", and no pay button. This is why the client never
  saw the button on the course page. `webapi.course` and `webapi.courses` now send the token.
- **Payment result said "failed" over a paid course.** Kashier's server notice confirmed payment
  1 at 00:15:38; two seconds later the buyer came back with `paymentStatus=serverError` and no
  signature, which we turned into `status=fail`, and the result page believed the URL. Now the
  return redirect asks the payment record when the return is unsigned, and the result page
  always asks our record when it has a payment id. An unsigned return still settles nothing.

## Answered, not built

- **Test card expiry.** Kashier's documented outcome dates (06/25 approve, 05/25 decline) are in
  the past now, and its page refuses an expired date before anything is sent; 05/27 and 06/27
  went through. A decline cannot be produced from the documented values any more.
- **FairPlay certificate:** see docs/VDOCIPHER_ACCOUNT_SETUP.md, section three. The Apple
  Developer account holder requests it (no extra cost), Apple takes a few days, then it goes to
  VdoCipher.

## Acceptance check

- [x] Full backend suite 1356; website 142.
- [x] Live: course 14 answers a verified vet with no lock and a visitor with `needs_baytarian`;
  payment 1's unsigned return now leads to success; iPhone refused, Edge and the app allowed.
- [ ] Seen in a browser: home spotlight, pay button, single result screen (no browser was
  available here).
