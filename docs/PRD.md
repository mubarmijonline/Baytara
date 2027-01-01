# Baytara (بيطرة): functional PRD

**Status, 2026-10-01.** Website, student area, admin portal and instructor portal are live on
baytara.app. The Android app is code complete and has not run on hardware; the iOS app has
never been compiled. Card payment is built and waits on gateway credentials; no real payment
has been taken yet. Self-service account deletion is built (milestone 27) and goes live with
its deploy.

This document describes behaviour only. How it is built lives in the implementation plan
and the milestone files.

---

## 1. Purpose and audience

Baytara is an Arabic-first (right to left, English available) e-learning and advisory platform
for veterinary medicine in Egypt and the region. It sells and streams protected video courses,
and gives away free videos, articles and book summaries to bring people back.

- **Primary audience:** veterinarians and veterinary students, who verify their status to unlock
  specialist content.
- **Secondary audience:** livestock owners, breeders and other non-vets, who get free content and
  a paid tier of their own.
- **Business goals:** sell courses on the web (including through links sent over WhatsApp and
  email), keep paid video from leaking, and make every leak traceable to one account.

---

## 2. Users and roles

Every account has exactly one role: student, instructor or admin. There is no separate owner
role. Admin accounts are created by the operator from the server; there is no forced password
change on first sign-in.

### Visitor (not signed in)
- Browse the home page, catalogue, course pages, video library, paths, bundles, instructor
  profiles, the library shelves, policy pages, about, contact and business pages.
- See prices and what each item requires.
- Open a public certificate verification page.
- Cannot play any video (free ones included) or read a book summary; is asked to sign in.

### Student (general)
- Everything a visitor can do, plus: play free content, buy paid "general" content, take exams,
  earn certificates, review courses they bought, manage profile and devices, read notifications,
  read book summaries.
- Must have a phone number on file before any video plays (the phone gate).
- Sees vet-only items in listings, with a lock that explains how to unlock them.

### Student (verified vet)
Verification ("توثيق") marks a student as a veterinarian or as a veterinary student. Both
unlock exactly the same content; the label differs only.

What verification unlocks, by access tier:

| Tier | Price | Who may watch or buy |
| --- | --- | --- |
| Free | free | anyone with an account |
| Vet free | free | verified vets only |
| Baytarian | paid | verified vets only |
| General | paid | non-vets only; a verified vet is refused it |

- A verified vet is never offered a price or a buy button on a general item; they are told the
  tier is for non-vets.
- A non-vet looking at vet-only content is told to verify, not asked to pay.
- A course and each lecture in it carry a tier of their own. A lecture for verified vets is closed
  to everyone else even inside a course that is free for all, and an admin who makes the two differ
  is asked whether the whole course should follow. Anything that teaches is for verified vets;
  "Free" is for promotional clips and short excerpts (client, 2027-01-01).
- One lecture of a paid course can be opened as a free preview, for everyone or for verified vets.

### Instructor
- Uses the instructor portal only. Sees and edits only their own courses, units, lessons,
  students and sales. Anything belonging to another instructor behaves as if it does not exist.
- Creates courses (including setting price, tier, access period and publishing them), units and
  lessons, and writes the course exam.
- Video rights are three switches an admin sets per instructor: add (on by default), edit (off by
  default), delete (off by default).

### Admin
- Full control of content, people, money records, verification, video monitoring and site
  settings through the admin portal.
- Exempt from audience rules and from the video sharing limits.
- Receives operational notifications: device change requests, automatic verifications to
  review, and accounts blocked for suspicious playback.

---

## 3. Screens and flows

### 3.1 Website (public)
- **Header:** الكورسات, الفيديوهات, الاستشارات (opens the free advisory content), مكتبة بيطرة,
  العضوية (explains the four tiers), للشركات, plus search, notifications bell and account.
- **Phone tab bar:** الرئيسية, الكورسات, مكتبة بيطرة, and لوحتي (or "تسجيل الدخول" for a visitor).
  Hidden on the lesson player.
