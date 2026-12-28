/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it } from 'vitest';
import ExamNotice from './ExamNotice.jsx';
import { I18nProvider } from '../lib/i18n.jsx';

const course = { slug: 'bovine', has_exam: true, has_certificate: true };
const show = (props) => render(
  <MemoryRouter><I18nProvider><ExamNotice course={course} {...props} /></I18nProvider></MemoryRouter>,
);
beforeEach(() => localStorage.setItem('baytara_lang', 'en'));
afterEach(() => { cleanup(); localStorage.clear(); });

it('says what opens the exam and how much is left', () => {
  show({ progress: { enrolled: true, percent: 15, completed: 2, total: 13 } });
  expect(screen.getByText(/Watch every lecture in this course to open the final exam/)).toBeVisible();
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '15');
  expect(screen.getByText('2 of 13 finished (15%)')).toBeVisible();
  expect(screen.getByText('Left: 11')).toBeVisible();
  expect(screen.queryByRole('link')).toBeNull();
});

it('becomes the way in once every lecture is watched', () => {
  show({ progress: { enrolled: true, percent: 100, completed: 13, total: 13 } });
  expect(screen.getByRole('link')).toHaveAttribute('href', '/courses/bovine/exam');
});

it('tells a visitor the exam exists, without a progress bar', () => {
  show({ progress: null });
  expect(screen.getByTestId('exam-notice')).toBeVisible();
  expect(screen.queryByRole('progressbar')).toBeNull();
});

it('is absent when the course has no exam, or access has ended', () => {
  show({ course: { ...course, has_exam: false } });
  show({ progress: { enrolled: true, expired: true, percent: 15, completed: 2, total: 13 } });
  expect(screen.queryByTestId('exam-notice')).toBeNull();
});
