/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import Header from './Header.jsx';
import { AuthProvider } from '../lib/auth.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import { PLAY_URL } from '../pages/AppDownload.jsx';

const ANDROID = 'Mozilla/5.0 (Linux; Android 14; SM-A546E) Chrome/131.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1';

function renderOn(ua, path = '/') {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(ua);
  return render(
    <MemoryRouter initialEntries={[path]}>
      <I18nProvider><AuthProvider><Header /></AuthProvider></I18nProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => { localStorage.clear(); localStorage.setItem('baytara_lang', 'en'); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('takes an Android phone straight to Google Play from the header', () => {
  renderOn(ANDROID);
  expect(screen.getByRole('link', { name: 'Get the app' })).toHaveAttribute('href', PLAY_URL);
});

it('takes an iPhone to the app page, which says the App Store is coming', () => {
  renderOn(IPHONE);
  expect(screen.getByRole('link', { name: 'Get the app' })).toHaveAttribute('href', '/app');
});

it('repeats it in the menu, and leaves it out of the header on the app page itself', () => {
  renderOn(IPHONE, '/app');
  expect(screen.queryByRole('link', { name: 'Get the app' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Menu' }));
  expect(screen.getByRole('link', { name: 'Get the app' })).toHaveClass('drawer-app');
});