- **Home:** CMS-driven hero and trust chips; resume card "أكمل من حيث توقفت" (real next lesson,
  percent, courses, hours watched, streak) for a signed-in learner, a featured course otherwise;
  the "تعرّف على المنصة" strip of platform videos; paths; categories; free videos; instructors;
  testimonials; business banner; closing call to action. Restrained motion, fully off when the
  device asks for reduced motion.
- **Policy pages:** privacy, refund, terms, digital delivery. All four are linked from the
  footer whether or not the CMS sets a link. Footer and checkout show accepted payment methods.
- **Contact:** a form whose messages land in the admin inbox. **Business:** a page for
  organisations, CMS-driven.

### 3.2 Sign-up, sign-in, phone gate and devices
- **Sign-up (email):** name, email, phone (validated; country picker) and a password of at least
  8 characters.
- **Sign-in:** email and password, or Google. The Google button is hidden when Google sign-in is
  not configured. A Google account may arrive with no phone.
- **Guessing:** ten wrong passwords in fifteen minutes from one address stop sign-in to that account
  from there for a while, the right password included. Document readings are limited to 20 a day.
- **Changing the password** ends every other session. The first Google sign-in to an account that was
  registered with a password, from a device that account does not know, removes that password and
  ends its sessions: nobody had checked that the address belonged to whoever registered it.
- **Phone gate:** a signed-in account with no phone is sent to a focused "add your phone" step
  before any video, then returned to where it was going. The phone is printed in the video
  watermark, which is why it is mandatory.
- **Device limit:** an account may be signed in on two machines. Several browsers on the same
  machine count as one, and so do the app and the browsers on the same phone. Signing in on a
  third machine is refused with the list of registered machines and a message explaining that
  a slot must be freed from one of them.
- **Reset request from the refusal:** the same refusal, on the website and in the app, offers
  "تقديم طلب للإدارة" for someone who cannot get in on any device. It needs no session: the
  password or Google check has already passed. A pending request is shown as sent instead of
  being offered again. An admin approval clears the account's registered devices, so the next
  sign-in gets in.
- **Device change ("swap"):** from the account screen a learner may remove a machine themselves
  once per window (180 days by default, admin-set; the window starts at the first removal). The
  screen shows changes left and when the window resets. Once spent, the screen offers a request
  to an admin ("طلب تغيير جهاز"); a pending request is shown as pending with "do not send
  another". An admin approval grants one more change in the current window.
- **Sign-out** frees that device's slot.

### 3.3 Catalogue and discovery
- **Courses catalogue:** search by title; filters for category, level (beginner, intermediate,
  advanced, breeders), access tier, duration (under 3 h, 3 to 8 h, 8 h and over), minimum rating;
  sorts: newest, oldest, most popular, top rated, price up, price down. Each filter shows how many
  results it would give, counted with that filter itself excluded, and a zero is shown, not hidden.
- **Video library:** standalone videos with search, category chips, tier and length filters
  (under 10 min, 10 to 30, over 30) and sorts (newest, oldest, longest, shortest). Pinned videos
  lead the default order.
- **Free lectures for verified vets** ("محاضرات مجانية للأطباء البيطريين الموثقين", client 2026-12-21):
  the videos whose tier is "free for verified vets", as a spotlight near the top of the home page
  (2026-12-22), in their own section at the top of the video library and on the app's home, with their own full view and a "verify to watch them free" button
  for anyone not verified. One general list for now; sections by animal can come once it grows.
  The admin files a video there by choosing it in the section list, on both upload pages and when
  editing an existing video, or with "add a free lecture for verified vets" in the video library,
  which opens the form already set and published (client, 2026-12-23). The specialty is then a
  separate optional choice. Taking a video out of the section makes it free for everyone, and the
  form says so.
- **Reproductive ultrasound calculator** (website and app, signed in): choose one of nine species
  (cattle, buffalo, horses, camels, sheep, goats, small dogs, medium and large dogs, cats), enter
  one or more measurements in mm, and get the estimated age, the expected birth date and what each
  measurement said on its own. Each case is saved to the account, can be shared or copied as a
  report, and can be deleted. The formulas are the client's and change only when he sends new ones.
