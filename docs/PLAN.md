# Baytara — implementation plan

The master technical plan is `docs/PROJECT_PLAN.md`; the delivery record is
`MILESTONES.md` at the repo root and one file per milestone under `docs/milestones/`.
This file holds the plan for the work currently in flight.

---

## Milestone 68: video traffic page in the admin

See `docs/milestones/68-video-traffic.md`: bytes of our own videos from nginx's log, priced at
Google's rate plus the service percent.

## Milestone 66: quality names

See `docs/milestones/66-quality-names.md`: `SecureVdoPlayer.jsx`, `qualityLabels`.

## Milestone 65: a course and its lectures agree on who may watch

See `docs/milestones/65-access-in-step.md`: the stricter setting wins at playback
(`catalog_access.video_access`), `services/access_alignment.py` finds and mends differences, and the
panel asks through `choiceDialog` (`courseAccess.js`).

## Milestone 64: the payment pages

See `docs/milestones/64-payment-pages.md`: both pages in both languages, a receipt, and Kashier's page in ours.

## In flight, milestone 63: the app's home sections, and Android 1.0.9 (28)

See `docs/milestones/63-app-1-0-9.md`: the same split as the website, in the bundle that replaces
1.0.8 (27).

## In flight, milestone 62: the home page's two free video sections

See `docs/milestones/62-home-video-sections.md`: reels in a strip, lectures in cards, none in both.

## In flight, milestone 61: certificates

See `docs/milestones/61-certificates.md`: two certificates, two languages, the verification page
in the client's order, competencies per course, and a certificate for the free course.

## In flight, milestone 60: phone notifications

See `docs/milestones/60-push-notifications.md`: OneSignal on Android; iPhone waits for Apple's key.

## Planned, milestone 59: In-App Purchase in the iPhone app

See `docs/milestones/59-ios-in-app-purchase.md`: Apple refused the reader model again, so the paid
courses are sold in the iPhone app too, and website buyers keep watching there.

## In flight, milestone 58: the exam page on the website

See `docs/milestones/58-exam-page.md`: it crashed for every student once the paper loaded.

## In flight, milestone 57: the graphics acceleration message

See `docs/milestones/57-graphics-message.md`: the client's three steps for Edge, ending at the app.

## In flight, milestone 50: a price outside Egypt

See `docs/milestones/50-outside-egypt-price.md`: an optional dollar price per item, shown by the
visitor's country and charged in pounds.

## In flight, milestone 49: paid lessons in the Android app

See `docs/milestones/49-paid-lessons-android.md`: one Media3 version for both players, and player
load failures reported to the server. Ships in 1.0.6 (25).

## In flight, milestone 48: ultrasound calculator V7.2 and its new screen

See `docs/milestones/48-sonar-v7.md`: the client's final formulas, camels, and one clearer
layout on the website and in the app. The app half ships in 1.0.6 (25).

## In flight, milestone 47: upload straight into the free lectures

See `docs/milestones/47-upload-into-free-lectures.md`: the free lectures as a choice in the
admin's section list, a shortcut button for them, and correct advice on an iPad.

## In flight, milestone 46: launch checks of 2026-12-22

See `docs/milestones/46-launch-checks.md`: iPhone browsers refused again, free lectures on the
home page, pay and subscribe on the course page, and the payment result trusting our record.

## In flight, milestone 45: pre-launch notes of 2026-12-21

See `docs/milestones/45-prelaunch-notes.md`: player speed and skip, verified badge in the app,
upload routes in the admin, learner counts hidden, free lectures for verified vets.

## In flight, milestone 44: play from the picture, progress on thumbnails

See `docs/milestones/44-play-progress-and-whole-pictures.md`. Merged into main 2026-12-21 and
built into Android 1.0.5 (24) together with the app half of milestone 43.

## In flight, milestone 43: device reset request from the sign-in refusal

See `docs/milestones/43-device-reset-request.md`. The device-limit refusal carries an hour-long
token that lets the person ask an admin for a reset without a session; approval clears their
devices. The app-only rule for phones waits for the iPhone app on iOS (`ios_app_live`).

## In flight, milestone 40: set a new password from the website profile

See `docs/milestones/40-set-password.md`. Proof is the old password or the linked Google
account, since there is no email to send a reset link from.

## In flight, milestone 38: iOS as a reader app

