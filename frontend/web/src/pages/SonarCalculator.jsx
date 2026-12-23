// حاسبة قياسات السونار التناسلي (milestone 29).
//
// The client's calculator (docs/reference/Baytara_sonar_v7_2.html), in Baytara's brand and
// behind sign-in. The formulas live on the server (backend/app/services/sonar.py): this
// page only collects measurements and shows what came back, so a visitor who is not signed
// in has neither the tool nor its formulas. Every case is saved to the account.
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, ChevronDown, ClipboardCopy, MessageCircle, Plus, Trash2, TriangleAlert } from 'lucide-react';
import { Container } from '../components/Primitives.jsx';
import PageHero from '../components/PageHero.jsx';
import { colors } from '../theme/tokens.js';
import { auth } from '../lib/api.js';
import { useAuth } from '../lib/auth.jsx';
import { useI18n } from '../lib/i18n.jsx';

const SPECIES = ['bovine', 'buffalo', 'equine', 'camelid', 'ovine', 'caprine', 'canine_small', 'canine_large', 'feline'];
// Dogs and cats are measured on four things only, and aged in weeks.
const SMALL = ['canine_small', 'canine_large', 'feline'];
const NO_PLACENTOMES = ['equine', 'camelid', ...SMALL];
const usesMeasure = (species, m) => !(NO_PLACENTOMES.includes(species) && m === 'placentome')
  && !(SMALL.includes(species) && ['eye_orbit', 'hl'].includes(m));
const MEASURES = ['vesicle', 'eye_orbit', 'crl', 'bpd', 'hl', 'trunk', 'placentome'];
const MAX_MM = 1000;

// A phone set to Arabic types ٤٥٫٥, which <input type="number"> throws away without a word.
// The client's file reads those digits and either comma, so this does too.
export function parseMm(raw) {
  const text = String(raw ?? '').trim()
    .replace(/[٠-٩]/g, (d) => d.charCodeAt(0) - 0x0660)
    .replace(/[۰-۹]/g, (d) => d.charCodeAt(0) - 0x06f0)
    .replace(/[,،٫]/g, '.');
  return text === '' ? null : Number(text);
}