- **Learner counts are not shown to students** (client, 2026-12-21): not on course cards, the course
  page or instructor pages. Admins and instructors see them on their dashboards.
- **Everything is listed to everyone.** Each card says what is needed (sign in, phone,
  verification, purchase, renewal) rather than hiding the item.
- **Course page:** title, category, rating tile (absent until there are reviews), lessons,
  minutes, tier, level, last-updated date, objectives "ماذا ستتعلّم", what the course
  includes (access period, device allowance, lesson and hour counts, certificate), curriculum
  grouped into units, what vets said (written by an admin, published only with their permission,
  one of them under the pay button), instructor, reviews, related courses, and a purchase card with a free
  preview lesson ("ابدأ المشاهدة مجاناً") when one exists.
- **Vet-only lock** on course and video pages: "وثّق حسابك كطبيب بيطري للمشاهدة" with the button
  "توثيق الحساب الآن", which opens verification and returns to the same page.
- **Learning paths:** ordered shelves of courses with a level, a course count and total length.
  A path has no price; each course keeps its own.
- **Bundles:** a set of courses and/or standalone videos sold together at one price, with its own
  tier and access period.
- **Instructor profile:** bio, expertise, real course and learner counts, courses.
- **Library (مكتبة بيطرة):** two shelves, articles and book summaries. Every page is public and
  shareable; reading a book summary needs an account and opens in an in-page reader with no
  download, print or text selection, remembering the last page on that device. The old blog
  address redirects here and old article links still open.

### 3.4 Purchase
- **What can be bought:** a course, a renewal of a lapsed course, a bundle, or a standalone video.
  A lesson inside a course cannot be bought on its own.
- **Flow:** buy page shows the item and the server's price, an optional discount code box, the
  accepted methods, then hands off to the gateway's hosted page. On return, a callback screen asks
  the server for the real outcome and shows paid, failed, refunded, or "still processing, do not
  pay again". It never says "failed" before the gateway itself has been asked.
- **Coming soon:** a paid course with no published lesson says so on its button and cannot be bought.
- **A code that takes the whole price off** opens the item at once, without the gateway.
- **Gateway:** checkout uses Kashier when its keys are saved in the admin, Fawaterak otherwise. With
  neither configured, the buy page says payment is not open yet instead of failing mid-form.
