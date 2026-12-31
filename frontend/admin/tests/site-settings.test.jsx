/* @vitest-environment jsdom */

import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../src/App.jsx';
import { setToken } from '../src/api.js';
import { LanguageProvider } from '../src/i18n.jsx';

const settings = {
  header: { welcome: { ar: 'أهلاً', en: 'Welcome' }, app_label: { ar: 'التطبيق', en: 'App' }, help_label: { ar: 'مساعدة', en: 'Help' } },
  hero: {
    eyebrow: { ar: 'تعلم بيطري', en: 'Veterinary learning' },
    title: { ar: 'العنوان', en: 'Title' }, subtitle: { ar: 'الوصف', en: 'Subtitle' },
    primary_cta: { ar: 'ابدأ', en: 'Start' }, secondary_cta: { ar: 'شاهد', en: 'Watch' },
    featured_label: { ar: 'مميز', en: 'Featured' }, featured_title: { ar: 'دورة', en: 'Course' },
  },
  home: { testimonials_title: { ar: 'الآراء', en: 'Testimonials' } },
  stats: [
    { num: '1', label: { ar: 'الأول', en: 'First' } },
    { num: '2', label: { ar: 'الثاني', en: 'Second' } },
  ],
  testimonials: [],
  about: { title: { ar: 'من نحن', en: 'About' }, body: { ar: 'النص', en: 'Body' }, values: [] },
  business: { title: { ar: 'الأعمال', en: 'Business' }, body: { ar: 'نص', en: 'Text' }, stats: [], features: [], logos: [], trust: { ar: 'ثقة', en: 'Trust' } },
  contact: { title: { ar: 'تواصل', en: 'Contact' }, subtitle: { ar: 'اتصل', en: 'Call us' }, email: 'hello@baytara.app', phone: '', address: { ar: '', en: '' }, hours: { ar: '', en: '' } },
  socials: { facebook: '', instagram: '', youtube: '', whatsapp: '' },
  footer: { tagline: { ar: 'تذييل', en: 'Footer' }, copyright: { ar: 'حقوق', en: 'Copyright' } },
  secret_vdocipher: '',
  secret_fawaterk_client_id: '',
};

function response(data, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }));
}

function renderSettings() {
  window.history.replaceState({}, '', '/admin/settings');
  return render(
    <BrowserRouter basename="/admin" future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <LanguageProvider><App /></LanguageProvider>
    </BrowserRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('baytara_admin_language', 'en');
  setToken('settings-token');
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    const url = String(input);
    if (url.endsWith('/admin/stats')) return response({ payments: {}, baytarian: {}, courses: {}, users: {} });
    if (url.endsWith('/admin/settings')) return response({ settings, secrets_set: ['secret_vdocipher', 'secret_kashier_api_key'] });
    return response({});
  }));
});

// The Home tab has two "title" fields, the hero's and the courses page's. These tests are
// about the hero, so they look inside its region.
const hero = () => within(screen.getByRole('region', { name: 'Homepage hero' }));
const heroField = async (name) => within(await screen.findByRole('region', { name: 'Homepage hero' })).getByLabelText(name);

