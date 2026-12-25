# 50 - A price outside Egypt

**Status:** live 2026-12-25 (merge 21a082f). Prices set: courses 13, 11 and 12 at 50 USD, 14 at 30 USD.

The client wants buyers outside Egypt to pay a different price (2026-12-25), entered in dollars when
a course is added: bovine ultrasonography 50 USD, sheep and goats 30 USD, and 50 USD for the two
courses not recorded yet.

## How the money moves

- Kashier's documentation describes charging and settling in pounds. It mentions foreign currency
  only as a display option and for payment links, where the customer "pays the EGP equivalent". Both
  need a feature that is off on our account (`currencyConverterActive: false`).
- So the site shows dollars, converts at checkout and asks Kashier for pounds. The buyer's bank
  converts pounds to their currency; Kashier pays the client in pounds.
- The payment keeps the pounds charged, the dollar price and the rate.

## Change

- `price_usd` (optional) on courses, bundles and videos; admin fields "in Egypt" and "outside Egypt".
  The free-text currency box is gone from these forms: only EGP was ever accepted in it.
- `services/regional_price.py` chooses the price inside each model's `to_dict`, so no public response
  can miss it. `services/visitor_country.py` answers "in Egypt?" from AfriNIC's list of Egyptian
  ranges, kept in the repo; no visitor address leaves the server.
- `services/usd_rate.py`: the admin's rate, else the daily rate from a free public dataset, kept for
  up to a week if the source is down.
- The buy page shows the pounds before paying, and names Kashier instead of Fawaterak.
- Terms updated: two currencies, charged in pounds.

## Known limits

- A VPN changes the country, in either direction. An Egyptian living abroad sees dollars.
- The buyer's bank may add its own conversion fee; Kashier's fee for foreign cards is not published.
- Sorting by price uses the pound price.
- The published Android app labels checkout quotes "EGP" itself, so it is quoted in pounds.
- Refresh the address list about twice a year: download AfriNIC's file, `flask refresh-egypt-networks`.

## Acceptance check

- [x] Suites: backend 1588, website 148, admin 120.
- [x] Live: an Egyptian address gets pounds, a foreign one gets dollars and the pounds to be charged
  (50 USD = 2694.47 EGP at 53.8894), and faking the address headers changes nothing.
- [ ] A real foreign card, once Kashier is live.
