# 58 - The exam page on the website

**Status:** live 2026-12-31. Website only; the server and the app are unchanged.

**Goal:** the first student to finish a course with an exam could not sit it (client, 2026-12-31).

The server opened the exam and sent the questions. The page then crashed: two of its React hooks ran
after the "loading" return, so the first render with a paper had more hooks than the one before.
Nobody had reached 100% on such a course before, and the page had no test of its own.

- The hooks run before any return. The other pages of the three websites were scanned for the same
  mistake; none has it.
- The unanswered-questions warning was skipped, because the click event was read as "submit anyway".
- When time runs out the paper is handed in once, not again after a refusal.
- An unknown error shows a sentence instead of its code.

**Known gap:** the website shows the score only. The marking with explanations, which the examiner can
allow, appears in the app and not on the website.

## Acceptance check

- [x] `exam.test.jsx`: four of its tests failed on the old page and pass on the new one.
- [x] Seen on the live site as an Android phone, with a made-up paper: questions, warning, result.
