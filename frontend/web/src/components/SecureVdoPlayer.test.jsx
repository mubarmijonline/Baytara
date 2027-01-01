/* @vitest-environment jsdom */

import '@testing-library/jest-dom/vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import SecureVdoPlayer, { qualityLabels } from './SecureVdoPlayer.jsx';
import { setToken } from '../lib/api.js';
import { clearPublicCache } from '../lib/api.js';

function json(data, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }));
}

function fakePlayer() {
  const listeners = new Map();
  const video = {
    currentTime: 0,
    duration: 120,
    addEventListener: vi.fn((name, handler) => listeners.set(name, handler)),
    removeEventListener: vi.fn((name, handler) => {
      if (listeners.get(name) === handler) listeners.delete(name);
    }),
  };
  const player = {
    video,
    api: {
      getTotalPlayed: vi.fn(() => Promise.resolve(0)),
      getTotalCovered: vi.fn(() => Promise.resolve(0)),
    },
  };
  return { player, listeners };
}

const playback = {
  otp: 'short-lived-otp',
  playbackInfo: 'short-lived-playback',
  session_id: '11111111-1111-4111-8111-111111111111',
};

beforeEach(() => {
  clearPublicCache();   // module-level, and vitest isolates per file not per test
  localStorage.clear();
  setToken('viewer-token');
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(new Date('2026-08-01T17:00:00Z'));
});

afterEach(() => {
  cleanup();
  delete window.VdoPlayer;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it('reports official player transitions and throttles heartbeats', async () => {
  const { player, listeners } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  const bodies = [];
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    if (String(input).includes('/events')) {
      bodies.push(JSON.parse(options.body));
      return json({ session: { status: 'playing' } });
    }
    return json({});
  }));
  const onEnded = vi.fn();
  const view = render(<SecureVdoPlayer playback={playback} title="Introduction" onEnded={onEnded} />);

  await waitFor(() => expect(window.VdoPlayer.getInstance).toHaveBeenCalled());
  await act(async () => listeners.get('play')());
  expect(bodies.map((body) => body.type)).toEqual(['play']);

  player.video.currentTime = 10;
  player.api.getTotalPlayed.mockResolvedValue(10);
  player.api.getTotalCovered.mockResolvedValue(9);
  await act(async () => listeners.get('timeupdate')());
  expect(bodies.map((body) => body.type)).toEqual(['play']);

  vi.setSystemTime(new Date('2026-08-01T17:00:16Z'));
  await act(async () => listeners.get('timeupdate')());
  expect(bodies.map((body) => body.type)).toEqual(['play', 'heartbeat']);

  await act(async () => listeners.get('pause')());
  await act(async () => listeners.get('play')());
  await act(async () => listeners.get('ended')());
  expect(bodies.map((body) => body.type)).toEqual(['play', 'heartbeat', 'pause', 'resume', 'ended']);
  expect(onEnded).toHaveBeenCalledTimes(1);

  view.unmount();
  expect(player.video.removeEventListener).toHaveBeenCalledTimes(7);
});

it('seeks to the saved resume position when playback starts', async () => {
  const { player } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  vi.stubGlobal('fetch', vi.fn(() => json({})));

  render(
    <SecureVdoPlayer
      playback={{ ...playback, resume_position_seconds: 87 }}
      title="Introduction"
    />,
  );

  await waitFor(() => expect(window.VdoPlayer.getInstance).toHaveBeenCalled());
  expect(player.video.currentTime).toBe(87);
});

it('retries a failed event with the same client event id', async () => {
  const { player, listeners } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  const bodies = [];
  let requests = 0;
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    if (!String(input).includes('/events')) return json({});
    requests += 1;
    bodies.push(JSON.parse(options.body));
    return requests === 1 ? json({ error: 'temporary' }, 503) : json({ session: { status: 'playing' } });
  }));

  render(<SecureVdoPlayer playback={playback} title="Introduction" />);
  await waitFor(() => expect(window.VdoPlayer.getInstance).toHaveBeenCalled());
  await act(async () => listeners.get('play')());
  await waitFor(() => expect(requests).toBe(2));
  expect(bodies[0].event_id).toBe(bodies[1].event_id);
});

