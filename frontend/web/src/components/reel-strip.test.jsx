/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it } from 'vitest';
import ReelStrip from './ReelStrip.jsx';
import VideoCard from './VideoCard.jsx';
import { I18nProvider } from '../lib/i18n.jsx';

const show = (node) => render(<MemoryRouter><I18nProvider>{node}</I18nProvider></MemoryRouter>);
afterEach(() => { cleanup(); localStorage.clear(); });

const video = { id: 7, title: 'موقع بيطرة', duration_minutes: 2, poster: '/wide.jpg', poster_tall: '/tall.jpg', can_play: true };

it('shows a clip upright, and falls back when its picture is gone', () => {
  show(<ReelStrip title="T" subtitle="S" videos={[video]} />);
  const link = screen.getByRole('link', { name: /موقع بيطرة/ });
  expect(link).toHaveAttribute('href', '/videos/7');
  expect(link.querySelector('img')).toHaveAttribute('src', '/tall.jpg');
  fireEvent.error(link.querySelector('img'));
  expect(link.querySelector('img')).toHaveAttribute('src', '/wide.jpg');
  fireEvent.error(link.querySelector('img'));
  expect(link.querySelector('img')).toBeNull();
  expect(screen.getByText('موقع بيطرة')).toBeVisible();
});

it('offers no arrows when everything fits', () => {
  show(<ReelStrip title="T" videos={[video]} />);
  expect(screen.queryByRole('button')).toBeNull();
});

it('names the course a lecture belongs to', () => {
  show(<VideoCard video={{ ...video, title: 'المحاضرة الأولى', course_title: 'خريطة التعامل' }} />);
  expect(screen.getByText('خريطة التعامل')).toBeVisible();
});
