/* @vitest-environment jsdom */
// Buying, as the client tested it on 2026-12-22: the course page offers "pay and subscribe"
// itself (and "start" once bought), and the result page goes by our own record even when
// the gateway sends the buyer back saying it failed.
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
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
let testMode;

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
  testMode = false;
  quote = () => json({ kind: 'enroll', expected_amount: 590, final_amount: 590, discount: 0, currency: 'EGP', charge_amount: 590 });
  vi.stubGlobal('fetch', vi.fn((input) => {
    const url = String(input);
    if (url.includes('/settings')) return json({ settings: {} });
    if (url.includes('/auth/me')) return json({ user: { id: 5, name: 'Marwan', email: 'm@x.test', phone: '+201000000000', role: 'student', is_baytarian: true } });
    if (url.includes('/progress')) return json(progress);
    if (url.includes('/payment/quote')) return quote();
    if (url.includes('/payment/1')) {
      return json({ payment: { id: 1, kind: 'enroll', amount: 590, currency: 'EGP', reference: 'BT-1', is_test: testMode, created_at: '2027-01-01T10:00:00+00:00', item: { type: 'course', id: 14, title: 'Ovine ultrasonography', slug: 'ovine' }, status: typeof paymentStatus === 'function' ? paymentStatus(url) : paymentStatus } });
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
  expect(await screen.findByText('Payment successful')).toBeVisible();
  expect(screen.queryByText('Payment not completed')).not.toBeInTheDocument();
});

it('says failed when the record failed', async () => {
  paymentStatus = 'failed';
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('Payment not completed')).toBeVisible();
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
  expect(await screen.findByText('Payment successful')).toBeVisible();
  expect(screen.queryByText('Payment not completed')).toBeNull();
});

it('says a refunded payment was returned, not that it is still being processed', async () => {
  paymentStatus = 'refunded';
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('Payment refunded')).toBeVisible();
});

it('says coming soon, and sells nothing, while a paid course has no lessons', async () => {
  shown = { ...course, lessons_count: 0, videos: [], lock_reason: 'needs_baytarian' };
  renderAt('/courses/ovine');
  const [soon] = await screen.findAllByTestId('course-soon');
  expect(soon).toBeDisabled();
  expect(soon).toHaveTextContent('Coming soon');
  expect(screen.queryByTestId('course-pay')).toBeNull();
});

it('is a receipt, in the language of the page, with one way on', async () => {
  renderAt('/payment/callback?status=success&pid=1');
  expect(await screen.findByText('Payment successful')).toBeVisible();
  expect(screen.getByText('BT-1')).toBeVisible();
  expect(screen.getByText('590 EGP')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Start the course' })).toHaveAttribute('href', '/courses/ovine');
  expect(document.querySelector('.pay-page').textContent).not.toMatch(/[\u0621-\u064a]/);
  expect(screen.queryByText('Test payment')).toBeNull();
});

it('does not leave somebody whose payment failed waiting, and sends them back to pay', async () => {
  paymentStatus = 'pending';   // left at the bank's page: nothing was ever recorded
  testMode = true;
  renderAt('/payment/callback?status=fail&pid=1');
  expect(await screen.findByText('Confirming your payment')).toBeVisible();
  expect(await screen.findByText('Payment not completed', {}, { timeout: 4000 })).toBeVisible();
  expect(screen.getByRole('link', { name: 'Try again' })).toHaveAttribute('href', '/buy/ovine');
  expect(screen.getByText('Test payment')).toBeVisible();
  // Kashier was asked, not only our own record.
  expect(fetch.mock.calls.some(([url]) => String(url).includes('/payment/1?check=1'))).toBe(true);
  // And the money turning up late still changes the answer.
  paymentStatus = 'paid';
  expect(await screen.findByText('Payment successful', {}, { timeout: 4000 })).toBeVisible();
}, 12_000);

it('tells Kashier which language the buyer is reading', async () => {
  renderAt('/buy/ovine');
  fireEvent.click(await screen.findByRole('button', { name: /Pay now · 590 EGP/ }));
  await waitFor(() => {
    const call = fetch.mock.calls.find(([url]) => String(url).endsWith('/payment/checkout'));
    expect(JSON.parse(call[1].body)).toMatchObject({ course_id: 14, lang: 'en' });
  });
});

it('has no Arabic left on the English pay page', async () => {
  renderAt('/buy/ovine');
  await screen.findByRole('button', { name: /Pay now/ });
  const page = document.querySelector('.pay-page').cloneNode(true);
  page.querySelectorAll('img').forEach((image) => image.remove());
  expect(page.textContent).not.toMatch(/[\u0621-\u064a]/);
});

it('makes the seal while it checks, and stamps the answer on it', async () => {
  let answer;
  const ready = fetch.getMockImplementation();
  fetch.mockImplementation((url, options) => (String(url).includes('/payment/1')
    ? new Promise((done) => { answer = () => ready(url, options).then(done); }) : ready(url, options)));
  renderAt('/payment/callback?status=success&pid=1');
  await screen.findByText('Confirming your payment');
  expect(document.querySelector('.pay-engrave')).not.toBeNull();
  expect(document.querySelector('.brand-loader')).toBeNull();   // the ordinary sign is for ordinary waits
  answer();
  await screen.findByText('Payment successful');
  expect(document.querySelector('.pay-seal-paid .pay-seal-sign')).not.toBeNull();
  expect(document.querySelector('.pay-engrave')).toBeNull();
});
