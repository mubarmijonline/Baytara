// Mobile-number rules, ported from backend/app/services/phone.py via
// frontend/web/src/lib/validate.js. All three must agree.
//
// This matters more than ordinary form validation: the number is burnt into the video
// watermark, so a wrong one weakens content protection as much as a missing one. The
// server still decides -- this only saves a round trip and lets the field say what is
// wrong while the user is still looking at it.

/// dial code -> (mobile national number pattern, longest national number). From
/// libphonenumber 9.0.44 (Google's phone metadata, the dataset Android uses), mobile type only.
/// Regenerate rather than edit by hand: docs/milestones/32-mena-phone-codes.md.
final Map<String, (RegExp, int)> _mobileRules = {
  '20': (RegExp(r'^(?:1[0-25]\d{8})$'), 10), // Egypt
  '966': (
    RegExp(r'^(?:579[0-8]\d{5}|5(?:[013-689]\d|7[0-8])\d{6})$'),
    9,
  ), // Saudi Arabia
  '971': (RegExp(r'^(?:5[02-68]\d{7})$'), 9), // United Arab Emirates
  '965': (
    RegExp(
      r'^(?:(?:41\d\d|5(?:(?:[05]\d|1[0-7]|6[56])\d|2(?:22|5[25])|7(?:55|77)|88[58]|999)|6(?:(?:0[034679]|5[015-9]|6\d)\d|1(?:00|11|6[16])|2[26]2|3[36]3|4[46]4|7(?:0[013-9]|[67]\d)|8[68]8|9(?:[069]\d|3[039]))|9(?:(?:[04679]\d|8[057-9])\d|1(?:00|1[01]|99)|2(?:00|2\d)|3(?:00|3[03])|5(?:00|5\d)))\d{4})$',
    ),
    8,
  ), // Kuwait
  '974': (RegExp(r'^(?:[35-7]\d{7})$'), 8), // Qatar
  '973': (
    RegExp(
      r'^(?:(?:3(?:[0-79]\d|8[0-57-9])\d|6(?:3(?:00|33|6[16])|441|6(?:3[03-9]|[69]\d|7[0-689])))\d{4})$',
    ),
    8,
  ), // Bahrain
  '968': (
    RegExp(r'^(?:(?:1505|90[1-9]\d)\d{4}|(?:7[124-9]|9[1-9])\d{6})$'),
    8,
  ), // Oman
  '962': (
    RegExp(r'^(?:(?:427|7(?:11|[29]\d|[78][0-25-9]))\d{6})$'),
    9,
  ), // Jordan
  '961': (
    RegExp(r'^(?:(?:(?:3|81)\d|7(?:[01]\d|6[013-9]|8[7-9]|9[0-4]))\d{5})$'),
    8,
  ), // Lebanon
  '963': (RegExp(r'^(?:(?:50|9[03-689])\d{7})$'), 9), // Syria
  '964': (RegExp(r'^(?:7[3-9]\d{8})$'), 10), // Iraq
  '970': (RegExp(r'^(?:5[69]\d{7})$'), 9), // Palestine
  '967': (RegExp(r'^(?:7[0-378]\d{7})$'), 9), // Yemen
  '218': (RegExp(r'^(?:9[1-6]\d{7})$'), 9), // Libya
  '216': (
    RegExp(
      r'^(?:3(?:001|[12]40)\d{4}|(?:(?:[259]\d|4[0-8])\d|3(?:1[1-35]|6[0-4]|91))\d{5})$',
    ),
    8,
  ), // Tunisia
  '213': (
    RegExp(r'^(?:5(?:4[0-29]|6[0-5])\d{6}|(?:55|6\d|7[7-9])\d{7})$'),
    9,
  ), // Algeria
  '212': (
    RegExp(
      r'^(?:(?:6(?:[0-79]\d|8[0-247-9])|7(?:[016-8]\d|2[0-8]|3[01]|5[0-5]))\d{6})$',
    ),
    9,
  ), // Morocco
  '249': (RegExp(r'^(?:(?:1[0-2]|9[0-3569])\d{7})$'), 9), // Sudan
  '222': (RegExp(r'^(?:[2-4][0-46-9]\d{6})$'), 8), // Mauritania
  '252': (
    RegExp(
      r'^(?:(?:(?:15|(?:3[59]|4[89]|6\d|7[0-35-9]|8[08])\d|9(?:0\d|[2-9]))\d|2(?:4\d|8))\d{5}|(?:[67]\d\d|904)\d{5})$',
    ),
    9,
  ), // Somalia
  '253': (RegExp(r'^(?:77\d{6})$'), 8), // Djibouti
  '269': (RegExp(r'^(?:[34]\d{6})$'), 7), // Comoros
  '90': (
    RegExp(
      r'^(?:5(?:61(?:011|61\d)|82[2-5]\d\d)\d{4}|5(?:[03-5]\d|1[06]|24|6[24]|7[245]|9[46])\d{7})$',
    ),
    10,
  ), // Turkey
  '98': (
    RegExp(
      r'^(?:9(?:(?:0[0-5]|[13]\d|2[0-3])\d\d|9(?:[0-46]\d\d|5(?:10|5\d)|8(?:[12]\d|3[0-2]|88)|9(?:[0-359]\d|69|77|8[7-9])))\d{5})$',
    ),
    10,
  ), // Iran
};