See `docs/milestones/38-ios-reader-app.md`. After Apple rejected three builds under Guideline 3.1.1, the
iOS app shows free content plus what the account owns and nothing for sale. The rule lives in
`core/store/store_rules.dart`; the API filters with `?reader=1`. Deploy the API first.

## In flight, milestone 35: Android release 1.0.2

See `docs/milestones/35-android-release-1-0-2.md`. Fixes from the first phone test of 1.0.1:
back button, language switch without an account, sign-in layout, launcher icon, splash.

## In flight, milestone 34: Android release 1.0.1

See `docs/milestones/34-android-release-1-0-1.md`. Merges the store-release branch (PR #4:
signing, website-only enrolment, player theme fix) with everything on main since October,
builds `1.0.1+20` with the Play upload key, and uploads it to Play Console.

---

## In flight, milestone 37: app feedback of 2026-12-16

See `docs/milestones/37-app-feedback-dec16.md`. Finished-lesson panel instead of the
session_closed error, `ErrorState` with Try again on every load, loader perspective about
the spine, refresh disc only on a real pull, full-size player shade and a new skip
feedback, instructor English fields (`users.*_en`, migration b8d3f1a6c2e9), courses
cards/list/grid, home statements as rows, calculator on My learning.

---

## In flight, milestone 36: branded player, the logo as loader, play in one press

See `docs/milestones/36-branded-player-and-loader.md`. App: `core/design/brand_loader.dart`
(vector mark from `tool/brand/trace_mark.py`), `brand_refresh.dart`, new controls in
`features/player/ui/local_player_view.dart`; VdoCipher starts via `EmbedInfoOptions`.
Website: `autoPlay` on `LocalHlsPlayer` and `SecureVdoPlayer`.

---

## In flight, milestone 33: one phone is one device

See `docs/milestones/33-one-phone-one-device.md`. Phone clients (website on a phone, and
the app) send `X-Baytara-Device-Screen` ("android 412x892"). `_register_device` puts a
phone into the account's existing group for that screen (2 px tolerance, sides sorted) or a
new `android:412x892` group, so the app, the phone's browser and a reinstalled app share
one slot. No schema change: the group string carries the screen. Desktop unchanged.

---

## In flight, milestone 31: the App Store / Google Play review account

See `docs/milestones/31-store-review-account.md`. One CLI command,
`flask create-review-account`, creates or refreshes the account the store reviewers sign
in with: a student with no device limit, verified as a vet unless `--no-vet`, given
lifetime seats in every published course its audience allows, and exempt from the
suspicious-activity playback block (events are still recorded). New column
`users.is_review_account`. The admin's direct-verify logic moves to
`services/vet_verification.py` so the endpoint and the command share it.

---

## In flight, milestone 30: Kashier through the hosted payment page

See `docs/milestones/30-kashier-hosted-checkout.md`. Checkout moves from the
payment-sessions API (needs the Secret key, which Kashier refuses for this account) to a
signed `checkout.kashier.io` link (Merchant ID + Payment API key). New
`/payment/kashier/return` verifies the redirect signature; the webhook and the return share
one settle path; `_apply_paid` claims with a conditional UPDATE; test mode is admin-only.

---

## Delivered, milestone 29: the reproductive ultrasound calculator

See `docs/milestones/29-sonar-calculator.md`. The client's formulas, unchanged, ported to
`services/sonar.py` and checked against the original JavaScript. `POST /api/v1/tools/sonar`
(signed in) computes and saves a case to a new `sonar_exams` table (hand-written
migration); `GET` lists the account's history, `DELETE` removes one or all. Website page
`/tools/sonar` in the header; app screen `/tools/sonar` from home and settings.

---

## Delivered, milestone 28: complimentary course access, and the locked-lecture sentence

See `docs/milestones/28-complimentary-access-and-lecture-lock-copy.md`. The lesson lock the
client asked for already exists (they tested as an admin); only its sentence changes. New:
an admin grant of a course to any number of users, as `admin_grant` enrolments, no payment,
no schema change (`enrollments.source` already exists).

---

## Delivered, milestone 26: link previews for articles and book summaries

See `docs/milestones/26-link-previews.md`.

- **Default card in the shell.** `frontend/web/index.html` gains `og:*` and `twitter:*`
  tags with a 1200x630 brand image (`public/brand/og-default.png`). Every route gets it.
