/* @vitest-environment jsdom */

import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { api } from '../src/api.js';
import { LanguageProvider } from '../src/i18n.jsx';
import VideoTraffic from '../src/pages/VideoTraffic.jsx';

const GIB = 1024 ** 3;
const report = {
  month: '2026-12', bytes: 4 * GIB, estimated: true, charge_usd: 0.72, charge_egp: 36, viewers: 1,
  usd_rate: 50, read_at: new Date().toISOString(),
  months: [{ month: '2026-12', bytes: 4 * GIB, estimated: true, charge_usd: 0.72, charge_egp: 36 }],
  videos: [{ id: 7, title: 'Lecture', bytes: 4 * GIB, viewers: 1, charge_usd: 0.72, charge_egp: 36 }],
  students: [{ id: 3, name: null, email: null, bytes: 4 * GIB, charge_usd: 0.72, charge_egp: 36 }],
};

async function show(data) {
  vi.spyOn(api, 'videoTraffic').mockResolvedValue(data);
  localStorage.setItem('baytara_admin_language', 'en');
  render(
    <MemoryRouter><LanguageProvider>
      <VideoTraffic searchParams={new URLSearchParams()} setSearchParams={() => {}} />
    </LanguageProvider></MemoryRouter>,
  );
  await screen.findByText('All months');
}

afterEach(() => { cleanup(); localStorage.clear(); vi.restoreAllMocks(); });

it('shows the traffic, the amount due and the shares', async () => {
  await show(report);
  expect(screen.getByText('36.00 EGP')).toBeInTheDocument();
  expect(screen.getAllByText('4.0 GB').length).toBe(4);
  expect(screen.getAllByText('$0.72').length).toBe(4);
  expect(screen.getByRole('link', { name: 'Lecture' })).toHaveAttribute('href', '/videos/7');
  expect(screen.getByText('Deleted account #3')).toBeInTheDocument();
  expect(screen.queryByTestId('traffic-parts')).toBeNull();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('shows how the amount is made up when the server sends it', async () => {
  await show({ ...report, google_usd: 0.48, percent: 50 });
  expect(screen.getByTestId('traffic-parts')).toHaveTextContent('Google cost $0.48 + our percent 50% = $0.72');
});

it('says so when the figures are old or no percent is set', async () => {
  await show({ ...report, charge_usd: null, charge_egp: null, read_at: '2026-01-01T00:00:00Z' });
  expect(screen.getByRole('alert')).toHaveTextContent('not been updated');
  expect(screen.getByText(/percent is not set yet/)).toBeInTheDocument();
});