- **Test mode:** while Kashier is in test mode only admins, and the accounts an admin lists as
  payment test accounts, can pay (with Kashier's test cards); everyone else is told payment is not
  open yet. Test payments are marked in the admin's list and counted in no total.
- **Going live:** test and live keys have their own boxes. Live mode is refused until the merchant ID
  and both live keys are saved, when a test key is in a live box, or when Kashier rejects the live
  secret key. Saved keys are never shown again, only that they are saved.
- **Course page button, by the viewer's state:** pay and subscribe with the price; start, once
  bought; renew, once expired; verify, for an unverified viewer of a vets-only course; start free.
- **Payment result:** the page shows what the payment record says, not what the gateway's return
  link says.
- **Direct payment link:** each paid, published course has a link an admin copies with "لينك الدفع".
  Opening it signs the buyer in if needed (the link survives the sign-in), shows the course and
  price, gets the server quote, then goes straight to the gateway. Meant for WhatsApp and email.
- **Discount codes ("أكواد الخصم"):** applying a code re-quotes and shows the new total with the
  list price struck through. A code that fails at checkout fails the checkout.
- **Renewal:** an expired enrolment offers renewal, not a new purchase, priced at a percentage of
  the course price (30% by default, admin-set). Lifetime courses have nothing to renew.
- **InstaPay receipt review:** not live. There is no screen for a student to upload a receipt and
  no review queue in the admin; see section 5.

### 3.5 Lesson player
- Lesson bar with course title, "الدرس n من N" and course progress; the video; lesson title,
  description, duration and an in-progress chip; side panel with this course's units (with ticks)
  and a second tab browsing all content.
- **A refusal is a panel in the middle of the player** with the reason and the one action that
  clears it: sign in, add phone, verify, buy, or renew. Where nothing can be done (wrong tier for a
  vet, unsupported browser, rate limit) there is no button.
- **Unsupported browser:** for protected video, the player shows guidance naming the right
  browser, a copy-link button and get-the-app, instead of starting playback. Free unprotected
  video plays with a one-line suggestion.
- Resumes where the learner stopped. Progress, streak and hours update from actual viewing.

### 3.6 Exams and certificates
- The course page and the exam page say an exam exists before the course is finished; questions
  are handed out only once every lesson is complete.
- **Sitting:** a paper of questions (all, or a random draw from a bank), a countdown when there is
  a time limit, automatic submission at zero, then the score, pass or fail, and (if the examiner
  allows) the marking with per-question explanations. Retries are unlimited.
- **Achievement certificate:** issued automatically when the learner finishes a course that offers
  a certificate and, if the course has a live exam, has passed it. It is titled «شهادة اجتياز»
  (navy and gold) when an exam was passed and «شهادة إتمام» (light, ruled in blue) when the course
  has none, and each says what it was awarded for: passing the final exam, or full attendance.
  It downloads as PDF or as a picture, in a mainly Arabic and a mainly English version, with the
  course's clinical competencies in that version's language, the instructor, the reference, the date and a QR code to its verification page.
- **Free courses** that offer a certificate give the completion one to a signed-in learner who
  watched every lecture to the end. The course page says so and shows how near they are.
- **Names:** the learner may give the Arabic and the English spelling. «د.» / "Dr." is added only
  for an account verified as a veterinarian, never because it was typed.
- **Attendance certificate:** issued when a learner finishes a course that has a live exam,
  regardless of the exam result. Printable, not a verification document.
- **Public verification:** anyone with the serial sees, in this order: that it is genuine, the
  learner's name, the course, the exam score (or that all lectures were completed), the issue
  date, the serial, the instructor, and the clinical competencies (English first, Arabic by a
  button). Nothing else about the account. The app's verification accepts either kind of serial.

### 3.7 Student area (account)
- **Profile:** cover and avatar upload (up to 5 MB), name, headline, location, bio; verification
  badge; stats; activity feed (lessons completed, certificates, payments); certificates. Email is
  read-only; phone is required whenever it is changed; a national ID number is optional.
- **My learning:** enrolments with progress, expiry and renewal; resume point. Free courses do not
  appear, because a free course creates no enrolment; the empty state says so.
- **Payments:** history with status.
- **Devices:** registered machines, changes left, reset date, request to admin (see 3.2).
- **Reviews:** an enrolled learner rates a course 1 to 5 with optional text, edits it by posting
  again, or withdraws it.
- **Delete account ("حذف الحساب"):** linked from the settings tab and reachable directly at
  baytara.app/account/delete, which is also the address given to the app stores. The page lists
  what is deleted and what is kept, asks for the password (not for a Google-only account) and a
  tick-box confirmation, then signs the learner out. A visitor is asked to sign in first and is
  given the support address if they cannot. Instructors and admins are told their accounts are
  closed by the platform team.

### 3.8 Vet verification
- Reached from the account, the pricing page, any vet-only lock ("توثيق الحساب الآن"), and the
  player.
- **Three routes:** syndicate card (front and back; each field checked live before submitting),
  national ID (the occupation must read "طبيب بيطري"), or another document (college ID,
  enrolment letter, or a card from another country).
- **Three outcomes:** verified now (as a vet or as a student); sent to a person for review
  (the screen says the answer arrives in notifications and not to submit again); or could not
  verify, with the reasons, nothing stored, free to retry or use another route.
- The flow checks first and shows a notice instead of the form when the account is already
  verified or has a request pending.
- After an immediate approval, the learner returns to the lesson or page that asked; after "sent
  for review", to the profile.
- Upload shows real progress, then an honest elapsed-seconds counter while the document is read
  (typically 10 to 40 seconds).

### 3.9 Notifications
- Bell with unread count in the header (website) and in the app; list, mark one read, mark all
  read. Refreshed about once a minute while the site or app is open.
- The same notifications reach an Android phone with the app installed and signed in, while the
  app is closed. Asked for once after sign-in; the notifications screen offers it while it is off.
  Admins' phones get the title only, never a learner's details.
- Sent for: payment confirmed (with what was activated), renewal, verification approved or
  rejected, un-enrolment with the admin's reason, and to admins as listed in section 2.

### 3.10 Admin portal
Sidebar in four groups with a quick search on Ctrl/Cmd+K; drawer on phones; Arabic and English.

- **Dashboard:** what is waiting (queues sorted by size, one sentence when all are clear), quick
  creates, revenue and payment statuses, counts for learners, content and accounts, storage.
- **Today's desk:** payments (read-only list by status, with the buyer, the item, what was returned
  and revenue net of refunds; no approve or reject actions), discount codes, vet verification queue (view documents, verify, reject with reason,
  revoke), messages inbox.
