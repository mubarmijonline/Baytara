// Mirrors backend/app/services/phone.py so the form can say what is wrong before
// the round trip. The server still decides — this only saves a rejected request.

// country code -> [mobile national number pattern, longest national number]. From
// libphonenumber 9.0.44 (Google's phone metadata, the dataset Android uses), mobile type only.
// Regenerate rather than edit by hand: docs/milestones/32-mena-phone-codes.md.
const MOBILE_RULES = {
  20: [/^(?:1[0-25]\d{8})$/, 10],  // Egypt
  966: [/^(?:579[0-8]\d{5}|5(?:[013-689]\d|7[0-8])\d{6})$/, 9],  // Saudi Arabia
  971: [/^(?:5[02-68]\d{7})$/, 9],  // United Arab Emirates
  965: [/^(?:(?:41\d\d|5(?:(?:[05]\d|1[0-7]|6[56])\d|2(?:22|5[25])|7(?:55|77)|88[58]|999)|6(?:(?:0[034679]|5[015-9]|6\d)\d|1(?:00|11|6[16])|2[26]2|3[36]3|4[46]4|7(?:0[013-9]|[67]\d)|8[68]8|9(?:[069]\d|3[039]))|9(?:(?:[04679]\d|8[057-9])\d|1(?:00|1[01]|99)|2(?:00|2\d)|3(?:00|3[03])|5(?:00|5\d)))\d{4})$/, 8],  // Kuwait
  974: [/^(?:[35-7]\d{7})$/, 8],  // Qatar
  973: [/^(?:(?:3(?:[0-79]\d|8[0-57-9])\d|6(?:3(?:00|33|6[16])|441|6(?:3[03-9]|[69]\d|7[0-689])))\d{4})$/, 8],  // Bahrain
  968: [/^(?:(?:1505|90[1-9]\d)\d{4}|(?:7[124-9]|9[1-9])\d{6})$/, 8],  // Oman
  962: [/^(?:(?:427|7(?:11|[29]\d|[78][0-25-9]))\d{6})$/, 9],  // Jordan
  961: [/^(?:(?:(?:3|81)\d|7(?:[01]\d|6[013-9]|8[7-9]|9[0-4]))\d{5})$/, 8],  // Lebanon
  963: [/^(?:(?:50|9[03-689])\d{7})$/, 9],  // Syria
  964: [/^(?:7[3-9]\d{8})$/, 10],  // Iraq
  970: [/^(?:5[69]\d{7})$/, 9],  // Palestine
  967: [/^(?:7[0-378]\d{7})$/, 9],  // Yemen
  218: [/^(?:9[1-6]\d{7})$/, 9],  // Libya
  216: [/^(?:3(?:001|[12]40)\d{4}|(?:(?:[259]\d|4[0-8])\d|3(?:1[1-35]|6[0-4]|91))\d{5})$/, 8],  // Tunisia
  213: [/^(?:5(?:4[0-29]|6[0-5])\d{6}|(?:55|6\d|7[7-9])\d{7})$/, 9],  // Algeria
  212: [/^(?:(?:6(?:[0-79]\d|8[0-247-9])|7(?:[016-8]\d|2[0-8]|3[01]|5[0-5]))\d{6})$/, 9],  // Morocco
  249: [/^(?:(?:1[0-2]|9[0-3569])\d{7})$/, 9],  // Sudan
  222: [/^(?:[2-4][0-46-9]\d{6})$/, 8],  // Mauritania
  252: [/^(?:(?:(?:15|(?:3[59]|4[89]|6\d|7[0-35-9]|8[08])\d|9(?:0\d|[2-9]))\d|2(?:4\d|8))\d{5}|(?:[67]\d\d|904)\d{5})$/, 9],  // Somalia
  253: [/^(?:77\d{6})$/, 8],  // Djibouti
  269: [/^(?:[34]\d{6})$/, 7],  // Comoros
  90: [/^(?:5(?:61(?:011|61\d)|82[2-5]\d\d)\d{4}|5(?:[03-5]\d|1[06]|24|6[24]|7[245]|9[46])\d{7})$/, 10],  // Turkey
  98: [/^(?:9(?:(?:0[0-5]|[13]\d|2[0-3])\d\d|9(?:[0-46]\d\d|5(?:10|5\d)|8(?:[12]\d|3[0-2]|88)|9(?:[0-359]\d|69|77|8[7-9])))\d{5})$/, 10],  // Iran
};

const DEFAULT_COUNTRY = '20';

