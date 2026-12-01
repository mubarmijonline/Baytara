# Mobile-number rules (Arab world, Turkey, Iran)

The sign-up phone rules live in three places that must agree:
`backend/app/services/phone.py`, `frontend/web/src/lib/validate.js` and
`mobile_app/lib/core/validation/phone.dart`. Their tables are generated from Google's
libphonenumber (mobile type only), never typed by hand.

To refresh, in a throwaway virtualenv:

    pip install phonenumbers
    python export_rules.py mena_rules.json        # the countries listed in REGIONS
    python gen_tables.py mena_rules.json blocks.json

`blocks.json` holds the Python, JavaScript and Dart tables and the two picker lists; paste
each over the matching block. `gen_tables.py` refuses an example number that its own
country's pattern does not accept. Countries: the 22 Arab League states, Turkey and Iran.
