/* @vitest-environment jsdom */
// Buying, as the client tested it on 2026-12-22: the course page offers "pay and subscribe"
// itself (and "start" once bought), and the result page goes by our own record even when
// the gateway sends the buyer back saying it failed.
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../App.jsx';
import { AuthProvider } from '../lib/auth.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import { clearPublicCache, setToken } from '../lib/api.js';

const json = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
}));
const course = {
  id: 14, slug: 'ovine', title: 'Ovine ultrasonography', price: 590, currency: 'EGP', is_paid: true,
  access_type: 'baytarian', lock_reason: null, access_days: 180, status: 'published', lessons_count: 1,
  video_minutes: 30, level: 'intermediate', objectives: [], videos: [{ id: 81, title: 'L1', access_type: 'baytarian', has_video: true }],
  modules: [], instructor: { id: 3, name: 'Dr' }, category: { id: 1, name: 'Large', slug: 'large' },
};
let progress;
let paymentStatus;
let quote;
let shown;

function renderAt(path) {
  window.history.replaceState({}, '', path);
  return render(<BrowserRouter><I18nProvider><AuthProvider><App /></AuthProvider></I18nProvider></BrowserRouter>);
}

beforeEach(() => {
  clearPublicCache();
  localStorage.clear();
  localStorage.setItem('baytara_lang', 'en');
  setToken('viewer-token');
  window.scrollTo = vi.fn();
  progress = { enrolled: false, lessons: {}, percent: 0 };
  paymentStatus = 'paid';
  shown = course;
  quote = () => json({ kind: 'enroll', expected_amount: 590, final_amount: 590, discount: 0, currency: 'EGP', charge_amount: 590 });
  vi.stubGlobal('fetch', vi.fn((input) => {
    const url = String(input);
    if (url.includes('/settings')) return json({ settings: {} });
    if (url.includes('/auth/me')) return json({ user: { id: 5, name: 'Marwan', email: 'm@x.test', phone: '+201000000000', role: 'student', is_baytarian: true } });
    if (url.includes('/progress')) return json(progress);
    if (url.includes('/payment/quote')) return quote();
    if (url.includes('/payment/1')) {
      return json({ payment: { id: 1, status: typeof paymentStatus === 'function' ? paymentStatus(url) : paymentStatus } });
    }
    if (url.includes('/courses/ovine/reviews')) return json({ reviews: [] });
    if (url.includes('/courses/ovine')) return json({ course: shown });
    if (url.includes('/instructors/3')) return json({ instructor: { id: 3, name: 'Dr' } });
    if (url.includes('/courses')) return json({ courses: [] });
    return json({});
  }));
});

afterEach(() => { cleanup(); setToken(''); vi.restoreAllMocks(); });

it('offers pay and subscribe on the course page itself, with the price', async () => {
  renderAt('/courses/ovine');
  expect((await screen.findAllByText('Pay and subscribe · 590 EGP')).length).toBeGreaterThan(0);
  // Asked as the viewer, so a verified vet is not told to verify (client, 2026-12-22).
  const call = fetch.mock.calls.find(([url]) => String(url).includes('/courses/ovine?'));
  expect(call[1].headers.Authorization).toBe('Bearer viewer-token');
});

it('offers start, not a second purchase, once the course is bought', async () => {
  progress = { enrolled: true, expired: false, lessons: {}, percent: 0 };
  renderAt('/courses/ovine');
  expect((await screen.findAllByText('Start course')).length).toBeGreaterThan(0);
  expect(screen.queryByText(/Pay and subscribe/)).not.toBeInTheDocument();
});

it('says paid when the record is paid, even if the gateway came back saying it failed', async () => {
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('تم الدفع بنجاح')).toBeVisible();
  expect(screen.queryByText('لم تكتمل عملية الدفع')).not.toBeInTheDocument();
});

it('says failed when the record failed', async () => {
  paymentStatus = 'failed';
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('لم تكتمل عملية الدفع')).toBeVisible();
});

it('tells a buyer abroad the dollar price and the pounds that will be charged', async () => {
  quote = () => json({ kind: 'enroll', expected_amount: 30, final_amount: 30, discount: 0, currency: 'USD', charge_amount: 1616.68 });
  renderAt('/buy/ovine');
  expect(await screen.findByText(/· 30 USD$/)).toBeVisible();
  expect(screen.getByTestId('charged-in-egp')).toHaveTextContent('1,616.68 EGP');
  expect(screen.queryByText(/mobile wallet/)).not.toBeInTheDocument();
});

it('shows only pounds to a buyer in Egypt', async () => {
  renderAt('/buy/ovine');
  expect(await screen.findByText(/· 590 EGP$/)).toBeVisible();
  expect(screen.queryByTestId('charged-in-egp')).not.toBeInTheDocument();
});

it('says so when there is no exchange rate to charge a dollar price with', async () => {
  quote = () => json({ error: 'rate_unavailable' }, 503);
  renderAt('/buy/ovine');
  expect(await screen.findByText(/exchange rate is not available/)).toBeVisible();
});

it('asks for the payment to be looked up at Kashier before it says failed', async () => {
  paymentStatus = (url) => (url.includes('check=1') ? 'paid' : 'failed');
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('تم الدفع بنجاح')).toBeVisible();
  expect(screen.queryByText('لم تكتمل عملية الدفع')).toBeNull();
});

it('says a refunded payment was returned, not that it is still being processed', async () => {
  paymentStatus = 'refunded';
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('تم رد المبلغ')).toBeVisible();
});

it('says coming soon, and sells nothing, while a paid course has no lessons', async () => {
  shown = { ...course, lessons_count: 0, videos: [], lock_reason: 'needs_baytarian' };
  renderAt('/courses/ovine');
  const [soon] = await screen.findAllByTestId('course-soon');
  expect(soon).toBeDisabled();
  expect(soon).toHaveTextContent('Coming soon');
  expect(screen.queryByTestId('course-pay')).toBeNull();
});