// Returns the number as +<cc><nsn>, or '' when it is not a mobile we accept.
export function normalizeMobile(raw) {
  if (typeof raw !== 'string') return '';
  let digits = raw.replace(/\D/g, '');
  if (!digits) return '';
  if (digits.startsWith('00')) digits = digits.slice(2);
  if (digits.startsWith('0')) digits = DEFAULT_COUNTRY + digits.slice(1);

  for (const [code, [pattern]] of Object.entries(MOBILE_RULES)) {
    if (!digits.startsWith(code)) continue;
    let national = digits.slice(code.length);
    if (national.startsWith('0')) national = national.slice(1);
    if (pattern.test(national)) {
      return `+${code}${national}`;
    }
  }
  return '';
}

// The picker, in the order it is offered. Egypt leads because it is the default
// market; `example` is a real-shaped national number used as the placeholder, so
// the field shows the length and opening digits the country actually uses.
export const COUNTRIES = [
  { iso: 'EG', dial: '20', flag: '🇪🇬', example: '1024527770' },
  { iso: 'SA', dial: '966', flag: '🇸🇦', example: '512345678' },
  { iso: 'AE', dial: '971', flag: '🇦🇪', example: '501234567' },
  { iso: 'KW', dial: '965', flag: '🇰🇼', example: '51234567' },
  { iso: 'QA', dial: '974', flag: '🇶🇦', example: '33123456' },
  { iso: 'BH', dial: '973', flag: '🇧🇭', example: '36123456' },
  { iso: 'OM', dial: '968', flag: '🇴🇲', example: '91234567' },
  { iso: 'JO', dial: '962', flag: '🇯🇴', example: '790123456' },
  { iso: 'LB', dial: '961', flag: '🇱🇧', example: '71123456' },
  { iso: 'SY', dial: '963', flag: '🇸🇾', example: '944567890' },
  { iso: 'IQ', dial: '964', flag: '🇮🇶', example: '7912345678' },
  { iso: 'PS', dial: '970', flag: '🇵🇸', example: '599123456' },
  { iso: 'YE', dial: '967', flag: '🇾🇪', example: '712345678' },
  { iso: 'LY', dial: '218', flag: '🇱🇾', example: '912345678' },
  { iso: 'TN', dial: '216', flag: '🇹🇳', example: '20123456' },
  { iso: 'DZ', dial: '213', flag: '🇩🇿', example: '551234567' },
  { iso: 'MA', dial: '212', flag: '🇲🇦', example: '650123456' },
  { iso: 'SD', dial: '249', flag: '🇸🇩', example: '911231234' },
  { iso: 'MR', dial: '222', flag: '🇲🇷', example: '22123456' },
  { iso: 'SO', dial: '252', flag: '🇸🇴', example: '71123456' },
  { iso: 'DJ', dial: '253', flag: '🇩🇯', example: '77831001' },
  { iso: 'KM', dial: '269', flag: '🇰🇲', example: '3212345' },
  { iso: 'TR', dial: '90', flag: '🇹🇷', example: '5012345678' },
  { iso: 'IR', dial: '98', flag: '🇮🇷', example: '9123456789' },
];

export const DEFAULT_DIAL = DEFAULT_COUNTRY;

export function countryFor(dial) {
  return COUNTRIES.find((c) => c.dial === dial) || COUNTRIES[0];
}

// Digits only, and never a leading zero: the trunk 0 belongs to dialling inside a
// country, and the picker has already said which country this is. Typing it would
// make +20 0102… — a number one digit too long that reads as valid to a human.
export function nationalDigits(raw) {
  return String(raw ?? '').replace(/\D/g, '').replace(/^0+/, '');
}

export function nationalLength(dial) {
  return MOBILE_RULES[dial] ? MOBILE_RULES[dial][1] : 15;
}

export function isValidNational(dial, national) {
  const rule = MOBILE_RULES[dial];
  if (!rule) return false;
  return rule[0].test(national);
}

export function composeMobile(dial, national) {
  const digits = nationalDigits(national);
  return isValidNational(dial, digits) ? `+${dial}${digits}` : '';
}

// Seeds the picker from whatever is already stored, and lets someone paste a full
// international number into the national box without it turning into nonsense.
export function splitMobile(value) {
  const e164 = normalizeMobile(value);
  if (!e164) return { dial: DEFAULT_DIAL, national: nationalDigits(value), matched: false };
  const digits = e164.slice(1);
  const dial = Object.keys(MOBILE_RULES).find((cc) => digits.startsWith(cc)) || DEFAULT_DIAL;
  return { dial, national: digits.slice(dial.length), matched: true };
}

// Deliberately loose, and the same shape the server's Email field accepts: one @,
// something either side, a dot in the domain. Anything stricter rejects real
// addresses, and the server is the one that has to agree anyway.
export function isEmail(value) {
  return typeof value === 'string' && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value.trim());
}