const COPY = {
  ar: {
    breadcrumb: 'الرئيسية › الأدوات › حاسبة السونار',
    title: 'حاسبة قياسات السونار التناسلي',
    subtitle: 'احسب عمر الحمل وميعاد الولادة المتوقع من قياسات السونار، واحتفظ بسجل حالاتك في حسابك.',
    species: { bovine: 'الأبقار', buffalo: 'الجاموس', equine: 'الخيول', camelid: 'الإبل', ovine: 'الأغنام', caprine: 'الماعز',
      canine_small: 'كلاب صغيرة', canine_large: 'كلاب متوسطة وكبيرة', feline: 'القطط' },
    speciesNote: { canine_small: 'أقل من 10 كجم', canine_large: 'أكبر من 10 كجم' },
    measures: {
      vesicle: ['قطر الحويصلة / كيس الحمل', 'GSD'], eye_orbit: ['محجر العين', 'Eye'], crl: ['طول الجنين', 'CRL'],
      bpd: ['قطر الرأس', 'BPD'], hl: ['طول الرأس', 'HL'], trunk: ['قطر الجذع', 'Trunk'], placentome: ['الفلقيات', 'Placentomes'],
    },
    special: {
      equine: { vesicle: ['الحويصلة', 'EV'], trunk: ['قطر البطن/الجذع', 'ABD'] },
      camelid: { vesicle: ['الحويصلة / كيس الحمل', 'GSD'], trunk: ['قطر البطن/الجذع', 'TD'] },
      small: { vesicle: ['كيس الحمل الداخلي', 'ICC'], trunk: ['قطر الجسم/البطن', 'BD'] },
    },
    label: 'رقم / اسم الحالة (اختياري)', labelPh: 'مثال: بقرة رقم 45',
    examDate: 'تاريخ الفحص',
    stepSpecies: 'الفصيلة', stepMeasures: 'القياسات', stepCase: 'بيانات الحالة',
    entered: (n, of) => `${n} من ${of}`,
    hint: 'أدخل القياسات المتاحة لديك بالمليمتر واترك الباقي فارغاً. يكفي قياس واحد.',
    calc: 'احسب العمر وسجّل الحالة', working: 'جارٍ الحساب…',
    result: 'النتيجة', age: 'متوسط العمر التقديري',
    days: (n) => `${n} يوم`, ageLine: (m, d) => (m === 0 ? 'أقل من شهر' : `${m} شهر و ${d} يوم`),
    weeksLine: (w, d) => `${w} أسبوع${d > 0 ? ` و ${d} يوم` : ''}`,
    expected: 'ميعاد الولادة المتوقع', atTerm: 'مكتمل النمو / على وشك الولادة',
    remaining: (n, g) => `متبقٍ ${n} يوم من مدة حمل ${g} يوم`,
    range: (a, b) => `التقديرات بين ${a} و ${b} يوم`,
    beyond: 'أكبر من مدة الحمل كاملة: راجع هذا القياس',
    perMeasure: 'التقدير لكل قياس',
    average: 'المتوسط', newCase: 'حالة جديدة', details: 'التفاصيل',
    copy: 'نسخ التقرير', copied: 'تم نسخ التقرير.', share: 'إرسال على واتساب',
    history: 'سجل الحالات', noHistory: 'لا توجد حالات محفوظة بعد.', more: 'عرض المزيد',
    del: 'حذف', delConfirm: (label) => `حذف حالة "${label}"؟ لا يمكن التراجع.`, delFailed: 'تعذّر الحذف. حاول مرة أخرى.',
    clear: 'مسح السجل كله', clearConfirm: 'مسح كل الحالات المحفوظة؟ لا يمكن التراجع.',
    noLabel: 'بدون رقم',
    reportTitle: 'تقرير فحص السونار التناسلي - منصة بيطرة',
    report: { case: 'حالة', measures: 'القياسات', age: 'العمر التقديري', birth: 'الولادة المتوقعة' },
    gateTitle: 'الحاسبة متاحة لأعضاء بيطرة',
    gateBody: 'سجّل الدخول أو أنشئ حساباً مجانياً لاستخدام الحاسبة وحفظ حالاتك والرجوع لها من الموقع أو التطبيق.',
    signIn: 'تسجيل الدخول', register: 'إنشاء حساب مجاني',
    disclaimer: 'النتائج تقديرية للمساعدة، ولا تغني عن تقدير الطبيب البيطري للحالة.',
    groupSac: 'الحويصلة والفلقيات', groupSacEquine: 'الحويصلة', groupSacSmall: 'كيس الحمل', groupFetus: 'قياسات الجنين',
    progress: (p) => `${p}% من مدة الحمل`,
    conception: 'الإخصاب التقريبي', examDay: 'يوم الفحص', birthDay: 'الولادة المتوقعة',
    emptyTitle: 'ستظهر النتيجة هنا',
    steps: ['اختر الفصيلة', 'أدخل قياساً واحداً أو أكثر بالمليمتر', 'احصل على العمر وميعاد الولادة. سيتم حفظ الحالة في حسابك، ويمكنك مسح السجل في أي وقت'],
    gestationRef: 'مدة الحمل المعتمدة في الحاسبة',
    count: (n) => `${n} حالة`,
    errors: {
      no_measurements: 'أدخل قياساً واحداً على الأقل.',
      out_of_range: 'قيمة غير منطقية: يجب أن تكون أكبر من صفر وحتى 1000 مم.',
      bad_number: 'أدخل رقماً صحيحاً.', bad_date: 'تاريخ الفحص لا يمكن أن يكون في المستقبل.',
      generic: 'تعذّر الحساب. حاول مرة أخرى.',
    },
  },
  en: {
    breadcrumb: 'Home › Tools › Ultrasound calculator',
    title: 'Reproductive ultrasound calculator',
    subtitle: 'Estimate gestational age and the expected birth date from ultrasound measurements, and keep your cases in your account.',
    species: { bovine: 'Cattle', buffalo: 'Buffalo', equine: 'Horses', camelid: 'Camels', ovine: 'Sheep', caprine: 'Goats',
      canine_small: 'Small dogs', canine_large: 'Medium and large dogs', feline: 'Cats' },
    speciesNote: { canine_small: 'under 10 kg', canine_large: 'over 10 kg' },
    measures: {
      vesicle: ['Vesicle / gestational sac', 'GSD'], eye_orbit: ['Eye orbit', ''], crl: ['Crown-rump length', 'CRL'],
      bpd: ['Biparietal diameter', 'BPD'], hl: ['Head length', 'HL'], trunk: ['Trunk diameter', ''], placentome: ['Placentomes', ''],
    },
    special: {
      equine: { vesicle: ['Embryonic vesicle', 'EV'], trunk: ['Abdominal/trunk diameter', 'ABD'] },
      camelid: { trunk: ['Abdominal/trunk diameter', 'TD'] },
      small: { vesicle: ['Inner chorionic cavity', 'ICC'], trunk: ['Body/abdominal diameter', 'BD'] },
    },
    label: 'Case number / name (optional)', labelPh: 'e.g. cow 45',
    examDate: 'Exam date',
    stepSpecies: 'Species', stepMeasures: 'Measurements', stepCase: 'Case details',
    entered: (n, of) => `${n} of ${of}`,
    hint: 'Enter the measurements you have, in millimetres, and leave the rest empty. One is enough.',
    calc: 'Calculate and save the case', working: 'Calculating…',
    result: 'Result', age: 'Estimated average age',
    days: (n) => `${n} days`, ageLine: (m, d) => (m === 0 ? 'under a month' : `${m} months ${d} days`),
    weeksLine: (w, d) => `${w} weeks${d > 0 ? ` ${d} days` : ''}`,
    expected: 'Expected birth', atTerm: 'At term / about to give birth',
    remaining: (n, g) => `${n} days left of a ${g}-day gestation`,
    range: (a, b) => `Estimates range from ${a} to ${b} days`,
    beyond: 'Longer than a full gestation: check this measurement',
    perMeasure: 'Estimate per measurement',
    average: 'Average', newCase: 'New case', details: 'Details',
    copy: 'Copy report', copied: 'Report copied.', share: 'Send on WhatsApp',
    history: 'Case history', noHistory: 'No saved cases yet.', more: 'Show more',
    del: 'Delete', delConfirm: (label) => `Delete the case "${label}"? This cannot be undone.`, delFailed: 'Could not delete. Try again.',
    clear: 'Clear all history', clearConfirm: 'Delete every saved case? This cannot be undone.',
    noLabel: 'unnamed',
    reportTitle: 'Reproductive ultrasound report - Baytara',
    report: { case: 'Case', measures: 'Measurements', age: 'Estimated age', birth: 'Expected birth' },
    gateTitle: 'The calculator is for Baytara members',
    gateBody: 'Sign in or create a free account to use the calculator, save your cases and open them again on the website or in the app.',
    signIn: 'Sign in', register: 'Create a free account',
    disclaimer: 'Results are estimates to assist you and do not replace a veterinarian’s judgement of the case.',
    groupSac: 'Vesicle and placentomes', groupSacEquine: 'Vesicle', groupSacSmall: 'Gestational sac', groupFetus: 'Fetal measurements',
    progress: (p) => `${p}% of gestation`,
    conception: 'Approx. conception', examDay: 'Exam day', birthDay: 'Expected birth',
    emptyTitle: 'Your result appears here',
    steps: ['Choose the species', 'Enter one or more measurements in mm', 'Get the age and expected birth. The case is saved to your account, and you can clear your history at any time'],
    gestationRef: 'Gestation lengths used by the calculator',
    count: (n) => `${n} case(s)`,
    errors: {
      no_measurements: 'Enter at least one measurement.',
      out_of_range: 'That value is not plausible: it must be above zero and at most 1000 mm.',
      bad_number: 'Enter a valid number.', bad_date: 'The exam date cannot be in the future.',
      generic: 'Could not calculate. Try again.',
    },
  },
};

