// What the QR code on a certificate opens, in the order the client set (2026-12-31): that it is
// genuine, whose it is, the course, the score or the completion, the date, the reference, who
// taught it, and what it covered. The certificate itself is beside it, drawn by the server so
// the picture here, the download and the printed sheet are one and the same.
import { useState } from 'react';
import { Download, Image as ImageIcon, Languages, Pencil } from 'lucide-react';
import { useParams } from 'react-router-dom';
import { Container } from '../components/Primitives.jsx';
import NotFound from './NotFound.jsx';
import { colors } from '../theme/tokens.js';
import { auth, webapi, useFetch, isAuthed, API_BASE } from '../lib/api.js';
import { useI18n } from '../lib/i18n.jsx';

const card = { background: colors.surface, border: `1px solid ${colors.line}`, borderRadius: 16, padding: 'clamp(18px, 3vw, 28px)' };
const button = { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8, minHeight: 46, padding: '0 18px', borderRadius: 11, fontSize: 14.5, fontWeight: 700, cursor: 'pointer', textDecoration: 'none' };
const solid = { ...button, background: colors.accent, color: '#fff', border: `1px solid ${colors.accent}` };
const outline = { ...button, background: '#fff', color: colors.accent, border: '1px solid #cfd6ea' };

const ARABIC = /[ء-ي]/;
const LATIN = /[A-Za-z]/;

function Row({ label, sub, children }) {
  return (
    <div className="certificate-row">
      <dt>{label}{sub && <span dir="ltr" lang="en">{sub}</span>}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function NameForm({ names, onSaved }) {
  const { t } = useI18n();
  const plain = (value) => (value || '').replace(/^(د\.|Dr\.)\s*/, '');
  const [ar, setAr] = useState(plain(names.ar));
  const [en, setEn] = useState(plain(names.en));
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);

  async function save(event) {
    event.preventDefault();
    const found = {};
    if (ar.trim() && (!ARABIC.test(ar) || LATIN.test(ar))) found.ar = t('certificate.nameArBad');
    if (en.trim() && (!LATIN.test(en) || ARABIC.test(en))) found.en = t('certificate.nameEnBad');
    setErrors(found);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      await auth.profile({ name_ar: ar.trim(), name_en: en.trim() });
      onSaved();
    } catch { setErrors({ form: t('certificate.nameFailed') }); }
    finally { setSaving(false); }
  }

  const field = (id, label, value, set, dir, error) => (
    <div>
      <label htmlFor={id} style={{ display: 'block', fontSize: 13.5, fontWeight: 700, color: colors.ink, marginBottom: 6 }}>{label}</label>
      <input id={id} value={value} dir={dir} maxLength={120} onChange={(e) => set(e.target.value)}
        aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : undefined}
        style={{ width: '100%', height: 46, border: `1px solid ${error ? '#b3261e' : '#cfd6ea'}`, borderRadius: 10, padding: '0 14px', fontSize: 16, color: colors.ink }} />
      {error && <p id={`${id}-error`} role="alert" style={{ margin: '6px 0 0', fontSize: 13, color: '#b3261e' }}>{error}</p>}
    </div>
  );

  return (
    <form onSubmit={save} noValidate style={{ ...card, display: 'grid', gap: 14 }}>
      <h2 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: colors.ink }}>{t('certificate.nameTitle')}</h2>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.8, color: colors.muted }}>{t('certificate.nameHint')}</p>
      {field('certificate-name-ar', t('certificate.nameAr'), ar, setAr, 'rtl', errors.ar)}
      {field('certificate-name-en', t('certificate.nameEn'), en, setEn, 'ltr', errors.en)}
      {errors.form && <p role="alert" style={{ margin: 0, fontSize: 13.5, color: '#b3261e' }}>{errors.form}</p>}
      <button type="submit" disabled={saving} style={{ ...solid, opacity: saving ? 0.6 : 1 }}>
        {saving ? t('certificate.nameSaving') : t('certificate.nameSave')}
      </button>
    </form>
  );
}

