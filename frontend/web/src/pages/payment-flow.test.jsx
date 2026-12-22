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
  vi.stubGlobal('fetch', vi.fn((input) => {
    const url = String(input);
    if (url.includes('/settings')) return json({ settings: {} });
    if (url.includes('/auth/me')) return json({ user: { id: 5, name: 'Marwan', email: 'm@x.test', phone: '+201000000000', role: 'student', is_baytarian: true } });
    if (url.includes('/progress')) return json(progress);
    if (url.includes('/payment/1')) return json({ payment: { id: 1, status: paymentStatus } });
    if (url.includes('/courses/ovine/reviews')) return json({ reviews: [] });
    if (url.includes('/courses/ovine')) return json({ course });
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
