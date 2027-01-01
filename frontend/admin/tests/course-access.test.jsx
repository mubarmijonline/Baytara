/* @vitest-environment jsdom */

// A course and its lectures say separately who may watch, and the client closed four lectures to
// verified vets while the course stayed free for everyone (2027-01-01). The panel now asks.
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../src/App.jsx';
import { setToken } from '../src/api.js';
import { LanguageProvider } from '../src/i18n.jsx';

vi.setConfig({ testTimeout: 15_000 });

function response(data, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), {
    status, headers: { 'Content-Type': 'application/json' },
  }));
}

let course;
let sent;
let checked;

function renderAt(path) {
  window.history.replaceState({}, '', `/admin${path}`);
  return render(
    <BrowserRouter basename="/admin" future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <LanguageProvider><App /></LanguageProvider>
    </BrowserRouter>,
  );
}

const lecture = (id, title, access_type) => ({ id, title, access_type, source: 'local', local_status: 'ready', assignment_count: 1 });
const who = (title) => screen.findByRole('combobox', { name: `Who can watch: ${title}` });

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('baytara_admin_language', 'en');
  setToken('test-token');
  sent = [];
  checked = [];
  course = {
    id: 17, title: 'Cattle', access_type: 'free', price: 0, currency: 'EGP', status: 'published',
    category: { id: 1 }, instructor: { id: 8, name: 'Dr Sara' },
    videos: [lecture(41, 'Intro', 'free'), lecture(56, 'Lecture one', 'free')],
  };
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    const url = String(input);
    const method = options.method || 'GET';
    if (method !== 'GET') sent.push([method, url.replace(/^.*\/admin\//, ''), options.body ? JSON.parse(options.body) : null]);
    if (url.endsWith('/admin/stats')) return response({ payments: {}, baytarian: {}, courses: {}, users: {} });
    if (url.includes('/access?')) return response({ lectures: checked });
    if (url.endsWith('/admin/courses/17/access')) return response({ course, changed: [], left: [] });
    if (url.endsWith('/admin/courses/17')) return response({ course });
    if (url.includes('/admin/courses')) return response({ courses: [course] });
    if (url.includes('/admin/categories') || url.endsWith('/categories')) return response({ categories: [{ id: 1, name: 'Cattle', slug: 'cattle' }] });
    if (url.includes('/admin/users')) return response({ users: [{ id: 8, name: 'Dr Sara' }] });
    return response({ items: [], videos: [], questions: [], exam: null });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('asks whether the whole course should follow a lecture closed to verified vets', async () => {
  renderAt('/courses/17/content');
  fireEvent.change(await who('Lecture one'), { target: { value: 'vet_free' } });
  const dialog = await screen.findByRole('dialog');
  expect(dialog).toHaveTextContent('Use the same setting for the whole course?');
  fireEvent.click(screen.getByRole('button', { name: 'Whole course: Free for verified veterinarians' }));
  await waitFor(() => expect(sent).toContainEqual(['POST', 'courses/17/access', { access_type: 'vet_free' }]));
});

it('changes only the lecture when that is the answer, and nothing when cancelled', async () => {
  renderAt('/courses/17/content');
  fireEvent.change(await who('Lecture one'), { target: { value: 'vet_free' } });
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
  expect(sent).toEqual([]);
  fireEvent.change(await who('Lecture one'), { target: { value: 'vet_free' } });
  fireEvent.click(await screen.findByRole('button', { name: 'This lecture only' }));
  await waitFor(() => expect(sent).toEqual([['PUT', 'courses/17/videos/56/access', { access_type: 'vet_free' }]]));
});

it('keeps a note on a course whose lectures differ, and mends it in one step', async () => {
  course.videos[1].access_type = 'vet_free';
  renderAt('/courses/17/content');
  expect(await screen.findByRole('note')).toHaveTextContent('Lecture one: Free for verified veterinarians');
  fireEvent.click(screen.getByRole('button', { name: 'Make the whole course for verified vets' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Confirm' }));
  await waitFor(() => expect(sent).toContainEqual(['POST', 'courses/17/access', { access_type: 'vet_free' }]));
});

it('opens the first lecture of a paid course as a preview, with no note afterwards', async () => {
  course = { ...course, access_type: 'baytarian', price: 990, videos: [{ ...lecture(1, 'First', 'baytarian'), source: 'vdocipher' }, { ...lecture(2, 'Preview', 'vet_free') }] };
  renderAt('/courses/17/content');
  fireEvent.change(await who('First'), { target: { value: 'vet_free' } });
  expect(await screen.findByRole('dialog')).toHaveTextContent('the rest of the course stays paid');
  fireEvent.click(screen.getByRole('button', { name: 'Open as a free preview' }));
  await waitFor(() => expect(sent).toEqual([['PUT', 'courses/17/videos/1/access', { access_type: 'vet_free' }]]));
  expect(screen.queryByRole('note')).toBeNull();
});

it('asks about the lectures when the course setting itself changes', async () => {
  checked = [{ id: 41, title: 'Intro', access_type: 'free', blocked: null, other_courses: [] }];
  renderAt('/courses/17/edit');
  fireEvent.change(await screen.findByLabelText(/Access type/i), { target: { value: 'vet_free' } });
  fireEvent.click(screen.getByRole('button', { name: /save/i }));
  expect(await screen.findByRole('dialog')).toHaveTextContent('Intro (Free for everyone)');
  expect(sent).toEqual([]);
  fireEvent.click(screen.getByRole('button', { name: 'Make them all: Free for verified veterinarians' }));
  await waitFor(() => expect(sent.map(([method, url]) => `${method} ${url}`)).toEqual(['PATCH courses/17', 'POST courses/17/access']));
});
