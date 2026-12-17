/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AppDownload, { devicePlatform, PLAY_URL } from './AppDownload.jsx';
import { I18nProvider } from '../lib/i18n.jsx';

const ANDROID = 'Mozilla/5.0 (Linux; Android 14; SM-A546E) Chrome/131.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1';
const WINDOWS = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/158.0 Safari/537.36';

function renderOn(ua, path = '/app') {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(ua);
  localStorage.setItem('baytara_lang', 'en');
  return render(
    <MemoryRouter initialEntries={[path]}>
      <I18nProvider><AppDownload /></I18nProvider>
    </MemoryRouter>,
  );
}

describe('the download-the-app page', () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); localStorage.clear(); });

  it('tells devices apart, iPadOS included', () => {
    expect(devicePlatform({ userAgent: ANDROID })).toBe('android');
    expect(devicePlatform({ userAgent: IPHONE })).toBe('ios');
    expect(devicePlatform({ userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', maxTouchPoints: 5 })).toBe('ios');
    expect(devicePlatform({ userAgent: WINDOWS })).toBe('desktop');
  });

  it('shows Android only Google Play', () => {
    renderOn(ANDROID);
    expect(screen.getByRole('link', { name: /Google Play/ })).toHaveAttribute('href', PLAY_URL);
    expect(screen.queryByText('App Store')).toBeNull();
  });

  it('shows iPhone the App Store as coming soon, and the website', () => {
    renderOn(IPHONE);
    expect(screen.queryByText('Google Play')).toBeNull();
    expect(screen.getByText('Coming soon')).toBeVisible();
    expect(screen.queryByRole('link', { name: /App Store/ })).toBeNull();
    expect(screen.getByRole('link', { name: 'Use the website' })).toHaveAttribute('href', '/auth');
  });

  it('shows a computer both stores and the QR code', () => {
    renderOn(WINDOWS);
    expect(screen.getByRole('link', { name: /Google Play/ })).toBeVisible();
    expect(screen.getByText('App Store')).toBeVisible();
    expect(screen.getByAltText('QR code to download the Baytara app')).toBeVisible();
  });
});
