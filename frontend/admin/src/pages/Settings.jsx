import { useEffect, useId, useState } from 'react';
import { Save } from 'lucide-react';
import { api } from '../api.js';
import { ErrText, Field } from '../ui.jsx';
import ListEditor from '../listeditor.jsx';
import { useAdminLanguage } from '../i18n.jsx';
import { siteSettingsCopy } from '../site-settings-copy.js';
import LocalizedField from '../components/LocalizedField.jsx';
import SitePreview from '../components/SitePreview.jsx';

const label = (ar, en) => ({ ar, en });
const STAT_FIELDS = [
  { key: 'num', label: label('الرقم', 'Number') },
  { key: 'label', label: label('الوصف', 'label'), localized: true },
];
// `published` stays off until the person agrees to have their words on the site. The server
// keeps the unpublished ones to itself.
const TESTIMONIAL_FIELDS = [
  { key: 'published', label: label('منشور على الموقع', 'Published on the site'), type: 'checkbox' },
  { key: 'name', label: label('الاسم', 'name'), localized: true },
  { key: 'role', label: label('الصفة', 'role'), localized: true },
  { key: 'quote', label: label('الرأي', 'quote'), localized: true, type: 'textarea' },
  { key: 'home', label: label('يظهر في الصفحة الرئيسية', 'Show on the home page'), type: 'checkbox' },
  { key: 'courses', label: label('يظهر في صفحات الدورات دي', 'Show on these course pages'), type: 'choices' },
];
const VALUE_FIELDS = [
  { key: 'title', label: label('العنوان', 'title'), localized: true },
  { key: 'description', label: label('الوصف', 'description'), localized: true, type: 'textarea' },
];
const FEATURE_FIELDS = [
  { key: 'icon', label: label('الأيقونة', 'Icon') },
  { key: 'title', label: label('العنوان', 'title'), localized: true },
  { key: 'description', label: label('الوصف', 'description'), localized: true, type: 'textarea' },
];
const LOGO_FIELDS = [
  { key: 'name', label: label('اسم الشعار', 'Name') },
  { key: 'url', label: label('رابط الشعار', 'URL') },
];
const TRUST_FIELDS = [
  { key: 'label', label: label('النص', 'label'), localized: true },
];

// A named region, not just a heading above some fields: several sections share field
// names ("Title" is in the hero and on the courses page), and without the region a screen
// reader announces two identical "English title" boxes with nothing to tell them apart.
function Section({ title, children }) {
  const id = useId();
  return <section className="settings-section" aria-labelledby={id}><h3 id={id}>{title}</h3>{children}</section>;
}

