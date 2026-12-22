# Apple FairPlay certificate: request pack

Prepared 2026-12-22. Replace everything in [square brackets]. Sources are at the end.

## Read first: which Apple account

Apple's page says: "requests for third-party accounts acting on behalf of content owners or
licensees won't be approved", and that the request is approved "only if your team provides a
streaming service to consumers".

The iPhone app is submitted from MubarmiJ's account, and its review notes say "published by
MubarmiJ on behalf of Baytara, the content owner". That is the case Apple refuses.

| Route | When it fits | What it needs |
|---|---|---|
| **A. Baytara's own Apple account (recommended)** | Baytara owns the courses | Organization membership ($99 a year, D-U-N-S number) in Baytara's name; its Account Holder sends the request |
| **B. MubarmiJ's account, as licensee** | Only if Baytara has really licensed the courses to MubarmiJ | A signed licence giving MubarmiJ the right to stream and distribute the courses. The current letter only allows publishing the app on Baytara's behalf, which is not the same thing. Apple may still refuse |

## Step 1. Email VdoCipher before applying

Send from the email that owns the VdoCipher account, to **support@vdocipher.com**.

```
Subject: FairPlay for our account - questions before we apply to Apple

Hello,

We run Baytara (https://baytara.app), a veterinary education platform with paid video
courses. Our videos are on VdoCipher, account email: [ACCOUNT EMAIL].

We are about to request FairPlay Streaming credentials from Apple. Before we apply, please
confirm in writing:

1. Does our current plan include Apple FairPlay, for Safari on Mac, for Safari on iPhone and
   iPad, and for our native iOS app (vdocipher_flutter 2.8.5)? If not, which plan does, and
   what does it cost?
2. Does our current plan allow playback in the native iOS and Android apps?
3. Which certificate type do you accept: FairPlay SDK 4.x (1024-bit key and ASK), or SDK 26
   (1024-bit and 2048-bit keys and provisioning data)? Apple limits how many certificates an
   account can create, so we want to create the right one the first time.
4. Exactly which files and values do you need from us, and how should we send them securely?
5. How long does it take you to activate FairPlay once you have them?
6. The courses belong to Baytara. Must the Apple Developer account be in Baytara's own name,
   or have you seen Apple approve a licensee's account?
7. Can you check our answers to Apple's form before we submit them?

Thank you,
[NAME]
```

## Step 2. Send the request to Apple

Sign in as the **Account Holder** at https://developer.apple.com/streaming/fps/ and press
**Request FairPlay Streaming credentials approval**. No other team role should send it.

The questions below are the ones VdoCipher lists (March 2026). Apple's live form is behind the
sign-in and was not seen, so its wording may differ. Every answer must be true for the account
that sends it: the Account Holder is making a formal statement about rights to the content.

| Question | Answer |
|---|---|
| Working FPS development server? | Yes (VdoCipher runs it; have them confirm in step 1) |
| Third-party streaming distribution partner? | Yes |
| Partner name | VdoCipher |
| Partner website | www.vdocipher.com |
| Do you own the content? | Route A: Yes. Route B: **No**, licensed from Baytara, with the licence details |
| First request for FPS credentials? | Yes, if this account never asked before |
| Does the Account Holder own, or have a license to use, the content? | Yes, only with route A, or route B with the signed licence |
| Key Server Module (if asked) | We use a third-party DRM service, VdoCipher, which has already built and tested the Key Server Module |

**Your Company**, route A:

```
Baytara is a veterinary education company. We provide online video courses in Arabic for
veterinarians and veterinary students through our website, https://baytara.app, and our mobile
app. Customers buy a course and then stream its lectures from their own account. Our service
includes premium, access-controlled, on-demand video, and we need secure playback on Apple
devices and in Safari.
```

**Your Company**, route B (only with the signed licence):

