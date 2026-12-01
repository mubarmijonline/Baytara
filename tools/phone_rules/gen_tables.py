# Generates the mobile-rule tables for phone.py, validate.js and phone.dart from the
# libphonenumber export, so the three can never disagree. Prints the blocks as JSON.
import json, re, sys
rules = json.load(open(sys.argv[1]))
NAMES = {"EG": "Egypt", "SA": "Saudi Arabia", "AE": "United Arab Emirates", "KW": "Kuwait", "QA": "Qatar",
         "BH": "Bahrain", "OM": "Oman", "JO": "Jordan", "LB": "Lebanon", "SY": "Syria", "IQ": "Iraq",
         "PS": "Palestine", "YE": "Yemen", "LY": "Libya", "TN": "Tunisia", "DZ": "Algeria", "MA": "Morocco",
         "SD": "Sudan", "MR": "Mauritania", "SO": "Somalia", "DJ": "Djibouti", "KM": "Comoros",
         "TR": "Turkey", "IR": "Iran"}
# Placeholders the pickers already showed for the first seven; libphonenumber's for the rest.
KEEP_EXAMPLE = {"EG": "1024527770", "SA": "512345678", "AE": "501234567", "KW": "51234567",
                "QA": "33123456", "BH": "36123456", "OM": "91234567"}
flag = lambda iso: "".join(chr(0x1F1E6 + ord(c) - 65) for c in iso)
py, js, dart, js_c, dart_c = [], [], [], [], []
for r in rules:
    pat, mx, iso, dial = r["pattern"], max(r["lengths"]), r["iso"], r["dial"]
    ex = KEEP_EXAMPLE.get(iso, r["example"])
    assert re.fullmatch(pat, ex), (iso, ex)
    assert re.fullmatch(pat, r["example"]), iso
    py.append(f'    "{dial}": (r"{pat}", {mx}),  # {NAMES[iso]}')
    js.append(f"  {dial}: [/^(?:{pat})$/, {mx}],  // {NAMES[iso]}")
    dart.append(f"  '{dial}': (RegExp(r'^(?:{pat})$'), {mx}), // {NAMES[iso]}")
    js_c.append(f"  {{ iso: '{iso}', dial: '{dial}', flag: '{flag(iso)}', example: '{ex}' }},")
    dart_c.append(f"  Country('{iso}', '{dial}', '{flag(iso)}', '{ex}'),")
json.dump({"py": "\n".join(py), "js": "\n".join(js), "dart": "\n".join(dart),
           "js_countries": "\n".join(js_c), "dart_countries": "\n".join(dart_c)},
          open(sys.argv[2], "w"), ensure_ascii=False)
print(len(rules), "countries; every example matches its pattern")
