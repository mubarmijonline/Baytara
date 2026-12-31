/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { auth, webapi } from '../lib/api.js';
import { I18nProvider } from '../lib/i18n.jsx';
import Exam from './Exam.jsx';

const question = (id) => ({ id, text: `Question ${id}`, options: [{ id: id * 10, text: `Right ${id}` }, { id: id * 10 + 1, text: `Wrong ${id}` }] });
const paper = (over) => ({
  exam: {
    id: 1, pass_percent: 70, question_count: 2, eligible: true, course_percent: 100, passed: false,
    time_limit_minutes: null, paper_token: 'paper-1', questions: [question(1), question(2)], ...over,
  },
});

beforeEach(() => {
  localStorage.setItem('baytara_token', 'viewer-token');
  vi.spyOn(webapi, 'course').mockResolvedValue({ course: { id: 13, title: 'Cattle' } });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); localStorage.clear(); });

function open() {
  render(
    <MemoryRouter initialEntries={['/courses/cattle/exam']}><I18nProvider><Routes>
      <Route path="/courses/:slug/exam" element={<Exam />} />
      <Route path="/auth" element={<p>sign in page</p>} />
    </Routes></I18nProvider></MemoryRouter>,
  );
}

it('shows the questions once the paper has loaded', async () => {
  vi.spyOn(auth, 'exam').mockResolvedValue(paper());
  open();
  expect(await screen.findByText('Question 1')).toBeVisible();
  expect(screen.getByLabelText('Right 2')).toBeVisible();
});

it('warns once about unanswered questions, then submits the paper it was given', async () => {
  vi.spyOn(auth, 'exam').mockResolvedValue(paper());
  const send = vi.spyOn(auth, 'examSubmit').mockResolvedValue({
    attempt: { passed: true, score_percent: 100, correct_count: 2, question_count: 2 }, pass_percent: 70,
    certificate: { serial: 'BT-1' },
  });
  open();
  fireEvent.click(await screen.findByLabelText('Right 1'));
  const buttons = () => screen.getAllByRole('button');
  fireEvent.click(buttons().at(-1));
  expect(await screen.findByRole('alert')).toBeVisible();
  expect(send).not.toHaveBeenCalled();
  fireEvent.click(buttons().at(-1));
  await waitFor(() => expect(send).toHaveBeenCalledWith('cattle', { 1: 10 }, 'paper-1'));
  expect(await screen.findByText('100%')).toBeVisible();
});

it('counts down when the exam has a time limit', async () => {
  vi.spyOn(auth, 'exam').mockResolvedValue(paper({ time_limit_minutes: 5 }));
  open();
  expect(await screen.findByText(/05:00|04:59/)).toBeVisible();
});

it('says how far along an unfinished course is', async () => {
  vi.spyOn(auth, 'exam').mockResolvedValue(paper({ eligible: false, course_percent: 60, questions: undefined, paper_token: undefined }));
  open();
  expect(await screen.findByText(/60%/)).toBeVisible();
});

it('sends a signed-out visitor to sign in', async () => {
  localStorage.clear();
  vi.spyOn(auth, 'exam').mockRejectedValue(new Error('no'));
  open();
  expect(await screen.findByText('sign in page')).toBeVisible();
});

it('hands the paper in once when the time runs out, even if the server refuses it', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    vi.spyOn(auth, 'exam').mockResolvedValue(paper({ time_limit_minutes: 1 }));
    const send = vi.spyOn(auth, 'examSubmit').mockRejectedValue(Object.assign(new Error('403'), { data: { error: 'exam_time_expired' } }));
    open();
    await screen.findByText('Question 1');
    await act(async () => { await vi.advanceTimersByTimeAsync(65000); });
    expect(send).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('alert')).not.toHaveTextContent('exam.err.');
  } finally { vi.useRealTimers(); }
});