// Gestation lengths the server uses (services/sonar.py GESTATION_DAYS), shown as reference.
// Display only: every number in a result comes from the server.
const GESTATION = { bovine: 283, buffalo: 310, equine: 340, camelid: 385, ovine: 150, caprine: 150,
  canine_small: 63, canine_large: 63, feline: 65 };
const SAC = ['vesicle', 'placentome'];
const FETUS = ['eye_orbit', 'crl', 'bpd', 'hl', 'trunk'];

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function shiftDays(iso, days) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

// Western digits in Arabic too: the ages and millimetres beside these dates use them.
function formatDate(iso, lang) {
  if (!iso) return '';
  return new Date(`${iso}T00:00:00`).toLocaleDateString(lang === 'en' ? 'en-GB' : 'ar-EG-u-nu-latn', { year: 'numeric', month: 'short', day: 'numeric' });
}

// The layout of the client's V7.2 report: one numbered block per case, with its measurements.
// The asterisks are WhatsApp's bold.
export function reportText(exams, c, lang) {
  const cases = exams.map((e, i) => {
    const r = e.result;
    const measures = r.per_measure.map((m) => `${measureShort(c, e.species, m.measure)}: ${m.mm}mm`).join(' | ');
    const birth = r.at_term ? c.atTerm : formatDate(r.expected_birth, lang);
    return [
      `${i + 1}. *${c.report.case} (${e.label || c.noLabel})* [${c.species[e.species]}]`,
      `   - ${c.report.measures}: ${measures}`,
      `   - ${c.report.age}: ${c.days(r.age_days)} (${ageText(c, r)})`,
      `   - ${c.report.birth}: ${birth}`,
    ].join('\n');
  });
  return `*${c.reportTitle}:*\n\n${cases.join('\n\n')}`;
}