function Competencies({ lists, title, sub }) {
  const { t } = useI18n();
  // English first, whatever the site's language: it is what an employer abroad reads.
  const [lang, setLang] = useState(lists.en?.length ? 'en' : 'ar');
  const items = lists[lang] || [];
  if (!items.length) return null;
  return (
    <section style={card} aria-labelledby="competencies">
      <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start', justifyContent: 'space-between', flexWrap: 'wrap', marginBottom: 16 }}>
        <h2 id="competencies" style={{ margin: 0, fontSize: 18, fontWeight: 800, color: colors.ink, lineHeight: 1.6, flex: '1 1 260px' }}>
          {title}{sub && <span dir="ltr" lang="en" style={{ display: 'block', fontSize: 14, fontWeight: 600, color: colors.muted, textAlign: 'right' }}>{sub}</span>}
        </h2>
        {lists.en?.length > 0 && lists.ar?.length > 0 && (
          <button type="button" onClick={() => setLang(lang === 'en' ? 'ar' : 'en')} style={{ ...outline, minHeight: 44 }}>
            <Languages size={17} aria-hidden="true" />{t(lang === 'en' ? 'certificate.skillsAr' : 'certificate.skillsEn')}
          </button>
        )}
      </div>
      <ol dir={lang === 'en' ? 'ltr' : 'rtl'} lang={lang} className="certificate-skills">
        {items.map((item) => {
          const cut = item.indexOf(':');
          return (
            <li key={item}>
              {cut > 0 ? <><strong>{item.slice(0, cut)}</strong>{item.slice(cut + 1).trim() && <span>{item.slice(cut + 1).trim()}</span>}</> : <strong>{item}</strong>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Sheet({ serial, stamp }) {
  const { t, lang } = useI18n();
  const [version, setVersion] = useState(lang === 'en' ? 'en' : 'ar');
  const file = (kind, extra = '') => `${API_BASE}/certificates/${encodeURIComponent(serial)}/sheet.${kind}?lang=${version}${extra}${stamp ? `&v=${stamp}` : ''}`;
  return (
    <section style={{ ...card, padding: 14 }} aria-label={t('certificate.sheet')}>
      <div role="group" aria-label={t('certificate.sheet')} style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4, padding: 4, borderRadius: 12, background: colors.surfaceAlt, marginBottom: 12 }}>
        {['ar', 'en'].map((key) => (
          <button key={key} type="button" aria-pressed={version === key} onClick={() => setVersion(key)}
            style={{ minHeight: 44, border: 'none', borderRadius: 9, cursor: 'pointer', fontSize: 14, fontWeight: 700, background: version === key ? '#fff' : 'transparent', color: version === key ? colors.accent : colors.muted, boxShadow: version === key ? '0 1px 3px rgba(20,30,66,.16)' : 'none' }}>
            {t(key === 'ar' ? 'certificate.sheetAr' : 'certificate.sheetEn')}
          </button>
        ))}
      </div>
      <img key={version} src={file('jpg')} alt={t('certificate.sheetAlt')} width={1240} height={1754}
        style={{ display: 'block', width: '100%', height: 'auto', borderRadius: 6, background: colors.surfaceAlt, boxShadow: '0 6px 22px rgba(20,30,66,.16)' }} />
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, marginTop: 14 }}>
        <a href={file('pdf', '&download=1')} download style={solid}><Download size={17} aria-hidden="true" />{t('certificate.download')}</a>
        <a href={file('png', '&download=1')} download style={outline}><ImageIcon size={17} aria-hidden="true" />{t('certificate.image')}</a>
      </div>
    </section>
  );
}

export default function Certificate() {
  const { serial } = useParams();
  const { t, lang } = useI18n();
  const [stamp, setStamp] = useState(0);
  const [editing, setEditing] = useState(false);
  const { data, error } = useFetch(() => webapi.certificate(serial), [serial, stamp]);
  // Only its owner may change the name on it.
  const { data: own } = useFetch(() => (isAuthed() ? auth.certificates().catch(() => null) : Promise.resolve(null)), [serial]);

  if (error && !data) return <NotFound />;
  if (!data?.certificate) return <Container style={{ padding: '40px 24px', color: colors.muted }}>{t('common.loading')}</Container>;

  const certificate = data.certificate;
  const names = certificate.names || {};
  const passed = certificate.kind === 'achievement';
  const who = certificate.is_doctor ? 'Doctor' : '';
  const mine = (own?.certificates || []).some((row) => row.serial === certificate.serial);
  const asks = mine && (editing || !names.ar || !names.en);
  const english = lang === 'en';
  const sub = (text) => (english ? null : text);
  const issued = certificate.issued_at
    ? new Date(certificate.issued_at).toLocaleDateString(english ? 'en-GB' : 'ar-EG', { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'Africa/Cairo' })
    : '';
  const shownNames = [names.ar, names.en].filter(Boolean);
  const teacher = certificate.instructor?.[english ? 'en' : 'ar'];

  return (
    <div style={{ background: colors.surfaceMuted, padding: 'clamp(20px, 4vw, 44px) 0 60px' }}>
      <Container style={{ maxWidth: 1120 }}>
        <div className="certificate-page">
          <div style={{ display: 'grid', gap: 18, alignContent: 'start', minWidth: 0 }}>
            <section style={{ ...card, padding: 0, overflow: 'hidden' }}>
              {/* The certificate's own ground, border and seal: this page and the sheet are one document. */}
              <header className={`certificate-head certificate-head-${passed ? 'achievement' : 'completion'}`}>
                <div>
                  <img src={`/brand/logo-${passed ? 'white' : 'blue'}.png`} alt="بيطرة BAYTARA" width={1774} height={598} />
                  <h1>{t('certificate.verified')}</h1>
                  {!english && <p dir="ltr" lang="en">Verified Certificate</p>}
                </div>
                <img className="certificate-seal" src={`/brand/certificate/seal-${passed ? 'achievement' : 'completion'}.png`} alt="" width={444} height={444} />
              </header>
              <dl className="certificate-details" style={{ padding: '6px clamp(18px, 3vw, 28px) 14px' }}>
                <Row label={t(`certificate.recipient${who}`)} sub={sub('Recipient')}>
                  {shownNames.map((name) => <span key={name} dir="auto" style={{ display: 'block' }}>{name}</span>)}
                </Row>
                <Row label={t('certificate.course')} sub={sub('Course')}>
                  <span dir="auto" style={{ display: 'block' }}>{certificate.course_name}</span>
                  {!english && certificate.course_name_ar && certificate.course_name_ar !== certificate.course_name && <span style={{ display: 'block', fontWeight: 500 }}>{certificate.course_name_ar}</span>}
                </Row>
                {passed
                  ? <Row label={t('certificate.score')} sub={sub('Final Exam Score')}><span dir="ltr">{certificate.score_percent}%</span></Row>
                  : <Row label={t('certificate.status')} sub={sub('Completion Status')}>{t('certificate.statusDone')}</Row>}
                <Row label={t('certificate.issued')} sub={sub('Issue Date')}>{issued}</Row>
                <Row label={t('certificate.id')} sub={sub('Certificate ID')}><span dir="ltr" style={{ letterSpacing: 0.6 }}>{certificate.serial}</span></Row>
                <Row label={t('certificate.instructor')} sub={sub('Instructor')}>
                  {teacher && <span style={{ display: 'block' }}>{teacher}</span>}
                  <span style={{ display: 'block', fontWeight: 500, fontSize: 14 }}>{t('certificate.platform')}{!english && <> <bdi lang="en" style={{ display: 'inline-block' }}>(Baytara Platform)</bdi></>}</span>
                </Row>
              </dl>
            </section>
            <Competencies lists={certificate.competencies || {}} title={t(`certificate.skills${who}`)} sub={sub('Acquired Clinical Competencies')} />
            <p style={{ margin: 0, padding: '0 6px', fontSize: 13.5, lineHeight: 1.9, color: colors.muted, textAlign: 'center' }}>
              {t(`certificate.note${passed ? 'Exam' : 'Done'}${who}`)}
            </p>
          </div>
          <div className={mine ? 'certificate-own' : undefined} style={{ display: 'grid', gap: 18, alignContent: 'start', minWidth: 0 }}>
            {asks && <NameForm key={stamp} names={names} onSaved={() => { setEditing(false); setStamp(Date.now()); }} />}
            {stamp > 0 && !asks && <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 700, color: '#14633b', textAlign: 'center' }}>{t('certificate.nameSaved')}</p>}
            <Sheet serial={certificate.serial} stamp={stamp} />
            {mine && !asks && (
              <button type="button" onClick={() => setEditing(true)} style={{ ...outline, border: 'none', background: 'transparent' }}>
                <Pencil size={16} aria-hidden="true" />{t('certificate.nameEdit')}
              </button>
            )}
          </div>
        </div>
      </Container>
    </div>
  );
}
