/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import App from '../src/App.jsx';
import { setToken } from '../src/api.js';
import ThumbnailPicker from '../src/components/ThumbnailPicker.jsx';
import { LanguageProvider } from '../src/i18n.jsx';

vi.setConfig({ testTimeout: 15_000 });
const response = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } }));
const made = { poster: '/api/v1/uploads/thumb_1.jpg', poster_tall: '/api/v1/uploads/thumb_1_tall.jpg' };
const photo = () => new File([new Uint8Array(4)], 'p.png', { type: 'image/png' });
let calls; let posterReply; let finish;

beforeEach(() => {
  localStorage.clear(); localStorage.setItem('baytara_admin_language', 'en'); setToken('t');
  calls = []; posterReply = () => response(made, 201); finish = null;
  // The transfer waits until the test lets it go, so there is a "while it uploads".
  vi.stubGlobal('XMLHttpRequest', class {
    open() {} setRequestHeader() {} upload = {};
    send() { finish = () => { this.status = 200; this.responseText = '{"video":{"local_status":"packaging"}}'; this.onload(); }; }
  });
  vi.stubGlobal('fetch', vi.fn((input, options = {}) => {
    const url = String(input); const method = options.method || 'GET';
    if (url.endsWith('/admin/uploads/poster')) return posterReply();
    if (method !== 'GET') calls.push([method, url.replace(/.*\/admin/, ''), JSON.parse(options.body)]);
    if (url.endsWith('/admin/stats')) return response({ payments: {}, baytarian: {}, courses: {}, users: {} });
    if (url.endsWith('/categories')) return response({ categories: [] });
    if (url.includes('/admin/users')) return response({ users: [] });
    if (url.includes('/admin/videos/')) return response({ video: { id: 41, title: 'One', local_status: 'packaging', source: 'local', access_type: 'free', status: 'published', price: 0, poster: '/api/v1/uploads/old.jpg' } });
    if (url.includes('/admin/videos')) return response({ video: { id: 41 } }, 201);
    return response({});
  }));
});
afterEach(() => { cleanup(); setToken(''); vi.unstubAllGlobals(); });

function open(path) {
  window.history.replaceState({}, '', `/admin${path}`);
  render(<BrowserRouter basename="/admin"><LanguageProvider><App /></LanguageProvider></BrowserRouter>);
}

it('saves a picture chosen while the video is still uploading', async () => {
  open('/videos/upload');
  fireEvent.change(await screen.findByLabelText(/Video file/i), { target: { files: [new File([1], 'one.mp4', { type: 'video/mp4' })] } });
  await waitFor(() => expect(finish).toBeTruthy());
  fireEvent.change(screen.getByLabelText('Video thumbnail'), { target: { files: [photo()] } });
  await waitFor(() => expect(calls).toContainEqual(['PATCH', '/videos/41', made]));
  expect(await screen.findByAltText('Current thumbnail')).toHaveAttribute('src', made.poster);
  finish();
});

it('changes the thumbnail of a video that is already there', async () => {
  open('/videos/41');
  await waitFor(() => expect(screen.getByAltText('Current thumbnail')).toHaveAttribute('src', '/api/v1/uploads/old.jpg'));
  fireEvent.change(screen.getByLabelText('Video thumbnail'), { target: { files: [photo()] } });
  await waitFor(() => expect(screen.getByAltText('Current thumbnail')).toHaveAttribute('src', made.poster));
  expect(screen.getByAltText('As it looks in the reels strip')).toHaveAttribute('src', made.poster_tall);
  fireEvent.click(screen.getByRole('button', { name: /^Save$/ }));
  await waitFor(() => expect(calls.find(([method, url]) => method === 'PATCH' && url === '/videos/41')?.[2]).toMatchObject(made));
});

it.each([[413, 'The picture is over the limit (15 MB).'], [415, 'Choose a JPG, PNG or WebP picture.'], [500, 'The picture could not be uploaded. Try again.']])('says why a picture was refused (%s)', async (status, words) => {
  posterReply = () => response({ error: 'x' }, status);
  const changed = vi.fn();
  render(<LanguageProvider><ThumbnailPicker onChange={changed} /></LanguageProvider>);
  fireEvent.change(screen.getByLabelText('Video thumbnail'), { target: { files: [photo()] } });
  expect(await screen.findByRole('alert')).toHaveTextContent(words);
  expect(changed).not.toHaveBeenCalled();
});