it('uses a backend-valid UUID when randomUUID is unavailable', async () => {
  const { player, listeners } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  vi.stubGlobal('crypto', {
    getRandomValues: (bytes) => {
      bytes.fill(7);
      return bytes;
    },
  });
  let body;
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    if (String(input).includes('/events')) body = JSON.parse(options.body);
    return json({ session: { status: 'playing' } });
  }));

  render(<SecureVdoPlayer playback={playback} title="Introduction" />);
  await waitFor(() => expect(window.VdoPlayer.getInstance).toHaveBeenCalled());
  await act(async () => listeners.get('play')());
  expect(body.event_id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});

it('prevents browser context menu and drag actions over the secure player', async () => {
  const { player } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  vi.stubGlobal('fetch', vi.fn(() => json({})));

  render(<SecureVdoPlayer playback={playback} title="Introduction" />);
  const shell = screen.getByTestId('secure-video-shell');
  const contextEvent = new MouseEvent('contextmenu', { bubbles: true, cancelable: true });
  const dragEvent = new MouseEvent('dragstart', { bubbles: true, cancelable: true });

  shell.dispatchEvent(contextEvent);
  shell.dispatchEvent(dragEvent);

  expect(contextEvent.defaultPrevented).toBe(true);
  expect(dragEvent.defaultPrevented).toBe(true);
});

it('skips ten seconds and changes speed through the VdoCipher player API', async () => {
  // Client, 2026-12-21. VdoCipher documents player.video.currentTime and playbackRate.
  const { player } = fakePlayer();
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  vi.stubGlobal('fetch', vi.fn(() => json({})));
  render(<SecureVdoPlayer playback={playback} title="Introduction" />);
  await waitFor(() => expect(window.VdoPlayer.getInstance).toHaveBeenCalled());

  player.video.currentTime = 30;
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'تقديم ١٠ ثوانٍ' })); });
  expect(player.video.currentTime).toBe(40);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'رجوع ١٠ ثوانٍ' })); });
  expect(player.video.currentTime).toBe(30);
  fireEvent.click(screen.getByTestId('vdo-speed'));
  expect(player.video.playbackRate).toBe(1.25);
  expect(screen.getByTestId('vdo-speed')).toHaveTextContent('1.25x');
});

it('names qualities by height, and tells two of one height apart', () => {
  const at = (width, height) => ({ width, height });
  expect(qualityLabels([at(1920, 1080), at(1280, 720)])).toEqual({ label: ['PIXELS'], separator: '' });
  expect(qualityLabels([at(1920, 1080), at(1920, 1080), at(1280, 720)]).label).toEqual(['PIXELS', 'NATURAL']);
  expect(qualityLabels([])).toBeNull();
  expect(qualityLabels([{ bandwidth: 400000 }])).toBeNull();   // a player that stops giving sizes
});

it('hands the names to the player once it knows its qualities, and plays on without them', async () => {
  const { player, listeners } = fakePlayer();
  player.api.getVideoQualities = vi.fn(() => Promise.resolve({ adaptive: true, qualities: [] }));
  player.api.updatePlayerConfig = vi.fn(() => Promise.resolve());
  window.VdoPlayer = { getInstance: vi.fn(() => player) };
  vi.stubGlobal('fetch', vi.fn(() => json({ session: { status: 'playing' } })));
  const onSecurityError = vi.fn();
  render(<SecureVdoPlayer playback={playback} title="Lesson" onSecurityError={onSecurityError} />);
  await waitFor(() => expect(player.api.getVideoQualities).toHaveBeenCalled());
  expect(player.api.updatePlayerConfig).not.toHaveBeenCalled();
  player.api.getVideoQualities.mockResolvedValue({ adaptive: true, qualities: [{ width: 1920, height: 1080 }, { width: 1280, height: 720 }] });
  await act(async () => listeners.get('canplay')());
  await act(async () => listeners.get('play')());
  expect(player.api.updatePlayerConfig).toHaveBeenCalledTimes(1);
  expect(player.api.updatePlayerConfig).toHaveBeenCalledWith({ qualityTrackLabels: { label: ['PIXELS'], separator: '' } });
  expect(onSecurityError).not.toHaveBeenCalled();
});
