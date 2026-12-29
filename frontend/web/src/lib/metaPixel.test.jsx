/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

let settings;
vi.mock('./site-settings.jsx', () => ({ useSiteSettings: () => settings }));

const calls = () => (window.fbq?.queue || []).map((args) => [...args]);
const cookie = () => (document.cookie.match(/baytara_meta=([^;]*)/) || [])[1];
const relayed = () => fetch.mock.calls.filter(([url]) => url === '/api/v1/meta/events').map(([, o]) => JSON.parse(o.body));

async function open(path = '/courses') {
  window.history.replaceState({}, '', path);
  const { default: MetaPixel } = await import('../components/MetaPixel.jsx');
  render(<MemoryRouter initialEntries={['/courses']}><MetaPixel /></MemoryRouter>);
  await act(async () => { await vi.advanceTimersByTimeAsync(3100); });
}

describe('Meta tracking on the website', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.useFakeTimers();
    settings = {};
    global.fetch = vi.fn().mockResolvedValue({ ok: true });
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    delete window.fbq; delete window._fbq; delete navigator.globalPrivacyControl;
    document.head.querySelectorAll('script').forEach((s) => s.remove());
    document.cookie = 'baytara_meta=; path=/; max-age=0';
    localStorage.clear();
  });

  it('is entirely absent until it is switched on', async () => {
    await open();
    expect(window.fbq).toBeUndefined();
    expect(document.querySelector('script[src*="facebook"]')).toBeNull();
    expect(cookie()).toBeUndefined();
    expect(relayed()).toEqual([]);
  });

  it('reports a page once, with the same id from the browser and the server', async () => {
    settings = { meta_tracking: 'on' };
    await open('/courses?next=/private&utm_source=fb');
    const view = calls().find((c) => c[0] === 'track' && c[1] === 'PageView');
    expect(relayed()).toEqual([{ name: 'PageView', id: view[3].eventID, url: `${window.location.origin}/courses` }]);
    expect(cookie()).toBe('on');
  });

  it('respects Global Privacy Control', async () => {
    settings = { meta_tracking: 'on' };
    Object.defineProperty(navigator, 'globalPrivacyControl', { value: true, configurable: true });
    await open();
    expect(window.fbq).toBeUndefined();
  });

  it('lets a tester in while it is off, and says so on the page', async () => {
    await open('/?meta_test=TEST4242');
    expect(cookie()).toBe('TEST4242');
    expect(screen.getByRole('status')).toHaveTextContent('TEST4242');
    expect(relayed()).toHaveLength(1);
  });

  it('repeats a server event once, however often the page is reloaded', async () => {
    settings = { meta_tracking: 'on' };
    await open();
    const track = [{ name: 'Purchase', id: 'purchase-7', params: { value: 990, currency: 'EGP' } },
      { name: 'StartLesson', id: 'startlesson-1-course-2', custom: true, params: {} }];
    for (let i = 0; i < 2; i += 1) window.dispatchEvent(new CustomEvent('baytara:track', { detail: track }));
    expect(calls().filter((c) => c[1] === 'Purchase')).toEqual([
      ['track', 'Purchase', { value: 990, currency: 'EGP' }, { eventID: 'purchase-7' }]]);
    expect(calls().filter((c) => c[0] === 'trackCustom')).toHaveLength(1);
  });
});

it('the privacy policy says what the site does, on or off', async () => {
  const { MemoryRouter: Router } = await import('react-router-dom');
  const { default: Privacy } = await import('../pages/Privacy.jsx');
  settings = {};
  render(<Router><Privacy /></Router>);
  expect(screen.getByText(/ولا نستخدم أدوات تتبّع/)).toBeVisible();
  cleanup();
  settings = { meta_tracking: 'on' };
  render(<Router><Privacy /></Router>);
  expect(screen.queryByText(/ولا نستخدم أدوات تتبّع/)).toBeNull();
  expect(screen.getByText(/Meta Pixel وConversions API/)).toBeVisible();
  cleanup();
});