/// A bare 01xxxxxxxxx is Egyptian -- that is how every existing row is written. Gulf
/// mobiles are 5xxxxxxxx in both SA and AE, so a bare Gulf national number cannot be told
/// apart from its neighbour's and must carry a country code.
const String defaultDial = '20';

class Country {
  const Country(this.iso, this.dial, this.flag, this.example);
  final String iso;
  final String dial;
  final String flag;

  /// A real-shaped national number, used as the placeholder so the field shows the length
  /// and opening digits the country actually uses.
  final String example;
}

/// In the order the picker offers them. Egypt leads because it is the default market.
const List<Country> countries = [
  Country('EG', '20', '🇪🇬', '1024527770'),
  Country('SA', '966', '🇸🇦', '512345678'),
  Country('AE', '971', '🇦🇪', '501234567'),
  Country('KW', '965', '🇰🇼', '51234567'),
  Country('QA', '974', '🇶🇦', '33123456'),
  Country('BH', '973', '🇧🇭', '36123456'),
  Country('OM', '968', '🇴🇲', '91234567'),
  Country('JO', '962', '🇯🇴', '790123456'),
  Country('LB', '961', '🇱🇧', '71123456'),
  Country('SY', '963', '🇸🇾', '944567890'),
  Country('IQ', '964', '🇮🇶', '7912345678'),
  Country('PS', '970', '🇵🇸', '599123456'),
  Country('YE', '967', '🇾🇪', '712345678'),
  Country('LY', '218', '🇱🇾', '912345678'),
  Country('TN', '216', '🇹🇳', '20123456'),
  Country('DZ', '213', '🇩🇿', '551234567'),
  Country('MA', '212', '🇲🇦', '650123456'),
  Country('SD', '249', '🇸🇩', '911231234'),
  Country('MR', '222', '🇲🇷', '22123456'),
  Country('SO', '252', '🇸🇴', '71123456'),
  Country('DJ', '253', '🇩🇯', '77831001'),
  Country('KM', '269', '🇰🇲', '3212345'),
  Country('TR', '90', '🇹🇷', '5012345678'),
  Country('IR', '98', '🇮🇷', '9123456789'),
];

Country countryFor(String dial) =>
    countries.firstWhere((c) => c.dial == dial, orElse: () => countries.first);

/// The number as `+<cc><nsn>`, or an empty string when it is not a mobile we accept.
String normalizeMobile(String? raw) {
  if (raw == null) return '';
  var digits = raw.replaceAll(RegExp(r'\D'), '');
  if (digits.isEmpty) return '';
  if (digits.startsWith('00')) digits = digits.substring(2);
  if (digits.startsWith('0')) digits = defaultDial + digits.substring(1);

  for (final entry in _mobileRules.entries) {
    final code = entry.key;
    if (!digits.startsWith(code)) continue;
    var national = digits.substring(code.length);
    // Some people keep the trunk 0 after the country code (+20 010...).
    if (national.startsWith('0')) national = national.substring(1);
    if (entry.value.$1.hasMatch(national)) {
      return '+$code$national';
    }
  }
  return '';
}

/// Digits only, never a leading zero. The trunk 0 belongs to dialling inside a country and
/// the picker has already said which country this is; typing it would produce +20 0102...,
/// one digit too long but still reading as valid to a human.
String nationalDigits(String? raw) =>
    (raw ?? '').replaceAll(RegExp(r'\D'), '').replaceAll(RegExp(r'^0+'), '');

int nationalLength(String dial) => _mobileRules[dial]?.$2 ?? 15;

bool isValidNational(String dial, String national) {
  final rule = _mobileRules[dial];
  if (rule == null) return false;
  return rule.$1.hasMatch(national);
}

String composeMobile(String dial, String national) {
  final digits = nationalDigits(national);
  return isValidNational(dial, digits) ? '+$dial$digits' : '';
}

/// Seeds the picker from whatever is already stored, and lets someone paste a full
/// international number into the national box without it turning into nonsense.
({String dial, String national, bool matched}) splitMobile(String? value) {
  final e164 = normalizeMobile(value);
  if (e164.isEmpty) {
    return (dial: defaultDial, national: nationalDigits(value), matched: false);
  }
  final digits = e164.substring(1);
  final dial = _mobileRules.keys.firstWhere(
    digits.startsWith,
    orElse: () => defaultDial,
  );
  return (dial: dial, national: digits.substring(dial.length), matched: true);
}

/// Deliberately loose, and the same shape the server's Email field accepts: one @,
/// something either side, a dot in the domain. Anything stricter rejects real addresses,
/// and the server is the one that has to agree anyway.
bool isEmail(String? value) =>
    value != null &&
    RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]{2,}$').hasMatch(value.trim());

/// The server's floor (RegisterSchema in backend/app/api/v1/auth.py).
const int minPasswordLength = 8;
