"""Mobile normalizer self-check. Run: python -m tests.test_phone

No app or database needed — this is pure string work.
"""
import pytest

from app.services.phone import normalize_mobile


def demo():
    # Egyptian rows as they are already stored, in every spelling people type.
    for written in ("01024527770", "+201024527770", "00201024527770",
                    "0102 452 7770", "+20 (010) 2452-7770", "+20010 2452 7770"):
        assert normalize_mobile(written) == "+201024527770", written

    # Every Egyptian mobile prefix, and no landline.
    for prefix in ("10", "11", "12", "15"):
        assert normalize_mobile(f"0{prefix}12345678") == f"+20{prefix}12345678"
    assert normalize_mobile("0221234567") is None       # Cairo landline
    assert normalize_mobile("01312345678") is None      # 013 is not an operator

    # Gulf mobiles, which must carry their country code: a bare 05xxxxxxxx is
    # both a Saudi and an Emirati number and there is no way to tell.
    assert normalize_mobile("+966512345678") == "+966512345678"
    assert normalize_mobile("00971501234567") == "+971501234567"
    assert normalize_mobile("+965 51234567") == "+96551234567"
    assert normalize_mobile("+974 33123456") == "+97433123456"
    assert normalize_mobile("+973 36123456") == "+97336123456"
    assert normalize_mobile("+968 91234567") == "+96891234567"
    assert normalize_mobile("0512345678") is None       # bare Gulf number

    # Wrong length either way, and the 14-digit row already in production.
    assert normalize_mobile("+9665123456") is None
    assert normalize_mobile("+9665123456789") is None
    assert normalize_mobile("02120674538428") is None

    # Junk in, None out — never an exception on user input.
    for junk in ("", "   ", "not a phone", "+", "00", None, 12345, "+201024527770123"):
        assert normalize_mobile(junk) is None, junk

    print("phone self-check OK")


if __name__ == "__main__":
    demo()


# Every country the sign-up picker offers, with libphonenumber's own example mobile and,
# where its landline range does not overlap the mobile one, its example landline.
MENA = [
    ("EG", "20", "1001234567", '234567890'),
    ("SA", "966", "512345678", '112345678'),
    ("AE", "971", "501234567", '22345678'),
    ("KW", "965", "50012345", '22345678'),
    ("QA", "974", "33123456", '44123456'),
    ("BH", "973", "36001234", '17001234'),
    ("OM", "968", "92123456", '23123456'),
    ("JO", "962", "790123456", '62001234'),
    ("LB", "961", "71123456", '1123456'),
    ("SY", "963", "944567890", '112345678'),
    ("IQ", "964", "7912345678", '12345678'),
    ("PS", "970", "599123456", '22234567'),
    ("YE", "967", "712345678", '1234567'),
    ("LY", "218", "912345678", '212345678'),
    ("TN", "216", "20123456", None),
    ("DZ", "213", "551234567", '12345678'),
    ("MA", "212", "650123456", '520123456'),
    ("SD", "249", "911231234", '153123456'),
    ("MR", "222", "22123456", '35123456'),
    ("SO", "252", "71123456", '4012345'),
    ("DJ", "253", "77831001", '21360003'),
    ("KM", "269", "3212345", '7712345'),
    ("TR", "90", "5012345678", '2123456789'),
    ("IR", "98", "9123456789", '2123456789'),
]


@pytest.mark.parametrize("iso,dial,mobile,landline", MENA, ids=[row[0] for row in MENA])
def test_every_mena_country_accepts_its_mobiles_and_refuses_its_landlines(iso, dial, mobile, landline):
    expected = f"+{dial}{mobile}"
    for written in (f"+{dial}{mobile}", f"00{dial}{mobile}", f"+{dial} 0{mobile}", f"+{dial}-{mobile}"):
        assert normalize_mobile(written) == expected, (iso, written)
    assert normalize_mobile(f"+{dial}{mobile}123") is None, iso          # longer than any mobile there
    if landline:
        assert normalize_mobile(f"+{dial}{landline}") is None, (iso, landline)


def test_the_countries_the_client_named():
    """Client, 2026-12-01: learners from Syria and Libya could not sign up."""
    assert normalize_mobile("+963 944 567 890") == "+963944567890"
    assert normalize_mobile("00218912345678") == "+218912345678"