- **Content:** courses (create, edit, publish, unpublish, delete; level, certificate flag,
  objectives, acquired clinical competencies in English and Arabic; copy payment link), course content (units, ordering, videos per unit, upload into the
  course to the protected host or link an existing protected-host video by its ID, exam builder),
  video thumbnails (chosen at upload or any time later; otherwise taken from the video),
  video library (pinning panel "المثبّت في المقدمة", editor, per-video plays and viewers), upload
  to Baytara's own server (free videos only), bundles, paths, categories and hierarchy, library
  articles and books.
- **People:** enrolments (search, un-enrol with a reason shown to the learner, optionally record a
  refund made outside Kashier), users (create, edit, set
  role, enable or disable, delete; device change requests approve or decline), instructors (enable, video
  permission switches), reviews (publish, hide, delete).
- **System:** video monitoring (every playback attempt and refusal with reason, device and
  address; suspicious events; export), video traffic (what our own stored videos sent each month, by
  video and student, and the amount due for it), site settings (all public copy, contact details, socials,
  testimonials, business page, and integrations: gateway keys and test or live mode, protected
  video host key, and the playback policy switches).

### 3.11 Instructor portal
- Sign in, then: dashboard (courses, published, students, revenue), courses (create, edit,
  publish, delete own; units; lessons; videos within the admin-set permissions), exam builder for
  own courses (pass mark, time limit, questions per attempt, marking view, explanations),
  students (active enrolments in own courses), revenue and payments for own courses.

### 3.12 Mobile app (Android and iOS)
- **First run:** a three-page tour (Arabic catalogue by practising vets; verification, not payment,
  opens specialist material; videos carry your name and phone). Skippable.
- **Language:** Arabic by default, with a one-tap switch to English on the tour, on sign-in and on
  Home, no account needed. The choice is remembered.
- **Back:** closes the page on top; from a page with nothing behind it, goes Home; from Home, puts
  the app in the background without losing its place.
- **Tabs:** الرئيسية, الدورات, المحتوى, and حسابي (or "تسجيل الدخول" for a visitor).
- **Parity with the website:** sign-in (email, Google), phone gate, device screen with changes left
  and admin request, home with "تعرّف على المنصة" in pinned order, catalogue with full filters and
  counts, course and video pages with the same vet-only lock, paths, bundles, instructors, library
  with the book reader, player, exams, certificates and verification of both kinds, verification
  routes, notifications, profile, payments history, settings.
- **Enrolling and buying are website-only, on both platforms.** Android shows prices and says in
  plain text that enrolment happens on baytara.app.
- **On iOS the app shows only free content and what the account owns.** A paid item the account does
  not own is not listed and has no page, for any account. There are no prices, offers, payment
  history, or mention of buying or of the website. The phone number is optional there.
- **Google sign-in** is offered on Android only, above the email form. An email has one account:
  signing in with Google joins the account that already has that address.
- **Sharing:** a book or article is shared as an ordinary website link that opens the app for
  someone who has it and the website for someone who does not.
- **Policy pages** (privacy, terms, refund, delivery, about, contact) open on the website.
- **Delete account:** in settings for a student, the same screen and rules as the website's.
- Sign-out frees the device slot. Reinstalling the app on the same phone keeps the phone's slot,
  and the app and the website on one phone are one device.

