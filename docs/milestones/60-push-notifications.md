# 60. Phone notifications (OneSignal)

**Status:** server side built and tested; the app side ships with 1.0.8 (27). A delivery to a
real phone has not been seen yet and is the acceptance check that remains.

## Goal

A verification answer, a payment confirmation, a device decision or a broadcast reaches the
phone while the app is closed. Until now it was seen only when the app or site was open.

## How it works

- Every row saved in `notifications` is also sent to its owner's phones
  (`backend/app/services/push.py`). It listens for the save, so nothing that creates a
  notification had to change, and an undone transaction sends nothing.
- The saved row is the record. A failed send is logged and not repeated.
- A phone registers under `push_id`, an unguessable name from the signed-in user's own
  profile, not under the account number: OneSignal's Flutter SDK cannot check who is signing
  in. The name changes when the account's sessions are closed.
- Signing out detaches the phone; closing an account removes it from OneSignal.
- What an admin is told about learners stays here: their phone gets the title only.
- Android asks for permission once, after sign-in. The notifications screen offers the button
  while they are off. A tap opens that screen.
- Someone who never signs in is never registered.

## Do not

- Turn on Token Identity Verification in OneSignal: its docs say Flutter apps then cannot
  register.
- Put the REST API key anywhere but the server's `.env`.

## iPhone

Off (`OneSignalClient.supported`). It needs Apple's push key (.p8) in OneSignal, the push
capability on the app, and payment notifications held back there, because the iPhone app does
not mention sales (`lib/core/store/store_rules.dart`).

## Acceptance

1. Backend and app suites pass.
2. OneSignal accepts the request (checked with a recipient that does not exist).
3. On a real Android phone with 1.0.8: allow, close the app, change something that notifies,
   see it arrive with the Baytara icon, tap it, land on the notifications screen; sign out,
   and the next one does not arrive.
