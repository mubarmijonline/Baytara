/* @vitest-environment jsdom */
// "Free lectures for verified veterinarians" (client, 2026-12-21): the vet_free videos in a
// section of their own on the library, with a way to verify for anyone not verified yet.
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../App.jsx';
import { AuthProvider } from '../lib/auth.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import { clearPublicCache } from '../lib/api.js';

const json = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
}));
const lecture = { id: 23, title: 'Uterine catheter', access_type: 'vet_free', can_play: false, duration_minutes: 40 };
const clip = { id: 5, title: 'Platform tour', access_type: 'free', can_play: true, duration_minutes: 2 };

function renderAt(path) {
  window.history.replaceState({}, '', path);
  return render(<BrowserRouter><I18nProvider><AuthProvider><App /></AuthProvider></I18nProvider></BrowserRouter>);
}

beforeEach(() => {
  clearPublicCache();
  localStorage.clear();
  localStorage.setItem('baytara_lang', 'en');
  window.scrollTo = vi.fn();
  vi.stubGlobal('fetch', vi.fn((input) => {
    const url = String(input);
    if (url.includes('/settings')) return json({ settings: {} });
    if (url.includes('/categories')) return json({ categories: [] });
    if (url.includes('/videos') && url.includes('access_type=vet_free')) return json({ videos: [lecture], total: 1, pages: 1 });
    if (url.includes('/videos')) return json({ videos: [clip, lecture], total: 2, pages: 1 });
    return json({});
  }));
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('gathers the vet-only free lectures under their own heading, with a way to verify', async () => {
  renderAt('/videos');
  const section = await screen.findByTestId('vet-lectures');
  expect(within(section).getByRole('heading', { name: 'Free lectures for verified veterinarians' })).toBeVisible();
  expect(within(section).getByText('Uterine catheter')).toBeInTheDocument();
  expect(within(section).queryByText('Platform tour')).not.toBeInTheDocument();
  // Signed out: verifying starts with signing in, and comes back to the lectures.
  expect(within(section).getByTestId('vet-lectures-verify'))
    .toHaveAttribute('href', `/auth?next=${encodeURIComponent('/videos?access_type=vet_free')}`);

  fireEvent.click(within(section).getByRole('button', { name: 'All lectures' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Free lectures for verified veterinarians' })).toBeVisible();
  expect(window.location.search).toContain('access_type=vet_free');
});

it('puts the lectures on the home page too, near the top, with a way to all of them', async () => {
  renderAt('/');
  const spotlight = await screen.findByTestId('home-vet-lectures');
  expect(within(spotlight).getByRole('heading', { name: 'Free lectures for verified veterinarians' })).toBeVisible();
  expect(within(spotlight).getByText('Uterine catheter')).toBeInTheDocument();
  expect(within(spotlight).getByRole('link', { name: 'See all free lectures' }))
    .toHaveAttribute('href', '/videos?access_type=vet_free');
  expect(within(spotlight).getByTestId('vet-lectures-verify')).toBeInTheDocument();
});