// A key that is stored never comes back from the server, so the box is empty either way and has
// to say which: saved (leave it empty to keep it) or missing.
function SecretField({ name, label: text, hint, draft, stored, setKey, copy }) {
  const saved = stored.includes(name);
  return (
    <Field label={text}>
      <input type="password" dir="ltr" autoComplete="new-password" data-testid={name} value={draft[name] || ''}
        placeholder={saved ? copy.secretSaved : copy.secretMissing}
        onChange={(event) => setKey(name, event.target.value)} />
      {hint && <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted, #6b6b80)', marginTop: 4 }}>{hint}</span>}
    </Field>
  );
}

export default function Settings() {
  const { language } = useAdminLanguage();
  const copy = siteSettingsCopy(language);
  const [draft, setDraft] = useState(null);
  // What the server last told us, so that saving sends only what was changed here. Sending
  // everything let a page left open since yesterday undo what someone else saved today.
  const [loaded, setLoaded] = useState({});
  const [stored, setStored] = useState([]);
  const [courses, setCourses] = useState([]);
  const [tab, setTab] = useState('home');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  function accept(response) {
    setLoaded(response.settings || {});
    setDraft(response.settings || {});
    setStored(response.secrets_set || []);
  }
  const put = () => api.settingsPut(Object.fromEntries(Object.entries(draft).filter(
    ([key, value]) => JSON.stringify(value) !== JSON.stringify(loaded[key]),
  ))).then(accept);

  useEffect(() => {
    api.settingsGet()
      .then(accept)
      .catch(() => setError(copy.loadError));
  }, []);

  useEffect(() => {
    api.courses({ per_page: 100 })
      .then((response) => setCourses(response.courses || []))
      .catch(() => {}); // the rest of the settings still work without the list
  }, []);
  const testimonialFields = TESTIMONIAL_FIELDS.map((f) => (f.key === 'courses'
    ? { ...f, options: courses.map((course) => ({ value: course.id, label: course.title })) } : f));

  const setKey = (key, value) => setDraft((current) => ({ ...current, [key]: value }));
  const setGroup = (group, key, value) => setDraft((current) => ({
    ...current,
    [group]: { ...(current[group] || {}), [key]: value },
  }));

  async function save() {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await put();
      setMessage(copy.saved);
    } catch (requestError) {
      const reasons = (requestError.data?.errors || []).map((code) => copy.saveErrors[code]).filter(Boolean);
      setError(reasons.length ? reasons.join(' ') : copy.saveError);
    } finally {
      setBusy(false);
    }
  }

  async function runVdo(action, success, failure) {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await put();
      await action();
      setMessage(success);
    } catch (requestError) {
      setError(requestError.message || failure);
    } finally {
      setBusy(false);
    }
  }

  if (!draft) return <div className="empty">{error || copy.loading}</div>;
  const group = (name) => draft[name] || {};
  const field = (groupName, key, fieldLabel, multiline = false) => (
    <LocalizedField label={fieldLabel} value={group(groupName)[key]} multiline={multiline}
      onChange={(value) => setGroup(groupName, key, value)} />
  );
  const tabs = Object.entries(copy.tabs);
  const secrets = { draft, stored, setKey, copy: copy.integrations };

  return (
    <div className="site-settings-page">
      <header className="site-settings-header">
        <div><h2>{copy.heading}</h2><p>{copy.subtitle}</p></div>
        <button className="btn btn-filled" onClick={save} disabled={busy}><Save size={17} />{copy.save}</button>
      </header>

      <div className="site-settings-tabs">
        {tabs.map(([key, title]) => (
          <button key={key} type="button" aria-pressed={tab === key}
            className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>{title}</button>
        ))}
      </div>

      <div className="site-settings-layout">
        <main className="site-settings-editor">
          {tab === 'home' && <>
            <Section title={copy.sections.header}>
              {field('header', 'welcome', label('رسالة الترحيب', copy.fields.welcome))}
              {field('header', 'app_label', label('التطبيق', copy.fields.app))}
              {field('header', 'help_label', label('المساعدة', copy.fields.help))}
            </Section>
            <Section title={copy.sections.hero}>
              {field('hero', 'eyebrow', label('النص العلوي', copy.fields.eyebrow))}
              {field('hero', 'title', label('العنوان', copy.fields.title))}
              {field('hero', 'subtitle', label('العنوان الفرعي', copy.fields.subtitle), true)}
              {field('hero', 'primary_cta', label('زر الإجراء الرئيسي', copy.fields.primaryCta))}
              {field('hero', 'secondary_cta', label('زر الإجراء الثانوي', copy.fields.secondaryCta))}
              {field('hero', 'featured_label', label('وسم الدورة المميزة', copy.fields.featuredLabel))}
              {field('hero', 'featured_title', label('عنوان الدورة المميزة', copy.fields.featuredTitle))}
              <Field label={copy.fields.heroImage}>
                <input dir="ltr" placeholder="/images/hero.jpg" value={group('hero').image || ''}
                  onChange={(event) => setGroup('hero', 'image', event.target.value)} />
              </Field>
            </Section>
            <ListEditor title={copy.sections.trust} items={group('hero').trust} fields={TRUST_FIELDS} onChange={(value) => setGroup('hero', 'trust', value)} />
            <Section title={copy.sections.home}>
              {field('home', 'paths_title', label('عنوان المسارات', copy.fields.pathsTitle))}
              {field('home', 'paths_subtitle', label('وصف المسارات', copy.fields.pathsSubtitle), true)}
              {field('home', 'categories_title', label('عنوان التخصّصات', copy.fields.categoriesTitle))}
              {field('home', 'categories_subtitle', label('وصف التخصّصات', copy.fields.categoriesSubtitle), true)}
              {field('home', 'instructors_title', label('عنوان المدرّبين', copy.fields.instructorsTitle))}
              {field('home', 'instructors_subtitle', label('وصف المدرّبين', copy.fields.instructorsSubtitle), true)}
              {field('home', 'testimonials_title', label('عنوان الآراء', copy.fields.testimonialsTitle))}
              {field('home', 'cta_title', label('عنوان دعوة الاشتراك', copy.fields.ctaTitle))}
              {field('home', 'cta_subtitle', label('وصف دعوة الاشتراك', copy.fields.ctaSubtitle), true)}
            </Section>
            <Section title={copy.sections.courses}>
              {field('courses', 'title', label('العنوان', copy.fields.title))}
              {field('courses', 'subtitle', label('العنوان الفرعي', copy.fields.subtitle), true)}
              {field('courses', 'bar_title', label('عنوان الشريط السفلي', copy.fields.barTitle))}
              {field('courses', 'bar_subtitle', label('وصف الشريط السفلي', copy.fields.barSubtitle), true)}
              {field('courses', 'bar_cta', label('زر الشريط السفلي', copy.fields.barCta))}
            </Section>
            <ListEditor title={copy.sections.stats} items={draft.stats} fields={STAT_FIELDS} onChange={(value) => setKey('stats', value)} />
            <ListEditor title={copy.sections.testimonials} items={draft.testimonials} fields={testimonialFields} onChange={(value) => setKey('testimonials', value)} />
          </>}

          {tab === 'about' && <>
            <Section title={copy.tabs.about}>
              {field('about', 'title', label('العنوان', copy.fields.title))}
              {field('about', 'body', label('النص', copy.fields.body), true)}
            </Section>
            <ListEditor title={copy.sections.values} items={group('about').values} fields={VALUE_FIELDS}
              onChange={(value) => setGroup('about', 'values', value)} />
          </>}

          {tab === 'business' && <>
            <Section title={copy.sections.business}>
              {field('business', 'eyebrow', label('النص العلوي', copy.fields.eyebrow))}
              {field('business', 'title', label('العنوان', copy.fields.title))}
              {field('business', 'body', label('النص', copy.fields.body), true)}
              {field('business', 'primary_cta', label('زر الإجراء الرئيسي', copy.fields.primaryCta))}
              {field('business', 'secondary_cta', label('زر الإجراء الثانوي', copy.fields.secondaryCta))}
              {field('business', 'trust', label('نص الثقة', copy.fields.trust))}
            </Section>
            <ListEditor title={copy.sections.stats} items={group('business').stats} fields={STAT_FIELDS} onChange={(value) => setGroup('business', 'stats', value)} />
            <ListEditor title={copy.sections.features} items={group('business').features} fields={FEATURE_FIELDS} onChange={(value) => setGroup('business', 'features', value)} />
            <ListEditor title={language === 'ar' ? 'شعارات العملاء' : 'Customer logos'} items={group('business').logos} fields={LOGO_FIELDS} onChange={(value) => setGroup('business', 'logos', value)} />
          </>}

          {tab === 'contact' && <>
            <Section title={copy.sections.contact}>
              {field('contact', 'title', label('العنوان', copy.fields.title))}
              {field('contact', 'subtitle', label('العنوان الفرعي', copy.fields.subtitle), true)}
              <Field label={copy.fields.email}><input dir="ltr" value={group('contact').email || ''} onChange={(event) => setGroup('contact', 'email', event.target.value)} /></Field>
              <Field label={copy.fields.phone}><input dir="ltr" value={group('contact').phone || ''} onChange={(event) => setGroup('contact', 'phone', event.target.value)} /></Field>
              {field('contact', 'address', label('العنوان', copy.fields.address), true)}
              {field('contact', 'hours', label('ساعات العمل', copy.fields.hours), true)}
            </Section>
            <Section title={copy.sections.socials}>
              {['facebook', 'instagram', 'youtube', 'whatsapp'].map((network) => (
                <Field key={network} label={network[0].toUpperCase() + network.slice(1)}>
                  <input dir="ltr" value={group('socials')[network] || ''} onChange={(event) => setGroup('socials', network, event.target.value)} />
                </Field>
              ))}
            </Section>
          </>}

          {tab === 'footer' && <Section title={copy.sections.footer}>
            {field('footer', 'tagline', label('الوصف المختصر', copy.fields.tagline), true)}
            {field('footer', 'copyright', label('حقوق النشر', copy.fields.copyright))}
            <Field label={copy.fields.privacyUrl}><input dir="ltr" placeholder="https://…" value={group('footer').privacy_url || ''} onChange={(event) => setGroup('footer', 'privacy_url', event.target.value)} /></Field>
            <Field label={copy.fields.termsUrl}><input dir="ltr" placeholder="https://…" value={group('footer').terms_url || ''} onChange={(event) => setGroup('footer', 'terms_url', event.target.value)} /></Field>
          </Section>}

          {tab === 'integrations' && <>
            <Section title={copy.sections.fawaterak}>
              <SecretField name="secret_fawaterk_client_id" label={copy.integrations.clientId} {...secrets} />
              <SecretField name="secret_fawaterk_client_secret" label={copy.integrations.clientSecret} {...secrets} />
              <SecretField name="secret_fawaterk_vendor" label={copy.integrations.hash} {...secrets} />
              <Field label={copy.integrations.mode}><select value={draft.fawaterk_mode || 'staging'} onChange={(event) => setKey('fawaterk_mode', event.target.value)}><option value="staging">{copy.integrations.staging}</option><option value="production">{copy.integrations.production}</option></select></Field>
            </Section>
            <Section title={copy.sections.kashier}>
              <p style={{ marginTop: -4, fontSize: 12.5, color: 'var(--muted, #6b6b80)' }}>{copy.integrations.kashierHint}</p>
              <SecretField name="secret_kashier_merchant_id" label={copy.integrations.kashierMerchant} {...secrets} />
              <Field label={copy.integrations.mode}>
                <select data-testid="kashier-mode" value={draft.kashier_mode || 'test'} onChange={(event) => setKey('kashier_mode', event.target.value)}><option value="test">{copy.integrations.test}</option><option value="live">{copy.integrations.live}</option></select>
                <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted, #6b6b80)', marginTop: 4 }}>{copy.integrations.kashierModeHint}</span>
              </Field>
              <SecretField name="secret_kashier_live_api_key" label={copy.integrations.kashierLiveApiKey} {...secrets} />
              <SecretField name="secret_kashier_live_secret" label={copy.integrations.kashierLiveSecret} hint={copy.integrations.kashierSecretHint} {...secrets} />
              <SecretField name="secret_kashier_api_key" label={copy.integrations.kashierApiKey} {...secrets} />
              <SecretField name="secret_kashier_secret" label={copy.integrations.kashierSecret} {...secrets} />
              <Field label={copy.integrations.usdRate}>
                <input type="number" min="10" max="500" step="0.01" data-testid="usd-rate" placeholder={draft.usd_rate_auto?.rate ? String(draft.usd_rate_auto.rate) : ''}
                  value={draft.usd_rate_manual || ''} onChange={(event) => setKey('usd_rate_manual', event.target.value)} />
                <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted, #6b6b80)', marginTop: 4 }}>
                  {copy.integrations.usdRateHint}
                  {draft.usd_rate_auto?.rate ? <> {copy.integrations.usdRateToday} <b dir="ltr">{draft.usd_rate_auto.rate}</b></> : null}
                </span>
              </Field>
              {/* Who may pay with Kashier's test cards besides the admins (client, 2026-12-21): an
                  admin never sees the buy button, so buying has to be tried as a student. */}
              {(draft.kashier_mode || 'test') === 'test' && (
                <Field label={copy.integrations.kashierTesters}>
                  <textarea dir="ltr" rows={3} data-testid="kashier-testers" value={draft.secret_kashier_test_accounts || ''}
                    placeholder="student@example.com"
                    onChange={(event) => setKey('secret_kashier_test_accounts', event.target.value)} />
                  <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted, #6b6b80)', marginTop: 4 }}>{copy.integrations.kashierTestersHint}</span>
                </Field>
              )}
            </Section>
            <Section title={copy.sections.meta}>
              <Field label={copy.integrations.metaTracking}>
                <select data-testid="meta-tracking" value={draft.meta_tracking === 'on' ? 'on' : 'off'} onChange={(event) => setKey('meta_tracking', event.target.value)}>
                  <option value="off">{copy.integrations.metaOff}</option><option value="on">{copy.integrations.metaOn}</option>
                </select>
                <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted, #6b6b80)', marginTop: 4 }}>{copy.integrations.metaHint}</span>
              </Field>
            </Section>
            <Section title={copy.sections.vdocipher}>
              <SecretField name="secret_vdocipher" label={copy.integrations.vdoSecret} {...secrets} />
              <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', margin: '4px 0 12px' }}>
                <input type="checkbox" checked={draft.mobile_requires_app === true || draft.mobile_requires_app === 'true'}
                       onChange={(event) => setKey('mobile_requires_app', event.target.checked)} />
                <span>{copy.integrations.mobileRequiresApp}</span>
              </label>
              <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', margin: '4px 0 12px', paddingInlineStart: 24 }}>
                <input type="checkbox" checked={draft.ios_app_live === true || draft.ios_app_live === 'true'}
                       onChange={(event) => setKey('ios_app_live', event.target.checked)} />
                <span>{copy.integrations.iosAppLive}</span>
              </label>
              <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', margin: '4px 0 12px' }}>
                <input type="checkbox" checked={draft.strict_browser_policy === true || draft.strict_browser_policy === 'true'}
                       onChange={(event) => setKey('strict_browser_policy', event.target.checked)} />
                <span>{copy.integrations.strictBrowsers}</span>
              </label>
              <div className="row">
                <button className="btn btn-tonal" disabled={busy} onClick={() => runVdo(() => api.vdocipherTest(), copy.integrations.connected, copy.integrations.connectionError)}>{copy.integrations.testVdo}</button>
                <button className="btn btn-tonal" disabled={busy} onClick={() => runVdo(() => api.vdocipherSyncFolders({ all_courses: true }), copy.integrations.synced, copy.integrations.syncError)}>{copy.integrations.syncVdo}</button>
              </div>
            </Section>
          </>}

          <ErrText>{error}</ErrText>
          {message && <div className="settings-success">{message}</div>}
        </main>
        <SitePreview draft={draft} copy={copy.preview} />
      </div>
    </div>
  );
}