const whatsapp = (text) => `https://wa.me/?text=${encodeURIComponent(text)}`;

// Months for the large animals, weeks for dogs and cats, as the client's file shows them.
function ageText(c, r) {
  return r.age_unit === 'weeks' ? c.weeksLine(r.weeks, r.week_days) : c.ageLine(r.months, r.extra_days);
}

// [name, abbreviation]: some measurements go by another name in horses, camels, dogs and cats.
function measureParts(c, species, m) {
  return c.special[SMALL.includes(species) ? 'small' : species]?.[m] || c.measures[m];
}
const measureLabel = (c, species, m) => measureParts(c, species, m).filter(Boolean).join(' ');
const measureShort = (c, species, m) => {
  const [name, code] = measureParts(c, species, m);
  return /^[A-Z]+$/.test(code) ? code : name;
};

/** What each measurement said on its own, so a vet sees whether they agree. */
function MeasureList({ exam, c }) {
  const r = exam.result;
  return (
    <div className="sonar-measures">
      <ul aria-label={c.perMeasure}>
        {r.per_measure.map((m) => {
          const [name, code] = measureParts(c, exam.species, m.measure);
          return (
            <li key={m.measure} className={m.beyond_term ? 'is-bad' : undefined}>
              <span>{name} {code && <bdi>{code}</bdi>}</span>
              <span className="sonar-mm" dir="ltr">{m.mm} mm</span>
              <b>{m.beyond_term && <TriangleAlert size={14} aria-hidden="true" />}{c.days(m.age_days)}</b>
            </li>
          );
        })}
      </ul>
      {r.per_measure.length > 1 && <p className="sonar-range">{c.range(r.range_days[0], r.range_days[1])}</p>}
      {r.per_measure.some((m) => m.beyond_term) && <p role="note" className="sonar-warn">{c.beyond}</p>}
    </div>
  );
}

function ResultPanel({ exam, c, lang, onCopy, onNew }) {
  const r = exam.result;
  const pct = Math.min(100, Math.round((r.age_days / r.gestation_days) * 100));
  return (
    <div className="sonar-result">
      <div aria-live="polite">
        <div className="sonar-result-head">
          <span className="sonar-pill">{c.species[exam.species]}</span>
          <strong>{exam.label || c.noLabel}</strong>
        </div>
        <div className="sonar-result-label">{c.age}</div>
        <div className="sonar-result-age">{c.days(r.age_days)} <span>{ageText(c, r)}</span></div>
        <div className="sonar-birth">
          <span>{c.expected}</span>
          <b>{r.at_term ? c.atTerm : formatDate(r.expected_birth, lang)}</b>
          {!r.at_term && <small>{c.remaining(r.days_remaining, r.gestation_days)}</small>}
        </div>
      </div>
      <div className="sonar-progress" role="img" aria-label={c.progress(pct)}>
        <div className="sonar-progress-bar" style={{ width: `${pct}%` }} />
      </div>
      <dl className="sonar-dates">
        <div><dt>{c.conception}</dt><dd>{formatDate(shiftDays(r.exam_date, -r.age_days), lang)}</dd></div>
        <div><dt>{c.examDay}</dt><dd>{formatDate(r.exam_date, lang)}</dd></div>
      </dl>
      <div className="sonar-result-foot"><MeasureList exam={exam} c={c} /></div>
      <div className="sonar-result-actions">
        <a href={whatsapp(reportText([exam], c, lang))} target="_blank" rel="noopener noreferrer" className="sonar-small"><MessageCircle size={16} aria-hidden="true" /> {c.share}</a>
        <button type="button" onClick={() => onCopy([exam])} className="sonar-small"><ClipboardCopy size={16} aria-hidden="true" /> {c.copy}</button>
        <button type="button" onClick={onNew} className="sonar-small"><Plus size={16} aria-hidden="true" /> {c.newCase}</button>
      </div>
    </div>
  );
}

