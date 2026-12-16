# 38 - iOS as a reader app: what you own, what is free, nothing for sale

**Status:** built and tested on `feat/ios-reader-app`, 2026-12-16. Not deployed, not
submitted. Based on the app as it stands on main (1.0.4+23), so it carries every fix and
feature of the Android releases.

## Why

Apple rejected builds 2, 3 and 4 of the iOS app under Guideline 3.1.1: it opens
courses bought on the website and does not sell them through In-App Purchase. The client
wants buyers to watch those courses on iPhone and does not want In-App Purchase. The one
rule that allows both is 3.1.3(a), "reader" apps: an app may open previously purchased
video if nothing in it sells, or points to, a purchase.

Apple has not agreed that Baytara is a reader app. It was asked on 2026-12-01 and answered
with 3.1.1 again, without addressing the question. If it refuses this build too, the
remaining options are one appeal to the App Review Board, or In-App Purchase.

Builds 3 and 4 were made from code that is not in this repository; this is a separate
implementation.

## What an iPhone shows

- Free courses and videos, and paid ones the account owns. A paid item it does not own is
  not listed or counted, and its page answers "not found".
- No prices, price sorting, access periods, tiers for sale, bundles, pricing page, business
  offers, payment history, payment notifications, refund or delivery pages.
- No wording about enrolling, buying, renewing or the website. The home page leaves out the
  CMS line "unlimited access to all courses, cancel any time".
- Free courses open straight to watching. They used to say enrolment was not available.
- The phone number is optional (Guideline 5.1.1(v), also rejected).

The rule is the platform's and is the same for every account. Android and the website are
unchanged, except that learning data is refetched when the account changes.

## How

- `mobile_app/lib/core/store/store_rules.dart` is the one place that decides.
- `?reader=1` on /courses, /courses/<slug>, /videos, /videos/<id>, /categories and
  /instructors filters on the server (`backend/app/services/reader_catalogue.py`). Without
  it every response is as before.
- The app also drops any paid item the server did not mark as the viewer's, so an older
  server hides a purchase rather than showing something for sale. **The API must therefore
  be deployed before this app is used**, or buyers will not find their courses.

## Build

`.github/workflows/ios-sideload.yml` builds an unsigned .ipa on a GitHub Mac; xtool signs
and installs it on a test iPhone (`mobile_app/IPHONE_WITH_XTOOL.md`). The App Store build
goes through Codemagic, which has the certificate.

## Acceptance check

- [x] Backend: `tests/test_reader_catalogue.py` (no purchase, lapsed, cancelled, owner,
  instructor, shared counts, and the untouched default).
- [x] App: analyze clean, 311 tests, with `test/reader_mode_test.dart` against a server
  that ignores `reader=1`.
- [ ] API deployed.
- [ ] On an iPhone: a buyer sees and plays a bought course; a new account sees only free
  content; sign-up without a phone number; sign out, and the bought course is gone.
- [ ] App Store Connect: screenshots retaken from this build, new description and notes.
- [ ] Apple's decision.
