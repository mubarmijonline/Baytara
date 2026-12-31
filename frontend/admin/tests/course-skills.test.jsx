/* @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { LanguageProvider } from '../src/i18n.jsx';
import { api } from '../src/api.js';
import { CourseEditor, skillLines } from '../src/pages/Courses.jsx';

vi.mock('../src/api.js', () => ({
  api: { users: vi.fn(), categories: vi.fn(), course: vi.fn(), courseUpdate: vi.fn(), courseCreate: vi.fn() },
}));
afterEach(() => { cleanup(); vi.clearAllMocks(); });

it('drops the numbers and bullets a pasted list brings with it', () => {
  expect(skillLines('1. Basics: physics.\n\n2) Exams: more\n٣- أمراض: كذا\n• Point\n7-step framework: kept')).toEqual([
    'Basics: physics.', 'Exams: more', 'أمراض: كذا', 'Point', '7-step framework: kept']);
});

it('loads, warns about uneven lists, and saves both', async () => {
  api.users.mockResolvedValue({ users: [{ id: 4, name: 'Dr', is_active: true }] });
  api.categories.mockResolvedValue({ categories: [{ id: 2, name: 'C' }] });
  api.course.mockResolvedValue({ course: {
    id: 13, title: 'T', instructor: { id: 4, name: 'Dr' }, category: { id: 2 }, status: 'published', access_type: 'free',
    certificate_title_ar: 'سونار الأبقار', acquired_competencies_en: ['A: a'], acquired_competencies_ar: ['أ: أ'] } });
  api.courseUpdate.mockResolvedValue({});
  render(<MemoryRouter><LanguageProvider><CourseEditor routeParams={{ courseId: '13' }} /></LanguageProvider></MemoryRouter>);
  const en = await screen.findByTestId('skills-en');
  expect(en.value).toBe('A: a');
  expect(screen.getByTestId('skills-ar').value).toBe('أ: أ');
  expect(screen.getByTestId('certificate-title').value).toBe('سونار الأبقار');
  expect(screen.queryByRole('status')).toBeNull();
  fireEvent.change(en, { target: { value: '1. A: a\n2. B: b' } });
  expect(screen.getByRole('status')).toBeTruthy();
  fireEvent.submit(en.closest('form'));
  await waitFor(() => expect(api.courseUpdate).toHaveBeenCalled());
  expect(api.courseUpdate.mock.calls[0][1]).toMatchObject({
    certificate_title_ar: 'سونار الأبقار', acquired_competencies_en: ['A: a', 'B: b'], acquired_competencies_ar: ['أ: أ'] });
});