function EmptyPanel({ c }) {
  return (
    <div className="sonar-result is-empty">
      <Activity size={30} color={colors.gold} aria-hidden="true" />
      <h2>{c.emptyTitle}</h2>
      <ol className="sonar-steps">
        {c.steps.map((s, i) => <li key={s}><span>{i + 1}</span>{s}</li>)}
      </ol>
      <div className="sonar-ref">
        <div className="sonar-ref-title">{c.gestationRef}</div>
        <div className="sonar-ref-grid">
          {SPECIES.map((s) => <div key={s}><span>{c.species[s]}</span><b>{c.days(GESTATION[s])}</b></div>)}
        </div>
      </div>
    </div>
  );
}

function SignInGate({ c }) {
  return (
    <div className="sonar-gate">
      <Activity size={34} color={colors.accent} aria-hidden="true" />
      <h2>{c.gateTitle}</h2>
      <p>{c.gateBody}</p>
      <div className="sonar-gate-actions">
        <Link to="/auth?mode=signup&next=/tools/sonar" className="sonar-btn">{c.register}</Link>
        <Link to="/auth?next=/tools/sonar" className="sonar-btn is-outline">{c.signIn}</Link>
      </div>
    </div>
  );
}

/** One saved case: the answer on the closed row, the measurements behind it when opened. */
function HistoryRow({ exam, c, lang, onDelete }) {
  const [open, setOpen] = useState(false);
  const r = exam.result;
  const name = exam.label || c.noLabel;
  return (
    <li className="sonar-case">
      <button type="button" className="sonar-case-row" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="sonar-case-name">
          <strong>{name}</strong>
          <small><span className="sonar-pill">{c.species[exam.species]}</span> {formatDate(exam.exam_date, lang)}</small>
        </span>
        <span className="sonar-case-age"><b>{c.days(r.age_days)}</b><small>{ageText(c, r)}</small></span>
        <span className="sonar-case-birth"><small>{c.birthDay}</small><b>{r.at_term ? c.atTerm : formatDate(r.expected_birth, lang)}</b></span>
        <ChevronDown size={20} aria-hidden="true" className={open ? 'is-open' : undefined} />
      </button>
      {open && (
        <div className="sonar-case-body">
          <MeasureList exam={exam} c={c} />
          <div className="sonar-actions">
            <a href={whatsapp(reportText([exam], c, lang))} target="_blank" rel="noopener noreferrer" className="sonar-small"
              aria-label={`${c.share} ${name}`}><MessageCircle size={16} aria-hidden="true" /> {c.share}</a>
            <button type="button" className="sonar-small is-danger" onClick={() => onDelete(exam)} aria-label={`${c.del} ${name}`}>
              <Trash2 size={16} aria-hidden="true" /> {c.del}
            </button>
          </div>
        </div>
      )}
    </li>
  );
}