- **Per-item card from Flask.** A new blueprint (`backend/app/api/share.py`, no `/api`
  prefix) answers `GET /blog/<slug>` and `GET /library/<slug>`: it reads the deployed
  `index.html` (`WEB_INDEX_HTML`, default `/var/www/baytara/index.html`, the same root nginx
  serves), strips the shell's title, description, canonical, `og:*` and `twitter:*` tags,
  and inserts the item's own. Published items only; anything else gets the shell unchanged.
  Cover URLs are made absolute against `SITE_URL`. All values are HTML-escaped.
- **nginx, this site only.** One regex location for `^/(blog|library)/[^/]+/?$` proxies to
  gunicorn with the same security snippet and `no-store` as the SPA location. A 404 (an API
  that predates the route), any 5xx or a stopped API falls back to the static `index.html` via `error_page`, so the page can never
  be lost to this feature. Flask answers 503 if it cannot read the shell, which takes the
  same fallback.
- **Not touched.** The React app, the API, the app-link files, other sites' configs.
  Courses, videos and paths keep the default card for now; they can reuse the same
  blueprint later.

---

## Delivered, milestone 27: account deletion, and the schema drift pass

See `docs/milestones/27-account-deletion-and-schema-drift.md`. Live on the API and the
website since 2026-10-01; the app screen ships with the next release.

- **Account deletion.** `services/account_deletion.py` anonymises the user row in one
  transaction and deletes the files after the commit. `DELETE /auth/account` takes
  `confirm` and, when the account has one, the password; a wrong one is 403 so neither
  client drops the session. Students only. `users.deleted_at` (migration `c3d9e1a7f2b4`)
  marks it, and the admin cannot re-enable such an account. Website page
  `/account/delete` (the URL for both stores); app screen under Settings.
- **Schema drift.** Migration `d8f2a4c6e1b9` drops the four `<table>_<column>_key` unique
  constraints that duplicate a unique index, Postgres only, `IF EXISTS`. `UserDevice`
  declares `ix_user_devices_user_group` as the device-group migration built it.
- **Deploy order.** `flask db upgrade` before the restart (as `deploy/deploy.sh` does):
  code with the `deleted_at` column must never run against a database without it.

---

## Delivered, milestone 25: uploading into a paid course, and linking by VdoCipher ID

