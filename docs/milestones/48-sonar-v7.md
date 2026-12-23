# 48 - Ultrasound calculator V7.2, and a clearer screen

**Status:** website and API live 2026-12-23 (merge 8314113). The app half ships in 1.0.6 (25).

The client sent his final calculator (`docs/reference/Baytara_sonar_v7_2.html`, "V7.2"): some
formulas corrected, camels added. Omar asked for the screen to be made easier to use.

## Formulas

Copied exactly, as in milestone 29, and checked against his script run in Node.

- **Camels** (385-day gestation, aged in months): GSD, eye, CRL, BPD, HL and trunk (TD). No
  placentomes.
- **Horses:** all six measurements revised. **Dogs and cats:** revised, except CRL in dogs and ICC
  in cats.
- **Cattle, buffalo, sheep, goats:** unchanged; every shared reference value is identical.
- Cases already saved keep the result they were given. Nothing is recalculated.

## Screen (website and app, same layout)

- Three numbered steps: species, measurements, case details. Species is a three-by-three grid.
- One row per measurement: the name with its abbreviation under it, and the box beside it. A
  counter says how many are filled in, and the text says one is enough.
- The calculate button stays in reach: above the site's bottom bar on a phone, above the
  keyboard in the app.
- The result leads with the age, then the expected birth in gold, then what each measurement said
  on its own. Share, copy and "new case" sit under it.
- Saved cases are one row each and open onto their measurements. Deleting one asks first, and a
  delete that fails says so.
- Arabic digits typed on an Arabic keyboard are read (as in his file). A bad value is marked under
  its own box.
- The report uses the V7.2 layout and lists the measurements.

## Known limits

- App versions before 1.0.6 do not offer camels, and label a camel case saved on the website as
  "goats" (their fallback name). 1.0.6 fixes the fallback too.
- The page shell's `overflow-x: hidden` stops every sticky element on the site (header, course
  purchase card). It is lifted on the calculator page only.

## Acceptance check

- [x] 1076 reference results from the client's script match `services/sonar.py` to the day.
- [x] Screens looked at: website at 375 and 1280 px, Arabic and English; app at 375 px, Arabic and
  English, and with text at 150%.
- [x] Suites: backend 1575, website 145, app 333 (analyze clean).
- [x] Live: a camel, a horse and a cat calculated on baytara.app from a throwaway account (since
  deleted) give the ages the client's file gives.
- [ ] App 1.0.6 on a phone.
