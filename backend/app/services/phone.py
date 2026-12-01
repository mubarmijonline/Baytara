"""Mobile-number validation for the Arab world, Turkey and Iran.

The number is burnt into the video watermark, so a wrong one weakens content
protection as much as a missing one — "01" and a guess used to pass.

Numbers are stored canonically in E.164 so two spellings of the same line cannot
look like two different people in a watermark or an InstaPay receipt.
"""

import re

# country code -> (mobile national number pattern, longest national number). From
# libphonenumber 9.0.44 (Google's phone metadata, the dataset Android uses), mobile type only.
# Regenerate rather than edit by hand: docs/milestones/32-mena-phone-codes.md.
MOBILE_RULES = {
    "20": (r"1[0-25]\d{8}", 10),  # Egypt
    "966": (r"579[0-8]\d{5}|5(?:[013-689]\d|7[0-8])\d{6}", 9),  # Saudi Arabia
    "971": (r"5[02-68]\d{7}", 9),  # United Arab Emirates
    "965": (r"(?:41\d\d|5(?:(?:[05]\d|1[0-7]|6[56])\d|2(?:22|5[25])|7(?:55|77)|88[58]|999)|6(?:(?:0[034679]|5[015-9]|6\d)\d|1(?:00|11|6[16])|2[26]2|3[36]3|4[46]4|7(?:0[013-9]|[67]\d)|8[68]8|9(?:[069]\d|3[039]))|9(?:(?:[04679]\d|8[057-9])\d|1(?:00|1[01]|99)|2(?:00|2\d)|3(?:00|3[03])|5(?:00|5\d)))\d{4}", 8),  # Kuwait
    "974": (r"[35-7]\d{7}", 8),  # Qatar
    "973": (r"(?:3(?:[0-79]\d|8[0-57-9])\d|6(?:3(?:00|33|6[16])|441|6(?:3[03-9]|[69]\d|7[0-689])))\d{4}", 8),  # Bahrain
    "968": (r"(?:1505|90[1-9]\d)\d{4}|(?:7[124-9]|9[1-9])\d{6}", 8),  # Oman
    "962": (r"(?:427|7(?:11|[29]\d|[78][0-25-9]))\d{6}", 9),  # Jordan
    "961": (r"(?:(?:3|81)\d|7(?:[01]\d|6[013-9]|8[7-9]|9[0-4]))\d{5}", 8),  # Lebanon
    "963": (r"(?:50|9[03-689])\d{7}", 9),  # Syria
    "964": (r"7[3-9]\d{8}", 10),  # Iraq
    "970": (r"5[69]\d{7}", 9),  # Palestine
    "967": (r"7[0-378]\d{7}", 9),  # Yemen
    "218": (r"9[1-6]\d{7}", 9),  # Libya
    "216": (r"3(?:001|[12]40)\d{4}|(?:(?:[259]\d|4[0-8])\d|3(?:1[1-35]|6[0-4]|91))\d{5}", 8),  # Tunisia
    "213": (r"5(?:4[0-29]|6[0-5])\d{6}|(?:55|6\d|7[7-9])\d{7}", 9),  # Algeria
    "212": (r"(?:6(?:[0-79]\d|8[0-247-9])|7(?:[016-8]\d|2[0-8]|3[01]|5[0-5]))\d{6}", 9),  # Morocco
    "249": (r"(?:1[0-2]|9[0-3569])\d{7}", 9),  # Sudan
    "222": (r"[2-4][0-46-9]\d{6}", 8),  # Mauritania
    "252": (r"(?:(?:15|(?:3[59]|4[89]|6\d|7[0-35-9]|8[08])\d|9(?:0\d|[2-9]))\d|2(?:4\d|8))\d{5}|(?:[67]\d\d|904)\d{5}", 9),  # Somalia
    "253": (r"77\d{6}", 8),  # Djibouti
    "269": (r"[34]\d{6}", 7),  # Comoros
    "90": (r"5(?:61(?:011|61\d)|82[2-5]\d\d)\d{4}|5(?:[03-5]\d|1[06]|24|6[24]|7[245]|9[46])\d{7}", 10),  # Turkey
    "98": (r"9(?:(?:0[0-5]|[13]\d|2[0-3])\d\d|9(?:[0-46]\d\d|5(?:10|5\d)|8(?:[12]\d|3[0-2]|88)|9(?:[0-359]\d|69|77|8[7-9])))\d{5}", 10),  # Iran
}

# A bare 01xxxxxxxxx is Egyptian — that is how every existing row is written.
# Gulf mobiles are 5xxxxxxxx in both SA and AE, so a bare Gulf national number
# cannot be told apart from its neighbour's: those must carry a country code.
DEFAULT_COUNTRY = "20"


def normalize_mobile(raw):
    """Return the number as +<cc><nsn>, or None when it is not a mobile we accept."""
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"\D", "", raw)          # drops +, spaces, dashes, parentheses
    if not digits:
        return None
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0"):
        digits = DEFAULT_COUNTRY + digits[1:]

    for code, (pattern, _longest) in MOBILE_RULES.items():
        if not digits.startswith(code):
            continue
        national = digits[len(code):]
        # Some people keep the trunk 0 after the country code (+20 010…).
        if national.startswith("0"):
            national = national[1:]
        if re.fullmatch(pattern, national):
            return "+" + code + national
    return None
