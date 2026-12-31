/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it } from 'vitest';
import { I18nProvider } from '../lib/i18n.jsx';
import BrowserGuidance from './BrowserGuidance.jsx';

afterEach(() => { cleanup(); localStorage.clear(); });

function show(gpuBrowser) {
  render(
    <MemoryRouter><I18nProvider>
      <BrowserGuidance mode="block" caps={{ blocked: 'gpu_off', platform: 'windows', gpuBrowser }} />
    </I18nProvider></MemoryRouter>,
  );
  return screen.getByTestId('browser-block');
}

it('gives Edge the three steps, ending at the app page and never at Safari', () => {
  const block = show('edge');
  expect(screen.getAllByRole('listitem')).toHaveLength(3);
  expect(block).toHaveTextContent('edge://settings/help');
  expect(screen.getAllByRole('listitem')[2].querySelector('a')).toHaveAttribute('href', '/app');
  expect(block).not.toHaveTextContent(/Safari|سفاري/);
  expect(block).not.toHaveTextContent('browser.gpu');
});

it('keeps the one-line path for other browsers', () => {
  const block = show('chrome');
  expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  expect(block).toHaveTextContent('Chrome: Settings > System');
});