```
MubarmiJ develops and publishes Baytara, a streaming service of online veterinary video courses
in Arabic, at https://baytara.app and in our mobile app. We stream the courses under a content
licence from Baytara, the content owner, dated [DATE]. Customers buy a course and then stream
its lectures from their own account.
```

**Your Content**, both routes:

```
Our platform streams premium, paid educational videos: recorded veterinary lectures and
practical courses. They can be watched only after payment, by the account that bought them. We
want to protect playback with FairPlay Streaming so that this content can be accessed only by
authorized users and cannot be copied or recorded on Apple devices. We use VdoCipher as our
streaming distribution and DRM license server partner.
```

After sending, **write down the request ID**.

## Step 3. After Apple approves

Wait for VdoCipher's answer to question 3 before creating anything: a certificate cannot be
deleted, and the number per account is limited.

1. On the Account Holder's own computer (not on the server), create the key and CSR for the type
   VdoCipher named. Each command asks for a password; keep each one.

   SDK 26, two pairs:

   ```bash
   openssl req -out csr_1024.csr -new -newkey rsa:1024 -keyout private_key_1024.pem -subj "/CN=Baytara FairPlay/O=[COMPANY LEGAL NAME]/C=EG"
   ```

   ```bash
   openssl req -out csr_2048.csr -new -newkey rsa:2048 -keyout private_key_2048.pem -subj "/CN=Baytara FairPlay/O=[COMPANY LEGAL NAME]/C=EG"
   ```

   SDK 4.x, one pair:

   ```bash
   openssl genrsa -aes256 -out privatekey.pem 1024
   ```

   ```bash
   openssl req -new -sha1 -key privatekey.pem -out certreq.csr -subj "/CN=Baytara FairPlay/O=[COMPANY LEGAL NAME]/C=EG"
   ```

2. In Apple Developer: Certificates, Identifiers & Profiles, **+**, **FairPlay Streaming
   Certificate**, choose the SDK version, upload the CSR file or files, download the result.
3. SDK 4.x shows an **ASK** code once. Save it before pressing Continue; it cannot be shown again.
   SDK 26 has no ASK; it gives a provisioning data file instead.
4. Back up the private keys, passwords, ASK and downloaded files somewhere private. Never put them
   in this repository, a group chat or a ticket.
5. Send VdoCipher only what they asked for, to **info@vdocipher.com** only (their published
   address for credentials). Send passwords separately from the files.

## Step 4. After VdoCipher says FairPlay is active

1. Play one protected VdoCipher lesson in Safari on a Mac and on an iPhone, and record the screen.
   The picture must be black.
2. Only then turn on the `fairplay_enabled` setting. Until then the site keeps refusing paid
   lessons in Mac Safari and iPhone browsers. Once it is on, Safari is the only Mac browser
   allowed to play them.
3. FairPlay covers VdoCipher lessons only. On 2026-12-22 five lessons in paid courses are still
   self-hosted (three in course 13, two in course 14); move them to VdoCipher first.

## What to tell the client about dates

No date yet. Apple publishes no response time. Other video companies report from 3 to 5 business
days up to more than two weeks, and Apple can refuse. Give a date only after VdoCipher confirms the
plan and Apple approves.

## Sources, read 2026-12-22

- Apple, who may ask and where: https://developer.apple.com/streaming/fps/
- VdoCipher, form answers and email addresses:
  https://www.vdocipher.com/blog/fairplay-drm-ios-safari-html5/ (2026-03-09)
- Certificate types and commands:
  https://docs.doverunner.com/content-security/multi-drm/license/fps-cert-tutorial/ and
  https://docs.verimatrix.com/docs/apple-fairplay-streaming-certificate-setup-guide
- Two CSR files, certificate limit, 3 to 5 days:
  https://help.uscreen.tv/en/articles/13130532-drm-fairplay-setup-for-ios-tvos-safari

No page read says which VdoCipher plan includes FairPlay. One review says the mobile SDKs start at
the Value plan, not Starter (https://makerstack.co/reviews/vdocipher-review/), so question 2 matters.