---

## 4. Rules the system enforces

### 4.1 Identity and devices
- Two machines per account by default; browsers on one machine count once.
- One self-service device change per window (default 180 days); further changes only through an
  admin-approved request. One pending request at a time, of either kind.
- A reset request from the sign-in refusal is accepted only with the token that refusal carried,
  for one hour, and only while the account is still at its limit. The token is not a session.
- Every authenticated request from a device must match the device the session was issued to; a
  device removed elsewhere is signed out with an explanation.
- Phone required to register by email and before any playback; profile edits cannot change role,
  email or verification status.

- **Closing an account** (students only, from the website or the app) needs the password when the
  account has one and an explicit confirmation always. It removes the name, email, phone, national
  ID, verification documents and their files, profile photos, reviews (course ratings are
  recounted), certificates (their public pages stop verifying), devices and notifications. It
  keeps payments, enrolments, progress and exam attempts, attached to an anonymous account, as
  financial records. The email is freed: registering with it again, or signing in with the same
  Google account, starts a new, empty account. An admin cannot switch a closed account back on.

### 4.2 Access and audience
- The four tiers in section 2 are enforced by the server on every listing, purchase and play;
  the audience rule is checked before the price.
- A verified student and a verified vet have identical access.
- Access periods: a course or bundle may set a number of days; none means lifetime. Expired access
  is renewed, not re-bought.
- A free course grants access without an enrolment. It can still earn a completion certificate (3.6).

### 4.3 Money
- **The server names the price.** The browser or app sends a code, never an amount. The charge is
  recomputed from the item and the code at checkout.
- A direct payment link starts checkout only after the server quote.
- Access is granted only when the gateway's server-to-server notification is verified (signature
  checked, including that it covers the status, the amount and the order; an amount that differs
  from the quote grants nothing), or when the gateway's own list of orders says the money arrived.
  Re-delivered notifications grant once. An unsigned return from the gateway is never proof of
  payment, in either direction.
- **Lost notifications:** the site compares its payments with the gateway's list every ten minutes, and
  once a day for the last four months. A payment found there is opened as if it had been notified.
- Buying something already owned is refused, and an earlier attempt that was never confirmed is looked
  up before the same buyer is sent to pay again. Two payments for one thing are reported to the admins.
- **Discount codes:** percentage (at most 100%) or fixed amount; optional start and expiry; optional
  total cap; per-buyer cap defaulting to one. A fixed discount never takes the price below zero.
  Paid payments use up a code, refunded or not. An open checkout holds its use for 45 minutes; an
  abandoned one gives it back. Codes are case-insensitive and cannot be renamed. A used code cannot be deleted, only deactivated.
- **Refunds** follow the published policy (within 7 days and under 20% watched) and are sent from the
  Kashier dashboard. The platform finds out by itself and records the amount; a full refund closes
  what that payment opened (unless another payment also covers it), a partial one closes nothing. The
  buyer and the admins are told. A refunded payment can never open the course again.
- **What was bought stays bought:** unpublishing a course takes it off sale, not away from those who
  hold it. Deleting a buyer's account removes the person and keeps the sale.
- **Two prices.** Every paid course, bundle and standalone video has a pound price, and may have a
  dollar price for buyers outside Egypt. A visitor sees one of them, decided by the server from the
  country they are connecting from. With no dollar price, everyone sees pounds. Admins and
  instructors always see both.
- **Charged in pounds.** Kashier takes and settles Egyptian pounds, so a dollar price is charged as
  its value in pounds. The buyer sees that figure before paying. The rate is the daily market rate,
  or one the admin sets. With no usable rate, a dollar price cannot be bought until there is one.
- Codes and renewal percentages apply to a dollar price too; a fixed-amount code is in pounds.
- Buyers outside Egypt are offered cards only, not Egyptian mobile wallets.
- No added fees on our side.

### 4.4 Video protection
- No public video addresses. Each play gets a short-lived token, issued only after every check:
  signed in, account active, phone on file, device registered and matching, entitled, audience,
  browser policy.
