# 32 - Phone numbers from the whole Arab world, Turkey and Iran

**Status:** done; deployed 2026-12-01 (website and API; the app with its next release).

## Why

The client, 2026-12-01: learners from Syria, Libya and elsewhere in the region could not
sign up, because the phone picker offered Egypt and six Gulf states only.

## What changed

- 24 countries: the 22 Arab League states (Egypt, Saudi Arabia, UAE, Kuwait, Qatar,
  Bahrain, Oman, Jordan, Lebanon, Syria, Iraq, Palestine, Yemen, Libya, Tunisia, Algeria,
  Morocco, Sudan, Mauritania, Somalia, Djibouti, Comoros), plus Turkey and Iran. Israel
  is deliberately not in the list; adding it is one line if the client asks.
- The rules are no longer hand-written prefixes and lengths. Each country now carries
  libphonenumber's mobile pattern (9.0.44, the dataset Android uses), generated into the
  server, website and app from one export (`tools/phone_rules/`), so the three cannot
  disagree. The first seven countries' accepted numbers are unchanged in practice
  (libphonenumber's ranges for them are the ones the old rules described, slightly tighter).
- Countries with more than one mobile length (Lebanon 7-8, Somalia 7-9) size the input box
  for the longest.
- Country names added in Arabic and English for the website picker.

## Acceptance check

- [x] Backend: every country's example mobile accepted in four spellings, its landline
  example refused (Tunisia's overlaps its mobile range and is skipped); full suite 1299.
- [x] Website 118 and app 275 tests; app analyze clean.
- [x] Live: a Syrian and a Libyan number register on baytara.app.
