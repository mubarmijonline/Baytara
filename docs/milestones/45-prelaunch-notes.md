# 45 - Pre-launch notes of 2026-12-21

**Status:** website and admin live 2026-12-21; the app part ships in Android 1.0.5 (24).

The client's last notes before the public launch.

## What changed

- **Player speed and 10-second skip (website).** Our own player (self-hosted lessons) gets
  back/forward 10 s and a speed button (1, 1.25, 1.5, 2, 0.75). VdoCipher lessons get the same
  three in a small strip at the top corner, through VdoCipher's documented `player.video`
  (`currentTime`, `playbackRate`); its docs offer no setting for such buttons.
- **"Verify your account" after verifying (app).** "My account" read the user saved at sign-in,
  so an approval by an admin or the card reader stayed invisible until a restart, while the
  verify screen, which asks the server, said verified. The screen now refetches the user each
  time it opens, and the verification status updates the session when it disagrees
  (`AuthController.refreshUser`). The website already asked the server.
- **Upload routes (admin).** "New video" always sent the file to VdoCipher, and new videos
  defaulted to a paid tier; the upload page always used our server. Server logs show videos
  90 to 93 uploaded to both. Now a new video defaults to free, the page asks where to upload
  (our server or VdoCipher; paid is VdoCipher only), the VdoCipher folder appears only for
  VdoCipher, and an existing video says where it plays from. The server copy is not offered for
  paid tiers, which the server refuses anyway.
- **Learner counts hidden from students** on the website (course cards, course page, instructor
  pages, home) and in the app (course page, instructor page). The API still returns them for the
  admin and instructor dashboards.
- **Free lectures for verified vets:** see the PRD, 3.3. Built on the existing `vet_free` tier,
  so the admin files a lecture there by choosing "free for verified vets". One such video is
  live today.

## Answered, not built

- **iPhone recording.** No iPhone browser can stop a screen recording without Apple's FairPlay
  certificate. Since 2026-12-21 iPhone browsers may play paid video (Omar's call), so a
  recording there is possible and only the watermark traces it. Raised with the client.
- **"Purchasing is not enabled".** Card checkout (Kashier) is still in test mode, open to admins
  only, until the client says to go live.

## Acceptance check

- [x] Website 137, admin 116, app 329 tests; analyze clean. No backend change.
- [x] Website and admin published.
- [ ] On the site: a VdoCipher lesson's strip skips and changes speed (not checked against a live VdoCipher player).
- [ ] In the app (1.0.5): a vet verified while the app is open sees "verified" on My account.

## Follow-up 2026-12-21: payment test accounts

An admin can watch every lesson, so the course page shows "watch" to the client and never the
buy button; buying could not be tried from his account. Settings > Kashier now has "Payment test
accounts" (`secret_kashier_test_accounts`, emails, shown only while the mode is test): in test
mode those accounts, as well as the admins, may pay with Kashier's test cards. Anyone else still
gets "payment not enabled", and the list is never in the public settings. Unlike other secrets it
can be saved empty, so it can be cleared before going live. Paid courses are vets-only, so a test
account must be verified to buy one.