- Tokens are tied to the viewer's network address and, on the web, to the site's own address.
- **One stream at a time** per account; a second device is refused while the first is active.
- **40 play tokens per account per hour.**
- **Three suspicious events in 15 minutes** block playback for the account and notify every admin.
- **Watermark** on every stream: viewer name, email, phone and account ID, moving across the
  picture. On the website an inaudible audio mark carries the account ID.
- **Capture rules:** paid videos are always capture-protected; free videos only when an admin ticks
  "حماية من تسجيل الشاشة". Paid videos must live on the protected video host; Baytara's own server
  (no DRM) accepts free videos only.
- **Browser policy for protected video:** in-app social browsers are refused. Apple rules follow the
  Apple DRM certificate switch (off today: Mac Safari is refused and pointed to Chrome; on: Mac
  browsers other than Safari are refused). A strict switch refuses browsers without hardware
  protection; the client chose this block, to be turned on once the Apple certificate is
  confirmed. A further switch requires the app on phones (client, 2026-12-19): a phone browser
  then gets "use the Baytara app" and a link to the app page instead of a protected video. It
  applies on Android at once and on iPhone and iPad only once a second switch says the iPhone
  app is in the App Store, so an iPhone owner is never left with nowhere to watch.
  iPhone and iPad browsers are refused under the strict switch until the Apple certificate is in or
  the iPhone app is out, and are told to use Edge on a computer meanwhile (client, 2026-12-22).
- **Graphics acceleration off:** a computer whose browser draws without the graphics card is not
  shown a paid video. In Edge it gets three steps: update Edge, turn graphics acceleration on, and
  if it is already on, the card is too old, so use the Android app (linked). Edge can switch an old
  card off by itself while its setting still says on (client, 2026-12-31).
- **On the web page:** losing focus pauses and covers the picture; save, view-source and print
  shortcuts are blocked and logged; right-click, drag and copy are blocked.
- **Android app:** on the player and the book reader, screenshots are refused and screen recordings
  come out black and silent. Elsewhere in the app screenshots are allowed.
- **iOS app:** capture detection and cover only; real blocking depends on the Apple DRM
  certificate, which is not in place.
- Every allowed and refused play is recorded with its reason for the admin.

### 4.5 Learning, exams and certificates
- A lesson counts as watched at 90% of the video actually seen; skipped parts and rewatches do not
  add coverage. Course progress follows completed lessons.
- A streak day is a day a video was started; browsing does not count.
- **Exam:** available only to an active, unexpired enrolment at 100% completion. Pass mark 70% by
  default. Optional time limit of up to 600 minutes, **enforced by the server** (a late submission
  is refused regardless of the on-screen countdown). A sitting is marked against the questions it
  was given. Publishing is refused when the draw is larger than the bank. Unlimited attempts; a
  pass is never revoked by a later attempt.
- **Certificate issuance** is automatic and happens once per learner per course (see 3.6).
- Reviews require an active enrolment; one per learner per course; a course with no reviews shows
  no rating rather than zero.

### 4.6 Verification
- One syndicate card or national ID verifies one account only. A typed national ID is optional,
  checked as an Egyptian number when given, and cannot be changed once set.
- File limits: up to 8 MB per verification image.
- Automatic approvals are reported to admins, and every fifth one is flagged for a spot check.
  Admins can revoke any verification.

### 4.7 Content and catalogue
- **Pinned videos:** at most 12, in admin-set order. They lead the public video library and the
  app's list; the home strip "تعرّف على المنصة" shows only videos filed under no section, so a
  pinned video with a section leads the library but not the strip. A sort the visitor picks
  (oldest, longest, shortest) is honoured as chosen. A pinned video later unpublished is flagged
  to the admin.
- Draft courses inside a path are not counted on its card.
- Unrated items show "new", never a zero rating.

---

## 5. Out of scope, or not built yet

- **Password reset by email:** none. A signed-in user sets a new password from the website profile,
  proving it is them with the current one or with their linked Google account. Someone who forgot it
  and has no linked Google must contact support.
