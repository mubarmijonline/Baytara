# Exports libphonenumber's mobile rules for the Arab League states plus Turkey and Iran.
import json, sys, phonenumbers
from phonenumbers import PhoneMetadata
REGIONS = ["EG","SA","AE","KW","QA","BH","OM","JO","LB","SY","IQ","PS","YE","LY","TN","DZ","MA","SD","MR","SO","DJ","KM","TR","IR"]
out = []
for r in REGIONS:
    md = PhoneMetadata.metadata_for_region(r)
    mob = md.mobile
    out.append({"iso": r, "dial": str(md.country_code), "pattern": mob.national_number_pattern,
                "lengths": list(mob.possible_length), "example": mob.example_number,
                "national_prefix": md.national_prefix})
json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
for x in out: print(x["iso"], x["dial"], x["lengths"], x["example"], x["national_prefix"], x["pattern"][:70])
