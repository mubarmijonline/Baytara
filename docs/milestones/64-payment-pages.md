# 64. The payment pages

**Status:** live 2027-01-01, except the logo on Kashier's page, which has to be uploaded there.

## Why

The owner: the pay and result pages looked generic, waited on "confirming" after a payment that had
plainly failed, and spoke Arabic to somebody browsing in English.

## What changed

- **Both pages** in the visitor's language, wearing the certificates' woven border and seal. The
  seal is made while something is checked: gold threads weave the ring, the mark is traced and
  inked. The answer is stamped on it, a tick with a burst or a cross in two strokes.
- **Every other wait on the site** shows the mark opening like a book (`PageLoader`), the app's own
  loading sign, instead of the word "Loading".
- **The result is a receipt:** what was bought, amount, reference, date, one main way on. A test
  payment says it was one.
- **A failure is told in seconds.** When the buyer comes back with a failure Kashier is asked at
  once, and after it agrees twice the page says so. It goes on asking quietly, and changes its
  answer if the money did arrive. The record still decides, never the address bar.
- **Kashier's page** gets the language being read (the account's `locale` is "ar" for everybody)
  and Baytara's blue.
- Coming back with the browser's own button no longer leaves the page "opening" for ever.

## The empty circle on Kashier's page

It is the business logo on the Kashier account. The account points at a file that Kashier's server
answers with 404 (seen 2027-01-01), so it has to be uploaded again in their dashboard. There is no
parameter for it.