afterEach(() => {
  cleanup();
  setToken('');
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it('shows six fixed-design tabs and bilingual fields', async () => {
  renderSettings();

  expect(await screen.findByRole('heading', { name: 'Site settings' })).toBeVisible();
  ['Home', 'About', 'Business', 'Contact', 'Footer', 'Integrations'].forEach((name) => {
    expect(screen.getByRole('button', { name })).toBeVisible();
  });
  expect(hero().getByLabelText('Arabic title')).toHaveValue('العنوان');
  expect(hero().getByLabelText('English title')).toHaveValue('Title');
});

it('updates the actual-site preview before saving without exposing secrets', async () => {
  const user = userEvent.setup();
  renderSettings();
  const frame = await screen.findByTitle('Website live preview');
  const postMessage = vi.fn();
  Object.defineProperty(frame, 'contentWindow', { configurable: true, value: { postMessage } });

  await user.type(hero().getByLabelText('English title'), ' Updated');
  fireEvent.load(frame);

  await waitFor(() => expect(postMessage).toHaveBeenCalled());
  const [message, targetOrigin] = postMessage.mock.calls.at(-1);
  expect(targetOrigin).toBe(window.location.origin);
  expect(message.type).toBe('baytara:site-settings-preview');
  expect(message.settings.hero.title).toBe('Title Updated');
  expect(JSON.stringify(message.settings)).not.toContain('stored-secret');
  expect(JSON.stringify(message.settings)).not.toContain('secret_');
});

it('switches preview language and path', async () => {
  const user = userEvent.setup();
  renderSettings();
  const frame = await screen.findByTitle('Website live preview');

  await user.selectOptions(screen.getByLabelText('Preview language'), 'ar');
  await user.selectOptions(screen.getByLabelText('Preview page'), '/about');

  expect(frame).toHaveAttribute('src', '/about?preview=1&lang=ar');
});

it('reorders repeated content and sends the bilingual PUT payload', async () => {
  const user = userEvent.setup();
  renderSettings();
  await heroField('English title');

  await user.click(screen.getByRole('button', { name: 'Move First down' }));
  await user.clear(hero().getByLabelText('English title'));
  await user.type(hero().getByLabelText('English title'), 'Saved title');
  await user.click(screen.getByRole('button', { name: 'Save settings' }));

  const call = fetch.mock.calls.find(([input, options]) => String(input).endsWith('/admin/settings') && options.method === 'PUT');
  const payload = JSON.parse(call[1].body);
  expect(payload.hero.title).toEqual({ ar: 'العنوان', en: 'Saved title' });
  expect(payload.stats.map((item) => item.num)).toEqual(['2', '1']);
});

it('keeps unsaved draft content after a save failure', async () => {
  const originalFetch = fetch.getMockImplementation();
  fetch.mockImplementation((input, options = {}) => {
    if (String(input).endsWith('/admin/settings') && options.method === 'PUT') return response({ error: 'failed' }, 500);
    return originalFetch(input, options);
  });
  const user = userEvent.setup();
  renderSettings();
  const field = await heroField('English title');

  await user.clear(field);
  await user.type(field, 'Unsaved title');
  await user.click(screen.getByRole('button', { name: 'Save settings' }));

  expect(await screen.findByText('Unable to save settings.')).toBeVisible();
  expect(hero().getByLabelText('English title')).toHaveValue('Unsaved title');
});

it('shows an Arabic loading state before settings arrive', () => {
  localStorage.setItem('baytara_admin_language', 'ar');
  fetch.mockImplementation(() => new Promise(() => {}));

  renderSettings();

  expect(screen.getByText('جارٍ التحميل…')).toBeVisible();
});

it('shows the daily dollar rate and lets the admin replace it', async () => {
  const user = userEvent.setup();
  const defaultFetch = fetch.getMockImplementation();
  fetch.mockImplementation((input, options = {}) => (String(input).endsWith('/admin/settings') && options.method !== 'PUT'
    ? response({ settings: { ...settings, usd_rate_auto: { rate: 53.8894 } } }) : defaultFetch(input, options)));
  renderSettings();
  await user.click(await screen.findByRole('tab', { name: 'Integrations' }).catch(() => screen.getByRole('button', { name: 'Integrations' })));
  expect(screen.getByText('53.8894')).toBeVisible();
  await user.type(screen.getByTestId('usd-rate'), '54.5');
  await user.click(screen.getAllByRole('button', { name: /save/i })[0]);
  await waitFor(() => {
    const call = fetch.mock.calls.find(([, options]) => options?.method === 'PUT');
    expect(JSON.parse(call[1].body)).toMatchObject({ usd_rate_manual: '54.5' });
  });
});

it('writes an unpublished testimonial for one course, and switches Meta tracking on', async () => {
  const user = userEvent.setup();
  const base = fetch.getMockImplementation();
  fetch.mockImplementation((input, options) => (String(input).includes('/admin/courses')
    ? response({ courses: [{ id: 13, title: 'Bovine' }, { id: 14, title: 'Ovine' }] }) : base(input, options)));
  renderSettings();
  await screen.findByRole('heading', { name: 'Site settings' });

  const editor = screen.getByRole('heading', { name: 'Testimonials' }).closest('.settings-list-editor');
  await user.click(within(editor).getByRole('button', { name: '+ Add' }));
  await user.click(screen.getByRole('checkbox', { name: 'Published on the site' }));
  await user.click(await screen.findByRole('checkbox', { name: 'Bovine' }));
  await user.click(screen.getByRole('button', { name: 'Save' }));
  await user.click(screen.getByRole('button', { name: 'Integrations' }));
  await user.selectOptions(screen.getByTestId('meta-tracking'), 'on');
  await user.click(screen.getByRole('button', { name: 'Save settings' }));

  const call = fetch.mock.calls.find(([input, options]) => String(input).endsWith('/admin/settings') && options?.method === 'PUT');
  const sent = JSON.parse(call[1].body);
  expect(sent.testimonials).toEqual([expect.objectContaining({ published: false, home: true, courses: [13] })]);
  expect(sent.meta_tracking).toBe('on');
});

it('has a box for each mode\'s Kashier keys, says which are saved, and explains a refusal', async () => {
  const user = userEvent.setup();
  const base = fetch.getMockImplementation();
  fetch.mockImplementation((input, options = {}) => (options.method === 'PUT'
    ? response({ error: 'validation', errors: ['kashier_live_keys_missing'] }, 422) : base(input, options)));
  renderSettings();
  await user.click(await screen.findByRole('button', { name: 'Integrations' }));
  expect(screen.getByTestId('secret_kashier_api_key')).toHaveAttribute('placeholder', 'Saved. Leave empty to keep it');
  expect(screen.getByTestId('secret_kashier_live_api_key')).toHaveAttribute('placeholder', 'Missing');

  await user.selectOptions(screen.getByTestId('kashier-mode'), 'live');
  await user.click(screen.getByRole('button', { name: 'Save settings' }));
  expect(await screen.findByText(/Real payments cannot be switched on before/)).toBeVisible();

  // Only what was changed here is sent, so a page left open cannot undo somebody else's work.
  const call = fetch.mock.calls.find(([, options]) => options?.method === 'PUT');
  expect(JSON.parse(call[1].body)).toEqual({ kashier_mode: 'live' });
});
