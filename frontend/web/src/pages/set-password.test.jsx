/* @vitest-environment jsdom */
// Setting a password from the profile: with the old one, or by confirming with Google.

import '@testing-library/jest-dom/vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../App.jsx';
import { AuthProvider } from '../lib/auth.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import { clearPublicCache } from '../lib/api.js';

const student = {
  id: 5, name: 'Dr Omar', email: 'o@example.test', phone: '+201000000000', role: 'student',
  locale: 'en', has_password: true, has_google: true, created_at: '2025-03-04T00:00:00+00:00',
};

const json = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
}));

let sent;
let confirmWithGoogle;

function open(user, answer = () => json({ user: { ...user, has_password: true } })) {
  sent = [];
  vi.stubGlobal('fetch', vi.fn((input, init = {}) => {
    const url = String(input);
    if (url.includes('/auth/password')) {
      sent.push(JSON.parse(init.body));
      return answer(sent.length);
    }
    if (url.includes('/auth/google-config')) return json({ client_id: 'web-client' });
    if (url.includes('/auth/me')) return json({ user });
    if (url.includes('/settings')) return json({ settings: {} });
    return json({});
  }));
  window.google = { accounts: { id: {
    initialize: ({ callback }) => {
      confirmWithGoogle = () => act(() => callback({ credential: 'google-proof' }));
    },
    renderButton: (host) => { host.innerHTML = '<button type="button">Google</button>'; },
  } } };
  window.history.replaceState({}, '', '/dashboard/profile?tab=settings');
  render(<BrowserRouter><I18nProvider><AuthProvider><App /></AuthProvider></I18nProvider></BrowserRouter>);
}

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save password' }));

beforeEach(() => {
  clearPublicCache();
  localStorage.clear();
  localStorage.setItem('baytara_lang', 'en');
  localStorage.setItem('baytara_token', 'token');
  window.scrollTo = vi.fn();
});

afterEach(() => {
  cleanup();
  delete window.google;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it('changes it with the current password', async () => {
  open(student);
  await screen.findByRole('heading', { name: 'Password' });
  type(/New password/, 'new-secret-1');
  type('Current password', 'old-secret');
  fireEvent.click(screen.getByRole('checkbox', { name: 'Show password' }));
  expect(screen.getByLabelText('Current password')).toHaveAttribute('type', 'text');
  save();
  expect(await screen.findByText('Your new password is saved.')).toBeInTheDocument();
  expect(sent).toEqual([{ new_password: 'new-secret-1', current_password: 'old-secret' }]);
  expect(screen.getByLabelText(/New password/)).toHaveValue('');
});

it('replaces a forgotten one by confirming with Google', async () => {
  open(student);
  await screen.findByRole('button', { name: 'Google' });
  type(/New password/, 'new-secret-1');
  confirmWithGoogle();
  expect(screen.getByText(/Confirmed with Google/)).toBeInTheDocument();
  expect(screen.queryByLabelText('Current password')).toBeNull();
  save();
  await screen.findByText('Your new password is saved.');
  expect(sent).toEqual([{ new_password: 'new-secret-1', credential: 'google-proof' }]);
});

it('never asks a Google-only account for a password it does not have', async () => {
  open({ ...student, has_password: false });
  expect(await screen.findByText(/You sign in with Google only/)).toBeInTheDocument();
  expect(screen.queryByLabelText('Current password')).toBeNull();
});

it('offers no Google confirmation to an account without Google', async () => {
  open({ ...student, has_google: false });
  await screen.findByRole('heading', { name: 'Password' });
  type(/New password/, 'new-secret-1');
  save();
  expect(screen.getByRole('alert')).toHaveTextContent('Enter the current password.');
  expect(screen.queryByRole('button', { name: 'Google' })).toBeNull();
  expect(sent).toEqual([]);
});

it('says what went wrong, keeps the new password, and asks Google again', async () => {
  open(student, () => json({ error: 'google_account_mismatch' }, 403));
  await screen.findByRole('button', { name: 'Google' });
  type(/New password/, 'short');
  confirmWithGoogle();
  save();
  expect(screen.getByRole('alert')).toHaveTextContent('at least 8');
  expect(sent).toEqual([]);

  type(/New password/, 'new-secret-1');
  save();
  expect(await screen.findByText(/different Google account/)).toBeInTheDocument();
  expect(screen.getByLabelText(/New password/)).toHaveValue('new-secret-1');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Google' })).toBeInTheDocument());
});
