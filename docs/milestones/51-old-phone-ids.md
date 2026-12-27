# 51 - A phone stored in the old format is the same phone

**Status:** done; live 2026-12-28.

## Why

The client, 2026-12-26: his son's account, used on one laptop (Chrome and Edge) and one
phone, was refused as a third device. He suspected the two browsers. They shared one
machine; the nightly backup shows both under `windows-94ba3825`. The other slot was the
same phone: opened once in September, stored as `android-e8c7b82c`, the hash format
milestone 33 replaced with `android:360x804`. The two never matched, so one phone could
hold two slots. 66 of 127 accounts with devices still had an old-format phone.

## What changed

- At sign-in, the hashes the phone in hand would have had (its screen within 2 px, either
  orientation, the region's timezones, plus the hash its browser still sends) are compared
  with the account's old-format rows. A match moves the row to the phone's current group.
- No migration: rows move when their phone next signs in. Other phones keep their slot.

## Known limit

A desktop is recognised by platform, screen size and timezone. A laptop that signs in on
one browser with its own screen, and on another while on an external monitor of a different
size, still counts as two machines.

## Acceptance check

- [x] Tests: the reported case (old phone row, Chrome, Edge, phone browser, app) is two
  devices; an unlisted timezone matches by the sent hash; a different phone is refused.
- [x] Live: the same sequence on baytara.app took two devices, and a different phone was refused
  (throwaway account, deleted).