See `docs/milestones/25-paid-course-uploads-and-link-by-id.md`. Uploads into a paid
course no longer fail after reaching VdoCipher (the lesson takes the course's price); a
failure after the upload now keeps the ID ready to link. A video uploaded in VdoCipher's
own dashboard can be linked by its ID from the course dialog and the new video page. The
course page uses the milestone 22 wording and goes straight to verification.

Open, not code: whether the Starter plan covers app playback (VdoCipher's mobile SDK) and
FairPlay on iPhone. Needs VdoCipher in writing, or one protected video played in the app.

---

## Delivered, milestone 24: pinning past four, and the national ID optional

See `docs/milestones/24-pinning-fix-and-optional-national-id.md`. Pinning a fifth video
no longer wipes the first four: the save now clears ranks through the loaded rows, so a
video that keeps its place is not silently dropped. Verified live by adding a fifth to the
client's four and restoring them. Verification no longer needs a typed national ID on any
route: the syndicate card records the number printed on it instead, and the website marks
the field optional and never blocks the upload.

---

## Delivered, milestone 23: admin tests green again, and milestone 22 in the app

See `docs/milestones/23-admin-tests-and-app-parity.md`. The app home gained the
"تعرّف على المنصة" strip in pinned order, and its vet-only lock now shows the website's
sentence and "توثيق الحساب الآن" button. The admin suite passes again (109 tests, about
80 s; it used to hang). Two real bugs were behind it, both fixed: the video editor
remounting itself after its silent poster repair, and the upload queue not resuming
after a refused paid tier was corrected. The rest were tests that predated deliberate
changes.

---

## Delivered, milestone 22: pinned videos and the vet-only lock

See `docs/milestones/22-pinned-videos-and-vet-gate.md`. `lessons.library_rank` puts up to
twelve admin-chosen videos first in the public library, the app's list and (for videos with
no section) the home page strip; an admin panel at the top of the video library sets the
order. A vet-only video now tells a signed-in viewer "وثّق حسابك كطبيب بيطري للمشاهدة" with a
"توثيق الحساب الآن" button to verification, on the website and in the app.

The admin test failures found here predated this milestone and were fixed in
milestone 23.

---

## Delivered — milestone 16: Kashier readiness and homepage motion

See `docs/milestones/16-kashier-and-homepage-motion.md`. Short version: the Kashier
integration is written, tested and dark. It turns itself on the moment three Setting rows
(`secret_kashier_merchant_id`, `secret_kashier_secret`, `secret_kashier_api_key`) are
saved in the admin portal under Integrations — no deploy, no migration, no restart. Until
then `GET /payment/gateway` reports `ready: false` and checkout falls back to Fawaterak,
or answers 503 if that is unconfigured too, which it is.

The one thing Kashier needs from us to approve the account is the public site showing
real courses at real prices, which it already does.

Homepage motion is compositor-only (transform and opacity), library-free, and fully
disabled under `prefers-reduced-motion`.

---

## Delivered — milestone 15: admin portal navigation and dashboard refresh

See `docs/milestones/15-admin-dashboard-refresh.md` for the goal and the acceptance
check. Live; kept here as the record of how.

### The constraint that shapes everything

Nothing may be removed. Every destination, every link target with its query string,
every badge and every figure that existed before must still exist afterwards, in
Arabic and in English. The refresh is about weight, order and reachability, not about
what the portal can do.

Two invariants make that testable and are easy to break by accident:

1. **One link per accessible name.** `tests/routing.test.jsx` reaches each destination
   with `getByRole('link', { name })`, which throws when two elements match. The
   dashboard's figure labels are deliberately written without the definite article
   (`فئات`, not `الفئات`) so they never collide with the sidebar's (`الفئات`). New copy
   must keep that apart: quick actions are singular (`دورة جديدة`, `مقال جديد`), never
   a restatement of a navigation label.
2. **One heading per page title.** The same tests assert the page heading with
   `getByRole('heading', { name })`. Shell chrome that persists across navigation —
   the sidebar's group titles, for instance — must therefore not be a heading. They are
   `aria-hidden` labels on a `role="group"`, which reads correctly and competes with
   nothing.

### Navigation (`src/Shell.jsx`)

- Seventeen flat destinations become four groups, in the order of an admin's day:
  **today's desk** (dashboard, payments, verification, messages), **content**
  (courses, videos, upload, bundles, paths, categories, hierarchy, articles),
  **people** (enrollments, users, instructors, reviews), **system**
  (video monitoring, site settings).
- `paths` joins the sidebar. Its routes have always worked; the only way in was a
  single dashboard tile.
- Unread messages get a count beside the destination, the way payments and
  verification already did.
- A quick-search palette on `Ctrl/Cmd + K` and on a labelled button, because
  seventeen destinations is past the number anyone scans reliably. The button is
  there for the admin who does not know the shortcut exists.
- The sidebar becomes a sticky full-height column with its own scroll, collapsible to
  an icon rail (remembered in `localStorage`), and a real drawer below 900px instead of
  seventeen wrapped chips.

### Dashboard (`src/pages/Dashboard.jsx`)

Ordered as the morning is, rather than as the data happens to group:

1. **What is waiting.** The five queues, sorted by size, each one row with its count,
   what it is, and a way in. When every queue is clear it is one sentence, not five
   tiles reading zero. The cleared queues keep their links in a compact strip — a
   cleared queue is still somewhere an admin goes to look.
2. **What to start.** New course, video, article, bundle, path — the five creates that
   have real routes.
3. **What we earned.** Revenue leads at headline size; the four payment statuses sit
   under it as compact figures instead of four tiles of their own.
4. **Everything else**, as three dense panels of label-and-number rows: learners,
   content, accounts. Every row is still a link to the rows it counts.
5. **Storage**, unchanged in substance, moved to the bottom where reference belongs,
   with the disk headroom promoted into the figures instead of a footnote.

A refresh control re-reads both `/admin/stats` (through the existing
`baytara:admin-stats-changed` event, so the sidebar counts move with it) and
`/admin/storage`.

### Not touched

- No backend change. The dashboard draws only what `/admin/stats` and `/admin/storage`
  already return.
- The other twenty pages keep their own headings and toolbars; they inherit the shell
  and the refreshed shared styles only.
- `src/pages/Accounts.jsx` has no route and no import anywhere in the app. It is dead
  code today and is left dead deliberately: wiring it in is a feature decision.