export default function SonarCalculator() {
  const { lang } = useI18n();
  const c = COPY[lang === 'en' ? 'en' : 'ar'];
  const { user, loading } = useAuth();
  const [species, setSpecies] = useState('bovine');
  const [label, setLabel] = useState('');
  const [examDate, setExamDate] = useState(today());
  const [values, setValues] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [bad, setBad] = useState({});   // {measure: error code}, shown under its own field
  const [latest, setLatest] = useState(null);
  const [history, setHistory] = useState([]);
  const [more, setMore] = useState(false);
  const [notice, setNotice] = useState('');

  const fields = useMemo(() => MEASURES.filter((m) => usesMeasure(species, m)), [species]);
  const resultRef = useRef(null);
  const formRef = useRef(null);
  const entered = fields.filter((m) => parseMm(values[m])).length;

  // On a phone the result sits above the form, so the doctor who just pressed the button
  // at the bottom could not see it without scrolling back up (client, 2026-10-28). Bring
  // each new result into view; scroll-margin-top keeps it clear of the sticky header.
  useEffect(() => {
    if (!latest || !resultRef.current?.scrollIntoView) return;
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    resultRef.current.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
  }, [latest]);

  useEffect(() => {
    if (!user) return;
    auth.sonarHistory().then((r) => { setHistory(r.exams || []); setMore(!!r.more); }).catch(() => {});
  }, [user]);

  if (loading) return null;

  function showBad(errors) {
    setBad(errors);
    const first = fields.find((m) => errors[m]);
    const input = first && formRef.current?.elements[first];
    if (!input) return;
    // Centred, so that neither the site header nor the button bar on a phone covers it.
    input.scrollIntoView?.({ block: 'center' });
    input.focus({ preventScroll: true });
  }

  async function calculate(event) {
    event.preventDefault();
    const measures = {}; const wrong = {};
    fields.forEach((m) => {
      const mm = parseMm(values[m]);
      if (mm === null || mm === 0) return;   // empty and zero both mean "not measured"
      if (Number.isNaN(mm)) wrong[m] = 'bad_number';
      else if (mm < 0 || mm > MAX_MM) wrong[m] = 'out_of_range';
      else measures[m] = mm;
    });
    setError(''); setNotice('');
    showBad(wrong);
    if (Object.keys(wrong).length) return;
    if (!Object.keys(measures).length) { setError(c.errors.no_measurements); return; }
    setBusy(true);
    try {
      const { exam } = await auth.sonarCalculate({ species, label, exam_date: examDate, measures });
      setLatest(exam);
      setHistory((h) => [exam, ...h]);
      setValues({}); setLabel('');
    } catch (e) {
      const { error: code, field: where } = e?.data || {};
      if (fields.includes(where) && c.errors[code]) showBad({ [where]: code });
      else setError(c.errors[code] || c.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  function newCase() {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    formRef.current?.scrollIntoView?.({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    formRef.current?.elements[fields[0]]?.focus({ preventScroll: true });
  }

  async function remove(exam) {
    if (!window.confirm(c.delConfirm(exam.label || c.noLabel))) return;
    try { await auth.sonarDelete(exam.id); } catch { setNotice(c.delFailed); return; }
    setHistory((h) => h.filter((x) => x.id !== exam.id));
    if (latest?.id === exam.id) setLatest(null);
  }

  async function clearAll() {
    if (!window.confirm(c.clearConfirm)) return;
    try { await auth.sonarClear(); } catch { setNotice(c.delFailed); return; }
    setHistory([]); setLatest(null); setMore(false);
  }

  async function loadMore() {
    const r = await auth.sonarHistory(history[history.length - 1]?.id).catch(() => null);
    if (r) { setHistory((h) => [...h, ...(r.exams || [])]); setMore(!!r.more); }
  }

  async function copyReport(exams) {
    try { await navigator.clipboard.writeText(reportText(exams, c, lang)); setNotice(c.copied); }
    catch { setNotice(''); }
  }

  const field = (m) => {
    const [name, code] = measureParts(c, species, m);
    return (
      <div key={m} className={`sonar-measure${bad[m] ? ' is-bad' : ''}`}>
        <label htmlFor={`sonar-${m}`}><b>{name}</b>{code && <small dir="ltr">{code}</small>}</label>
        <div className="sonar-input-unit">
          {/* Text, not number: a number field drops Arabic digits (see parseMm). */}
          <input id={`sonar-${m}`} name={m} type="text" inputMode="decimal" autoComplete="off" dir="ltr" maxLength={8}
            aria-label={`${measureLabel(c, species, m)} (mm)`} aria-invalid={!!bad[m]} aria-describedby={bad[m] ? `sonar-${m}-error` : undefined}
            value={values[m] ?? ''}
            onChange={(e) => { setValues((v) => ({ ...v, [m]: e.target.value })); setError(''); setBad((x) => ({ ...x, [m]: undefined })); }} />
          <em aria-hidden="true">mm</em>
        </div>
        {bad[m] && <p id={`sonar-${m}-error`} role="alert" className="sonar-error">{c.errors[bad[m]]}</p>}
      </div>
    );
  };

  return (
    <div className="sonar-page">
      <PageHero breadcrumb={c.breadcrumb} title={c.title} subtitle={c.subtitle} />
      <Container style={{ padding: '36px 24px 64px' }}>
        {!user ? <SignInGate c={c} /> : (
          <>
            <div className="sonar-workspace">
              <form ref={formRef} onSubmit={calculate} className="sonar-card sonar-form" noValidate>
                <fieldset className="sonar-step">
                  <legend><i aria-hidden="true">1</i>{c.stepSpecies}</legend>
                  <div className="sonar-species">
                    {SPECIES.map((s) => (
                      <label key={s} className={`sonar-species-tile${species === s ? ' is-on' : ''}`}>
                        <input type="radio" name="species" value={s} checked={species === s} aria-label={c.species[s]}
                          onChange={() => { setSpecies(s); setError(''); setBad({}); }} />
                        <b>{c.species[s]}</b>
                        {c.speciesNote[s] && <small>{c.speciesNote[s]}</small>}
                      </label>
                    ))}
                  </div>
                </fieldset>

                <fieldset className="sonar-step">
                  <legend><i aria-hidden="true">2</i>{c.stepMeasures}<span className="sonar-count">{c.entered(entered, fields.length)}</span></legend>
                  <p className="sonar-hint">{c.hint}</p>
                  {/* Horses and camels have no placentomes, so their group is the vesicle alone;
                      dogs and cats are measured on the inner chorionic cavity. */}
                  <h3 className="sonar-group">{SMALL.includes(species) ? c.groupSacSmall : NO_PLACENTOMES.includes(species) ? c.groupSacEquine : c.groupSac}</h3>
                  <div className="sonar-fields">{SAC.filter((m) => fields.includes(m)).map(field)}</div>
                  <h3 className="sonar-group">{c.groupFetus}</h3>
                  <div className="sonar-fields">{FETUS.filter((m) => fields.includes(m)).map(field)}</div>
                </fieldset>

                <fieldset className="sonar-step">
                  <legend><i aria-hidden="true">3</i>{c.stepCase}</legend>
                  <div className="sonar-row">
                    <label className="sonar-field">
                      <span>{c.label}</span>
                      <input value={label} maxLength={120} onChange={(e) => setLabel(e.target.value)} placeholder={c.labelPh} />
                    </label>
                    <label className="sonar-field">
                      <span>{c.examDate}</span>
                      <input type="date" value={examDate} max={today()} onChange={(e) => { setExamDate(e.target.value || today()); setError(''); }} />
                    </label>
                  </div>
                </fieldset>

                <p className="sonar-disclaimer">{c.disclaimer}</p>
                <div className="sonar-submit">
                  {error && <p role="alert" className="sonar-error">{error}</p>}
                  <button type="submit" disabled={busy} className="sonar-btn is-wide">{busy ? c.working : c.calc}</button>
                </div>
              </form>

              <aside className="sonar-side">
                {latest ? (
                  <section ref={resultRef} className="sonar-result-section">
                    <h2 className="sonar-h2">{c.result}</h2>
                    <ResultPanel exam={latest} c={c} lang={lang} onCopy={copyReport} onNew={newCase} />
                  </section>
                ) : <EmptyPanel c={c} />}
              </aside>
            </div>

            <section className="sonar-history">
              <div className="sonar-history-head">
                <h2 className="sonar-h2">{c.history}{history.length > 0 && <small>{c.count(history.length)}</small>}</h2>
                {history.length > 0 && (
                  <div className="sonar-actions">
                    <button type="button" onClick={() => copyReport(history)} className="sonar-small"><ClipboardCopy size={14} aria-hidden="true" /> {c.copy}</button>
                    <a href={whatsapp(reportText(history.slice(0, 10), c, lang))} target="_blank" rel="noopener noreferrer" className="sonar-small"><MessageCircle size={14} aria-hidden="true" /> {c.share}</a>
                    <button type="button" onClick={clearAll} className="sonar-small is-danger"><Trash2 size={14} aria-hidden="true" /> {c.clear}</button>
                  </div>
                )}
              </div>
              {notice && <p role="status" className="sonar-notice">{notice}</p>}
              {history.length
                ? <ul className="sonar-cases">{history.map((exam) => <HistoryRow key={exam.id} exam={exam} c={c} lang={lang} onDelete={remove} />)}</ul>
                : <div className="sonar-card sonar-empty-history">{c.noHistory}</div>}
              {more && <button type="button" onClick={loadMore} className="sonar-small" style={{ marginTop: 12 }}>{c.more}</button>}
            </section>
          </>
        )}
      </Container>
    </div>
  );
}
