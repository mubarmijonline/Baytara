# 59 - In-App Purchase in the iPhone app

**Status:** planned 2026-12-31. Nothing built. Replaces the reader model of milestone 38 on iOS.

## Why

App Review answered the reader-app build with Guideline 3.1.1 again: paid content the app opens "must
be available for purchase in the app using In-App Purchase". Guideline 3.1.3(b) is the way through: an
app may open what was bought on the website "provided those items are also available as in-app
purchases within the app". Website buyers keep watching on iPhone, and the website keeps its own
checkout.

## What an iPhone will show

- The paid courses that have an App Store product, with Apple's price and a buy button.
- A course bought on the website opens as it does today.
- Vets-only courses still need a verified account: verification comes before the buy button.
- "Restore purchases" in the account screen, and what the 180 days of access mean beside the price.
- Still nothing that names, prices or links to buying anywhere else.
- A paid item without an App Store product is not shown at all, not even to its owner. Otherwise the
  app would open paid content that it does not sell, which is the refusal we have now.

## Products

Access lasts 180 days, so each course is a **non-renewing subscription**: a non-consumable never
expires, and an auto-renewable one would charge again.

| Course | Product ID | Now |
|---|---|---|
| 13 | `app.baytara.course.13` | 18 lessons |
| 14 | `app.baytara.course.14` | 13 lessons |
| 11, 12 | none | no lessons yet; add when they have some |

Four published paid lessons belong to no course (43, 44, 78, 99). They get no product: put them in
their course, or they stay hidden on iPhone.

## How

Server
- `courses.apple_product_id` (nullable, unique), edited in the admin course form. Empty means not sold
  on iPhone, and hidden there.
- `POST /payment/apple/start` creates a pending `Payment` (gateway `apple`) after the same audience and
  already-owned checks as the website, and returns a UUID that goes to StoreKit as `appAccountToken`.
- `POST /payment/apple/confirm` takes the signed transaction. Apple's `app-store-server-library`
  verifies signature, bundle ID, product and environment; the UUID must be this buyer's. Then
  `settlement.apply_paid`, as for every other gateway. The transaction ID is unique: a transaction
  opens one course for one account, once.
- `POST /payment/apple/notify` takes App Store Server Notifications V2, verified the same way. A refund
  goes through `settlement.record_refund` and closes access. It also settles a purchase whose
  confirmation never reached us.
- Sandbox purchases are marked as test payments and stay out of revenue. App Review buys in the sandbox
  against the live server, so they must still open the course.
- `reader_catalogue.py` changes from "free or owned" to "free, or sold on iPhone".

App
- `in_app_purchase` 3.3.2 (needs Flutter 3.44 or newer; the build uses 3.47). iOS only: Android keeps
  its current behaviour.
- `PurchaseAvailability` and `StoreRules` stay the only two places that decide.
- A transaction is finished only after the server has confirmed it, and unfinished ones are retried
  when the app starts, so nobody pays without getting the course.

## App Store Connect (Account Holder)

1. Paid Apps Agreement signed, with bank and tax details. Nothing can be tested before it is active.
2. Small Business Program: 15% commission instead of the standard rate.
3. The products above, with price and Arabic and English names.
4. An In-App Purchase key for the server, saved in the admin settings, never in this repository.
5. The notification URL.
6. The first product must be submitted together with a new app version.

## Acceptance check

- [ ] Backend tests: a forged, replayed, wrong-app, wrong-product or someone else's transaction opens
  nothing; a real one opens the course for 180 days, once; a refund closes it; sandbox is not revenue.
- [ ] App tests: no price or buy button without a product; Android unchanged; an unfinished purchase is
  retried.
- [ ] iPhone, sandbox: buy, close the app midway, reopen, watch; restore after reinstalling; a website
  buyer watches without paying again.
- [ ] Apple approves the build; then `ios_app_live` is switched on.
