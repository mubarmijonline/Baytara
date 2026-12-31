/* @vitest-environment jsdom */
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import FreeCertificateNotice from '../components/FreeCertificateNotice.jsx';
import { I18nProvider } from '../lib/i18n.jsx';
import Certificate from './Certificate.jsx';

const base = {
  kind: 'achievement', serial: 'BT-1', issued_at: '2026-12-31T12:00:00+00:00', learner_name: 'Mina Mounir',
  names: { ar: 'د. مينا منير', en: 'Dr. Mina Mounir' }, is_doctor: true, course_name: 'Bovine Ultrasonography',
  score_percent: 95, instructor: { ar: 'د. محمد', en: 'Dr. Mohamed' },
  competencies: { en: ['Basics: physics.', 'Pregnancy: early.'], ar: ['أساسيات: فيزياء.', 'الحمل: مبكر.'] },
};
let certificate; let saved; let owner;

beforeEach(() => {
  certificate = base; saved = []; owner = false;
  localStorage.setItem('baytara_lang', 'ar');
  vi.stubGlobal('fetch', vi.fn(async (url, options = {}) => {
    const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
    if (options.method === 'PATCH') { saved.push(JSON.parse(options.body)); return json({ user: {} }); }
    if (String(url).includes('/certificates/BT-1')) return certificate ? json({ certificate, valid: true }) : json({ error: 'not_found' }, 404);
    if (String(url).includes('/certificates')) return json({ certificates: owner ? [{ serial: 'BT-1' }] : [], completion_certificates: [] });
    return json({});
  }));
});
afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals(); });

const show = () => render(
  <MemoryRouter initialEntries={['/certificates/BT-1']}><I18nProvider><Routes><Route path="/certificates/:serial" element={<Certificate />} /></Routes></I18nProvider></MemoryRouter>,
);
const labels = () => [...document.querySelectorAll('dt')].map((dt) => dt.firstChild.textContent);

it('shows an exam certificate in the order the client set', async () => {
  show();
  expect(await screen.findByText('شهادة موثقة وصحيحة')).toBeVisible();
  expect(labels()).toEqual(['اسم الطبيب', 'الدورة التدريبية', 'درجة اجتياز الاختبار النهائي', 'تاريخ الإصدار', 'الرقم المرجعي للشهادة', 'مقدّم الدورة']);
  expect(screen.getByText('95%')).toBeVisible();
  expect(screen.getByText(/واجتياز الاختبار النهائي المعتمد بنجاح/)).toBeVisible();
});

it('replaces the score with the completion when there was no exam', async () => {
  certificate = { ...base, kind: 'certificate', score_percent: null };
  show();
  expect(await screen.findByText('تم إتمام جميع محاضرات الدورة بنجاح (100%)')).toBeVisible();
  expect(labels()[2]).toBe('حالة الإتمام');
  expect(screen.queryByText('درجة اجتياز الاختبار النهائي')).toBeNull();
  expect(screen.getByText(/بعد إتمام الطبيب لمشاهدة كامل محتوى الدورة/)).toBeVisible();
});

it('never calls somebody unverified a doctor', async () => {
  certificate = { ...base, is_doctor: false, names: { ar: 'مينا منير', en: null } };
  show();
  await screen.findByText('مينا منير');
  expect(document.body.textContent).not.toMatch(/الطبيب/);
});

it('opens the competencies in English and turns them to Arabic', async () => {
  show();
  const list = await screen.findByRole('list');
  expect(within(list).getAllByRole('listitem')).toHaveLength(2);
  expect(screen.getByText('Basics')).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'عرض باللغة العربية' }));
  expect(screen.getByText('أساسيات')).toBeVisible();
  expect(screen.queryByText('Basics')).toBeNull();
  expect(screen.getByRole('button', { name: 'Show English' })).toBeVisible();
});

it('leaves the section out when the course has none', async () => {
  certificate = { ...base, competencies: { en: [], ar: [] } };
  show();
  await screen.findByText('95%');
  expect(screen.queryByRole('list')).toBeNull();
});

it('downloads the version being looked at', async () => {
  show();
  const pdf = () => screen.getByRole('link', { name: 'تحميل PDF' }).getAttribute('href');
  await screen.findByText('95%');
  expect(pdf()).toMatch(/\/certificates\/BT-1\/sheet\.pdf\?lang=ar&download=1$/);
  fireEvent.click(screen.getByRole('button', { name: 'النسخة الإنجليزية' }));
  expect(pdf()).toMatch(/lang=en/);
  expect(screen.getByRole('img', { name: 'صورة الشهادة' }).getAttribute('src')).toMatch(/sheet\.jpg\?lang=en/);
});

it('asks only its owner for the missing spelling', async () => {
  certificate = { ...base, names: { ar: null, en: 'Dr. Mina Mounir' } };
  show();
  await screen.findByText('95%');
  expect(screen.queryByLabelText('الاسم بالعربي')).toBeNull();
  cleanup();

  owner = true;
  localStorage.setItem('baytara_token', 'x');
  show();
  const field = await screen.findByLabelText('الاسم بالعربي');
  expect(screen.getByLabelText('الاسم بالإنجليزي')).toHaveValue('Mina Mounir');
  fireEvent.change(field, { target: { value: 'Mina' } });
  fireEvent.click(screen.getByRole('button', { name: 'حفظ الاسم' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('اكتب الاسم بحروف عربية.');
  expect(saved).toEqual([]);
  certificate = base;
  fireEvent.change(field, { target: { value: 'مينا منير' } });
  fireEvent.click(screen.getByRole('button', { name: 'حفظ الاسم' }));
  await waitFor(() => expect(saved).toEqual([{ name_ar: 'مينا منير', name_en: 'Mina Mounir' }]));
  expect(await screen.findByText('تم حفظ الاسم وتحديث الشهادة.')).toBeVisible();
});

it('says a wrong serial was not found', async () => {
  certificate = null;
  show();
  await waitFor(() => expect(screen.queryByText('شهادة موثقة وصحيحة')).toBeNull());
  expect(document.querySelector('dl')).toBeNull();
});

it('tells a free course gives a certificate, how near it is, and leads to it', () => {
  const course = { slug: 'free', has_certificate: true, is_paid: false, has_exam: false };
  const notice = (props) => render(<MemoryRouter><I18nProvider><FreeCertificateNotice course={course} {...props} /></I18nProvider></MemoryRouter>);
  notice({ progress: { free_certificate: { completed: 2, total: 6, percent: 33, serial: null } } });
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '33');
  cleanup();
  notice({ progress: { free_certificate: { completed: 6, total: 6, percent: 100, serial: 'BT-9' } } });
  expect(screen.getByRole('link')).toHaveAttribute('href', '/certificates/BT-9');
  cleanup();
  for (const other of [{ is_paid: true }, { has_certificate: false }, { has_exam: true }]) notice({ course: { ...course, ...other } });
  expect(screen.queryByTestId('free-certificate')).toBeNull();
});