- **Push notifications on iPhone:** none yet; Android only.
- **Apple in-app purchase:** not built; iOS uses the reader model.
- **Student assessment (تقويم الطالب):** not started; scope not agreed with the client.
- **InstaPay receipt payments:** the earlier receipt-upload and admin-approval flow is dormant. No
  student upload screen, no admin review actions; card gateway only.
- **Consultations:** the menu item opens free advisory content; no consultation booking. The
  profile's consultations tile is absent.
- **Not built:** personal lesson notes ("ملاحظاتي"), favourites, the redesigned courses and videos
  listings, subscriptions or wallets, invoices, admin reports and audit log screens, admin
  broadcast notification screen, languages beyond Arabic and English.
- **Instructor revenue from card payments:** the instructor dashboard and revenue page count only
  approved InstaPay payments, so card sales do not show there yet.
- **Book reading position:** kept per device only, not synced to the account.
- **Real DRM for book summaries:** not possible; the reader is a deterrent.
- **Not yet done outside the code:** gateway credentials, support phone and office address,
  the Apple DRM certificate, turning on the strict browser
  policy, release signing for Android, app-link verification files, Google Play billing review,
  any iOS build, and every hardware check on phones.

---

## 6. How "done" is verified

Each check is behavioural and must hold on the live site or on a real device, not only in tests.

**Accounts and devices**
- Registering without a valid phone is refused; a Google account with no phone cannot reach any
  video until it adds one, then lands back where it was going.
- A third machine is refused at sign-in with the list of machines. Removing one from a signed-in
  machine lets it in; a second removal in the same window shows the admin request, not an error.
- Signing out frees the slot.
- A refused sign-in can send a reset request without signing in; after an admin approves it, the
  same sign-in succeeds. A wrong password gets no way to send one.
- Closing an account with a wrong password is refused and keeps the session; with the right one,
  the old email and password no longer sign in, the certificate page answers "not found", the
  payment rows remain, and the same email can register a new, empty account.

**Catalogue and access**
- A visitor sees every published course and video with its lock reason.
- A non-vet on vet-only content sees "وثّق حسابك كطبيب بيطري للمشاهدة" and "توثيق الحساب الآن";
  after an immediate verification they return to the same video and it plays.
- A verified vet is never shown a price or buy button on a general item.
- Filter counts do not zero out sibling options when one is ticked.

**Purchase**
- A purchase is confirmed by the server's verified gateway notification, not by the browser
  redirect: a "success" redirect over an unpaid payment shows pending; a "fail" redirect over a
  paid one shows paid.
- A notification with a bad signature or a wrong amount grants nothing; a repeated one enrols once.
- A discount code changes the charged amount only as the server computes it; an expired or capped
  code fails the checkout; an abandoned checkout does not use up a one-use code.
- A payment link sent to a signed-out user reaches the gateway after sign-in, at the quoted price.
- The iOS build has no buy button, discount box or link out anywhere.

**Player and protection**
- With no entitlement, no play token is issued at all.
- A second device is refused while the first is playing; the 41st token in an hour is refused;
  three suspicious events in 15 minutes block playback and notify admins.
- The watermark shows name, email, phone and account ID and is legible in a recording.
- On Android, a screen recording of a lesson is black and silent.
- A paid video cannot be uploaded to Baytara's own server.
- Every refusal shows its reason and the right action in the middle of the player.

**Learning, exams, certificates**
- Watching 90% of a lesson marks it complete; skipping to the end does not.
- The exam's questions are withheld until 100% completion; a submission after the time limit is
  refused by the server.
- Passing (or finishing a course with no live exam) issues one certificate; its serial opens a
  public page in the client's order (3.6), and the QR code leads there.
- An exam certificate shows the score of the sitting it was issued for; one without an exam shows
  completion instead, and the two certificates cannot be mistaken for each other.

**Admin and instructor**
- Pinning a 13th video is refused; pinning past four keeps the earlier ones in order.
- An instructor opening another instructor's course gets "not found".
- An instructor without the edit or delete switch cannot change or remove a video.
- Every admin destination is reachable from the sidebar and the quick search, in both languages.
