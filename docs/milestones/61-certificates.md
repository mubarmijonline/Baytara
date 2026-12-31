# 61. Certificates and what their QR code opens

**Status:** live on the website 2026-12-31. A real exam certificate was opened, downloaded and
scanned there. Still to be seen: a free course certificate earned by a real learner, and the
admin form saved by a person. The app's certificate screen ships with 1.0.8 (27).

## Goal

The client's request of 2026-12-31: a certificate worth showing, a verification page that proves
what it is worth, the clinical competencies of each course on both, and a certificate for the
free course.

## Decisions

- **One drawing.** The server draws the certificate (`services/certificate_sheet.py`); the site,
  the PDF, the picture and the app all show that file. The ornament is generated once from
  equations (`tools/certificate_art.py`), in flat colour.
- **Two certificates that cannot be confused.** Passing an exam: navy, gold woven border,
  «شهادة اجتياز». No exam: light, blue ruled border, «شهادة إتمام». A labelled row states the date,
  what it was awarded for, and the number.
- **Which one** is decided by whether the learner passed an exam for it, not by whether the course
  has an exam today, so a certificate never changes its meaning later. The score shown is that of
  the first pass, the sitting the issue date belongs to.
- **Two versions**, mainly Arabic and mainly English. Each prints the competencies in its own
  language. The client first wanted them in English on the Arabic certificate; that was before
  there were two. The page behind the QR code still opens on English, as asked.
- **Any number of competencies.** One column to six, two to twelve; beyond that the certificate
  names ten and says how many more the page lists.
- **"Dr."** only for verified veterinarians: the page is what an employer checks it against.
- **The free course** still has no enrolment. Completion is read from the same playback records.
- **The QR code** carries the mark at the highest error correction. Its corner eyes stay square:
  rounding them stopped one of two decoders.
- **The attendance certificate** for courses with an exam (asked for on 2026-09-17) is unchanged.
- The typeface files are read from the brand kit: their licence forbids spreading copies.

## Content

The competencies are typed in the admin (course form), one per line. They are not in this
repository, which is public.

## Acceptance

1. Suites pass; each of the four sheets scans in two decoders.
2. Live: a real exam certificate opens with its score, competencies and downloads.
3. Live: the free course's page offers the certificate; the admin form saves both lists.
