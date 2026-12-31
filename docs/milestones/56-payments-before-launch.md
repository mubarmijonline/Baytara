# 56 - Closing the gaps before real payments

**Status:** built, tested. Live mode waits for the client's live keys.

## Why

Launch is the first week of January 2027. Asked on 2026-12-31 to fix the four payment problems found
the day before and to look for any others. A second reader went through the backend; what it found was
checked in the code before being acted on.

## What was wrong, and what happens now

Payments
- **A buyer could sign their own "paid" notice.** The checkout link carries an HMAC made with the key
  that signs Kashier's notices, and a notice names its own signed fields. One naming the field
  `/?payment` had a valid signature over made-up contents: any course free, anyone's payment marked
  refunded. Field names must now be plain names, status, amount, currency and order must be among
  them, and only signed fields are read. Never exploitable by the public: only testers had links.
- **Live mode with the test key** would have signed customers' links with the test key. Each mode has
  its own keys and reads no others; an answer settles only a payment of its own mode.
- **The old return link bought a refunded course again.** A refunded payment cannot become paid.
- **Refunds made at Kashier** are recorded from the order's running total, and a full one closes access.
- **A lost notice** is found in Kashier's order list: `flask check-payments`, every ten minutes; by the
  result page; and before a second checkout for the same thing.
- **Two courses were on sale with no lessons** (11, 12). Nothing is sold with nothing to watch.
- Zero-price checkouts, several checkouts sharing one use of a code, paying twice, test payments in the
  revenue: see PRD 4.3.

Accounts and data
- The database accepts connections from this server only (`deploy/baytara-db-firewall.service`,
  `deploy/secure-db.sh`).
- Password guessing had no limit, and a changed password left an intruder in for thirty days.
- Registration does not check an address, so Google sign-in now takes the account over (PRD 3.2).
- A rejected card's text, with the national ID, went to a log every account on the server could read.
- Closing an account left the name, email and phone in the watching records.
- Verification documents had no size limit, and paid readings had no daily limit.
- Stored keys were sent back to the admin's browser. Saving the settings page sent every setting, so a
  page left open could undo another admin's change; it now sends what was changed.

Running it
- Requests are received by nginx before they take an application thread, except admin uploads.
- 4 workers of 8 threads (was 2 of 4). Google and the document model have timeouts.
- Log rotation; course links have preview cards; robots.txt and sitemap.xml exist.

## Kashier facts learned (sandbox, 2026-12-31)

- `GET /v3/payment/orders?search=BT-&startDate=YYYY-MM-DD` with the Secret key lists our orders, newest
  first. `search` is a partial match. A wrong key answers 401.
- After refunds the order's `status` stays `CAPTURED`; `totalRefundedAmount` is the running total.
- `PUT {fep}/v3/orders/{orderId}` with `apiOperation: REFUND` refunds; `orderId` is the uuid.

## Left to others

- Live keys (Payment API key and Secret key; Transactions: Read if Kashier asks), account activation.
- Where backups are copied to.
- The document model has had no credit since September, so national ID and college cards wait for a person.
- Lessons for courses 11 and 12, or unpublishing them.

## Acceptance check

- [x] Tests: `backend/tests/test_payment_safety.py`, and additions to the sign-in, card, share, admin
  settings and payment page tests.
- [x] Suites: backend 1663, website 169, admin 122.
- [x] Live, 2026-12-31: a sandbox payment and refund had their real notices accepted (200), a forged one
  refused (400); eleventh wrong password 429; both check commands run clean.
- [ ] Live keys in; first real payment watched, then refunded, and the course closes by itself.
