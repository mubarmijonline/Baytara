/* @vitest-environment jsdom */
// A sign-in refused for the device limit offers to ask the team for a reset, without a
// session, using the token the refusal carried (client, 2026-12-19).
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../App.jsx';
import { AuthProvider } from '../lib/auth.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import { clearPublicCache } from '../lib/api.js';

const json = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
}));
let resetCalls;
let refusal;

function renderAuth() {
  window.history.replaceState({}, '', '/auth');
  return render(
    <BrowserRouter><I18nProvider><AuthProvider><App /></AuthProvider></I18nProvider></BrowserRouter>,
  );
}

async function signIn() {
  renderAuth();
  fireEvent.change(await screen.findByPlaceholderText('you@email.com'), { target: { value: 'vet@example.test' } });
  fireEvent.change(screen.getByPlaceholderText('••••••••'), { target: { value: 'secret12' } });
  fireEvent.click(screen.getAllByRole('button', { name: 'Sign in' }).at(-1));
}

beforeEach(() => {
  clearPublicCache();
  localStorage.clear();
  localStorage.setItem('baytara_lang', 'en');
  window.scrollTo = vi.fn();
  resetCalls = [];
  refusal = { error: 'device_limit_reached', max_devices: 2, devices: [], request_token: 'tok-1', reset_request: null };
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    const url = String(input);
    if (url.includes('/settings')) return json({ settings: {} });
    if (url.includes('/auth/google-config')) return json({ client_id: '' });
    if (url.includes('/auth/login')) return json(refusal, 403);
    if (url.includes('/auth/device-reset-requests')) {
      resetCalls.push(JSON.parse(options.body));
      return json({ request: { id: 4, kind: 'reset', status: 'pending' } }, 201);
    }
    return json({});
  }));
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('offers the request on the refusal and sends it with the token', async () => {
  await signIn();
  expect(await screen.findByText(/ask the team to clear the devices/)).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/this is my own phone/), { target: { value: 'my phone' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send a request to the team' }));
  expect(await screen.findByText(/Your request is with the team/)).toBeInTheDocument();
  expect(resetCalls).toEqual([{ request_token: 'tok-1', reason: 'my phone' }]);
});

it('says the request is already waiting instead of offering it twice', async () => {
  refusal.reset_request = { id: 4, kind: 'reset', status: 'pending' };
  await signIn();
  expect(await screen.findByText(/Your request is with the team/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Send a request to the team' })).not.toBeInTheDocument();
});

it('shows nothing extra for other refusals', async () => {
  refusal = { error: 'invalid_credentials' };
  await signIn();
  await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument());
  expect(screen.queryByTestId('device-reset')).not.toBeInTheDocument();
});
