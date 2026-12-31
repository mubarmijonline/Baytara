"""How a learner's name is written on a certificate: in Arabic, in English, or both.

An account holds one name, in whichever letters its owner typed. The other spelling is asked
for on the certificate page and kept in name_ar / name_en.

«د.» is a claim about a person, and this page is what a farm checks it against. So it is
written only for an account verified as a veterinarian, and a title somebody typed into
their own name is dropped.
"""
import re

ARABIC = re.compile(r"[ء-ي]")
LATIN = re.compile(r"[A-Za-z]")
_TITLE = re.compile(r"^\s*(?:(?:أ\s*\.\s*)?د\s*[./]\s*|(?:ال)?دكتور(?:ة|ه)?\s+|د\s+|(?:prof|dr|doctor)\b\s*[./]?\s*)+", re.I)


def bare(name):
    return " ".join(_TITLE.sub("", name or "").split())


def spelled(value, script):
    """Whether `value` is a name written wholly in one alphabet."""
    other = LATIN if script is ARABIC else ARABIC
    return bool(script.search(value or "")) and not other.search(value or "")


def certificate_names(user):
    """{"ar": ..., "en": ...}; a spelling nobody has given is None."""
    if user is None:
        return {"ar": None, "en": None}
    vet = bool(user.is_baytarian) and not user.is_vet_student
    found = {}
    for key, own, script, title in (("ar", user.name_ar, ARABIC, "د. "), ("en", user.name_en, LATIN, "Dr. ")):
        name = next((bare(n) for n in (own, user.name) if n and script.search(n) and bare(n)), None)
        found[key] = (title if vet else "") + name if name else None
    return found
