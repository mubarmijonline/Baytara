import { ArrowLeft, Eye, EyeOff, Gift, Link2, ListVideo, Pencil, Plus, Save, Search, Trash2 } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import {
  ACCESS_TYPES, CATALOG_STATUSES, LEVELS, catalogErrorCodes, localizedCatalogValue, orderedCategories,
  usdPayload,
} from '../catalog.js';
import CourseGrantDialog from '../components/CourseGrantDialog.jsx';
import { confirmDialog } from '../dialog.jsx';
import { useAdminLanguage } from '../i18n.jsx';
import { toast } from '../toast.jsx';
import { askAboutCourse } from '../courseAccess.js';
import { ErrText, Field } from '../ui.jsx';

const COPY = {
  ar: {
    courses: 'الدورات', newCourse: 'دورة جديدة', editCourse: 'تعديل الدورة', search: 'بحث في الدورات',
    allStatuses: 'كل الحالات', title: 'العنوان', instructor: 'المدرّب', category: 'الفئة', access: 'الوصول',
    price: 'السعر', priceEgypt: 'السعر داخل مصر (بالجنيه)', priceAbroad: 'السعر خارج مصر (بالدولار)',
    priceAbroadHint: 'اختياري. لو سبته فاضي، اللي بره مصر هيشوف السعر بالجنيه.', enrolled: 'المسجّلون', actions: 'الإجراءات', noCourses: 'لا توجد دورات.', loading: 'جارٍ التحميل…',
    payLink: 'لينك الدفع', payLinkCopied: 'اتنسخ لينك الدفع — ابعته للطالب على واتساب.',
    payLinkFailed: 'تعذّر النسخ. اللينك:', grant: 'منح وصول مجاني',
    content: 'المحتوى', edit: 'تعديل', publish: 'نشر', unpublish: 'إخفاء', delete: 'حذف',
    cover: 'صورة الدورة', coverHint: 'تظهر في قوائم الدورات وأعلى صفحة الدورة. مقاس 16:9 يعطي أفضل نتيجة.',
    coverRemove: 'إزالة الصورة', coverError: 'تعذّر رفع الصورة.',
    arabicTitle: 'العنوان العربي', englishTitle: 'العنوان الإنجليزي', arabicDescription: 'الوصف العربي',
    englishDescription: 'الوصف الإنجليزي', chooseInstructor: 'اختر المدرّب', chooseCategory: 'اختر الفئة',
    status: 'الحالة', accessType: 'نوع الوصول', accessDays: 'مدة الوصول بالأيام',
    lifetime: 'مدى الحياة', save: 'حفظ الدورة', cancel: 'إلغاء', titleRequired: 'العنوان العربي مطلوب.',
    inactive: 'غير نشط', instructorRequired: 'اختر مدرّباً.', categoryPublished: 'الفئة مطلوبة قبل نشر الدورة.',
    deleteConfirm: 'حذف هذه الدورة؟', loadError: 'تعذّر تحميل بيانات الدورة.',
    level: 'المستوى', certificate: 'شهادة إتمام معتمدة', objectives: 'ماذا ستتعلّم',
    objectivesEn: 'ماذا ستتعلّم (إنجليزي)', objectiveHint: 'سطر لكل نقطة؛ الأسطر الفارغة تُهمل.',
    skillsTitle: 'المهارات الإكلينيكية المكتسبة', skillsIntro: 'بتظهر على الشهادة وفي صفحة التحقق اللي بتفتح من الـ QR. الإنجليزي هو اللي بيظهر الأول.',
    certificateTitle: 'اسم الدورة بالعربي على الشهادة', certificateTitleHint: 'املأه لو عنوان الدورة على الموقع مكتوب بالإنجليزي. لو سبته فاضي، بيتكتب العنوان العربي نفسه.',
    skillsEn: 'المهارات الإكلينيكية المكتسبة - إنجليزي', skillsAr: 'المهارات الإكلينيكية المكتسبة - عربي',
    skillsHint: 'مهارة في كل سطر: العنوان، وبعده نقطتين (:) والشرح. العنوان بيتكتب على الشهادة، والشرح بيظهر في صفحة التحقق.',
    skillsUneven: 'عدد السطور في العربي مختلف عن الإنجليزي. راجعهم لو المفروض يكونوا نفس المهارات.',
  },
  en: {
    courses: 'Courses', newCourse: 'New course', editCourse: 'Edit course', search: 'Search courses',
    allStatuses: 'All statuses', title: 'Title', instructor: 'Instructor', category: 'Category', access: 'Access',
    price: 'Price', priceEgypt: 'Price in Egypt (EGP)', priceAbroad: 'Price outside Egypt (USD)',
    priceAbroadHint: 'Optional. Left blank, buyers abroad see the EGP price.', enrolled: 'Enrolled', actions: 'Actions', noCourses: 'No courses found.', loading: 'Loading…',
    payLink: 'Payment link', payLinkCopied: 'Payment link copied. Send it to the student on WhatsApp.',
    payLinkFailed: 'Could not copy. The link is:', grant: 'Free access',
    content: 'Content', edit: 'Edit', publish: 'Publish', unpublish: 'Unpublish', delete: 'Delete',
    cover: 'Course image', coverHint: 'Shown in course listings and at the top of the course page. 16:9 works best.',
    coverRemove: 'Remove image', coverError: 'Could not upload the image.',
    arabicTitle: 'Arabic title', englishTitle: 'English title', arabicDescription: 'Arabic description',
    englishDescription: 'English description', chooseInstructor: 'Choose instructor', chooseCategory: 'Choose category',
    status: 'Status', accessType: 'Access type', accessDays: 'Access duration in days',
    lifetime: 'Lifetime', save: 'Save course', cancel: 'Cancel', titleRequired: 'Arabic title is required.',
    inactive: 'inactive', instructorRequired: 'Choose an instructor.', categoryPublished: 'Choose a category before publishing.',
    deleteConfirm: 'Delete this course?', loadError: 'Unable to load course details.',
    level: 'Level', certificate: 'Accredited certificate', objectives: 'What you will learn',
    objectivesEn: 'What you will learn (English)', objectiveHint: 'One bullet per line; blank lines are ignored.',
    skillsTitle: 'Acquired Clinical Competencies', skillsIntro: 'Shown on the certificate and on the verification page its QR code opens. English is shown first.',
    certificateTitle: 'Arabic course name on the certificate', certificateTitleHint: 'Fill it in when the course is titled in English on the site. Left blank, the Arabic title itself is used.',
    skillsEn: 'Acquired Clinical Competencies (English)', skillsAr: 'Acquired Clinical Competencies (Arabic)',
    skillsHint: 'One per line: a title, a colon (:), then the explanation. The title is printed on the certificate; the explanation appears on the verification page.',
    skillsUneven: 'Arabic and English have a different number of lines. Check them if they should be the same competencies.',
  },
};

const emptyCourse = {
  title: '', title_en: '', description: '', description_en: '', instructor_id: '', category_id: '',
  access_type: 'general', price: '0', price_usd: '', currency: 'EGP', access_days: '', status: 'draft',
  level: 'beginner', has_certificate: false, objectives: '', objectives_en: '',
  acquired_competencies_en: '', acquired_competencies_ar: '', certificate_title_ar: '',
  image: '',
};

function courseForm(course) {
  if (!course) return emptyCourse;
  return {
    ...emptyCourse,
    title: course.title || '', title_en: course.title_en || '',
    description: course.description || '', description_en: course.description_en || '',
    instructor_id: course.instructor?.id || '', category_id: course.category?.id || '',
    image: course.image || '',
    access_type: course.access_type || 'general', price: String(course.price ?? 0),
    price_usd: course.price_usd ?? '',
    currency: course.currency || 'EGP', access_days: course.access_days ?? '', status: course.status || 'draft',
    level: course.level || 'beginner', has_certificate: !!course.has_certificate,
    // One bullet per line is the cheapest editor that round-trips a list.
    objectives: (course.objectives || []).join('\n'),
    objectives_en: (course.objectives_en || []).join('\n'),
    certificate_title_ar: course.certificate_title_ar || '',
    acquired_competencies_en: (course.acquired_competencies_en || []).join('\n'),
    acquired_competencies_ar: (course.acquired_competencies_ar || []).join('\n'),
  };
}

// Lists are pasted here from a document, usually numbered. The certificate and the page number
// them themselves, so a leading "1." or a bullet is dropped rather than shown twice.
export function skillLines(text) {
  return text.split('\n').map((line) => line.replace(/^\s*(?:[0-9٠-٩]{1,2}\s*[.)-]|[•*-])\s+/, '').trim()).filter(Boolean);
}

function payload(form) {
  return {
    ...form,
    instructor_id: Number(form.instructor_id),
    category_id: form.category_id ? Number(form.category_id) : null,
    price: Number(form.price || 0),
    price_usd: usdPayload(form.price_usd),
    access_days: form.access_days === '' ? null : Number(form.access_days),
    objectives: form.objectives.split('\n'),
    objectives_en: form.objectives_en.split('\n'),
    acquired_competencies_en: skillLines(form.acquired_competencies_en),
    acquired_competencies_ar: skillLines(form.acquired_competencies_ar),
  };
}

function errorMessage(error, language) {
  // A sold course cannot be deleted without destroying enrolment and payment history,
  // so say that plainly and point at the alternative.
  if (error?.data?.error === 'course_in_use') {
    const { enrollments = 0, payments = 0 } = error.data;
    return language === 'en'
      ? `This course cannot be deleted: ${enrollments} enrolment(s) and ${payments} payment(s) reference it. Unpublish it instead to hide it from the site.`
      : `لا يمكن حذف هذه الدورة: مرتبطة بـ ${enrollments} اشتراك و ${payments} معاملة. أخفِها بدلاً من حذفها.`;
  }
  const labels = {
    title_required: language === 'en' ? 'Arabic title is required.' : 'العنوان العربي مطلوب.',
    valid_instructor_required: language === 'en' ? 'Choose a valid instructor.' : 'اختر مدرّباً صحيحاً.',
    category_required: language === 'en' ? 'Choose a category before publishing.' : 'اختر الفئة قبل النشر.',
    invalid_price_usd: language === 'en' ? 'The dollar price must be between 1 and 10000.' : 'السعر بالدولار لازم يكون من 1 لـ 10000.',
    positive_price_required: language === 'en' ? 'Paid access requires a positive price.' : 'الوصول المدفوع يتطلب سعراً أكبر من صفر.',
  };
  return catalogErrorCodes(error).map((code) => labels[code] || code).join(' ');
}

export function CourseEditor({ routeParams = {} }) {
  const { language, t } = useAdminLanguage();
  const c = COPY[language];
  const navigate = useNavigate();
  const courseId = routeParams.courseId;
  const editing = Boolean(courseId);
  const [form, setForm] = useState(emptyCourse);
  const [instructors, setInstructors] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(editing);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const savedAccess = useRef(null);
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));
  const coverRef = useRef(null);

  // The cover is what the course looks like everywhere it is listed: the home row, the
  // catalogue card, the top of its own page. Same upload endpoint as instructor photos.
  async function pickCover(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    try {
      const { url } = await api.uploadImage(file);
      setForm((current) => ({ ...current, image: url }));
    } catch (failure) {
      setError(errorMessage(failure, language) || c.coverError);
    } finally {
      if (coverRef.current) coverRef.current.value = '';
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      api.users({ role: 'instructor', per_page: 100, active: 1 }),
      api.categories(),
      editing ? api.course(courseId) : Promise.resolve(null),
    ]).then(([usersResult, categoryResult, courseResult]) => {
      if (!active) return;
      const nextInstructors = usersResult.users || [];
      // Only active instructors may be picked, but a course already owned by a
      // deactivated one must not render with an empty select.
      const owner = courseResult?.course?.instructor;
      if (owner && !nextInstructors.some((person) => person.id === owner.id)) {
        nextInstructors.push({ ...owner, is_active: false });
      }
      setInstructors(nextInstructors);
      setCategories(orderedCategories(categoryResult.categories || []));
      if (courseResult) { setForm(courseForm(courseResult.course)); savedAccess.current = courseResult.course.access_type; }
      else setForm((current) => ({
        ...current, instructor_id: current.instructor_id || nextInstructors[0]?.id || '',
      }));
    }).catch(() => active && setError(c.loadError)).finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [courseId, editing]);

  async function save(event) {
    event.preventDefault();
    if (!form.title.trim()) { setError(c.titleRequired); return; }
    if (!form.instructor_id) { setError(c.instructorRequired); return; }
    if (form.status === 'published' && !form.category_id) { setError(c.categoryPublished); return; }
    setSaving(true); setError('');
    try {
      if (editing) {
        let scope = 'course';
        if (savedAccess.current && form.access_type !== savedAccess.current) {
          const { lectures = [] } = await api.courseAccessCheck(courseId, form.access_type);
          scope = await askAboutCourse({ lectures, access: form.access_type, t, language });
          if (!scope) return;
        }
        await api.courseUpdate(courseId, payload(form));
        if (scope === 'all') {
          const { left = [] } = await api.courseAccessAlign(courseId, form.access_type);
          toast.success(left.length ? t('access.left').replace('{count}', left.length) : t('access.saved'));
        }
        navigate('/courses');
      } else {
        const result = await api.courseCreate(payload(form));
        navigate(`/courses/${result.course.id}/content`);
      }
    } catch (apiError) { setError(errorMessage(apiError, language)); }
    finally { setSaving(false); }
  }

  if (loading) return <div className="empty">{c.loading}</div>;
  return <section className="catalog-editor">
    <Link className="back-link" to="/courses"><ArrowLeft size={16} /> {t('common.back')}</Link>
    <div className="catalog-page-header"><div><h2>{editing ? c.editCourse : c.newCourse}</h2></div></div>
    <form onSubmit={save}>
      <section className="catalog-panel">
        <div className="catalog-form-grid two-columns">
          <Field label={c.arabicTitle}><input value={form.title} onChange={set('title')} /></Field>
          <Field label={c.englishTitle}><input dir="ltr" value={form.title_en} onChange={set('title_en')} /></Field>
          <Field label={c.arabicDescription}><textarea value={form.description} onChange={set('description')} /></Field>
          <Field label={c.englishDescription}><textarea dir="ltr" value={form.description_en} onChange={set('description_en')} /></Field>
          <Field label={c.cover} hint={c.coverHint}>
            <input ref={coverRef} type="file" accept="image/jpeg,image/png,image/webp" onChange={pickCover} />
          </Field>
          {form.image && (
            <div className="course-cover-preview">
              <img src={form.image} alt="" />
              <button type="button" className="btn btn-text btn-sm" onClick={() => setForm((current) => ({ ...current, image: '' }))}>
                {c.coverRemove}
              </button>
            </div>
          )}
        </div>
      </section>
      <section className="catalog-panel">
        <div className="catalog-form-grid">
          <Field label={c.instructor}><select value={form.instructor_id} onChange={set('instructor_id')}><option value="">{c.chooseInstructor}</option>{instructors.map((instructor) => <option key={instructor.id} value={instructor.id}>{instructor.name}{instructor.is_active === false ? ` (${c.inactive})` : ''}</option>)}</select></Field>
          <Field label={c.category}><select value={form.category_id} onChange={set('category_id')}><option value="">{c.chooseCategory}</option>{categories.map((category) => <option key={category.id} value={category.id}>{localizedCatalogValue(category, 'name', language)}</option>)}</select></Field>
          <Field label={c.accessType}><select value={form.access_type} onChange={set('access_type')}>{ACCESS_TYPES.map((access) => <option key={access} value={access}>{t(`catalog.access.${access}`)}</option>)}</select></Field>
          <Field label={c.status}><select value={form.status} onChange={set('status')}>{CATALOG_STATUSES.map((status) => <option key={status} value={status}>{t(`catalog.status.${status}`)}</option>)}</select></Field>
          <Field label={c.priceEgypt}><input type="number" min="0" value={form.price} disabled={!['baytarian', 'general'].includes(form.access_type)} onChange={set('price')} /></Field>
          <Field label={c.priceAbroad} hint={c.priceAbroadHint}><input type="number" min="1" step="0.01" data-testid="price-usd" value={form.price_usd} disabled={!['baytarian', 'general'].includes(form.access_type)} onChange={set('price_usd')} /></Field>
          <Field label={c.accessDays}><input type="number" min="1" placeholder={c.lifetime} value={form.access_days} onChange={set('access_days')} /></Field>
          <Field label={c.level}><select value={form.level} onChange={set('level')}>{LEVELS.map((level) => <option key={level} value={level}>{t(`level.${level}`)}</option>)}</select></Field>
          <Field label={c.certificate}>
            <input type="checkbox" checked={form.has_certificate}
              onChange={(event) => setForm((current) => ({ ...current, has_certificate: event.target.checked }))} />
          </Field>
        </div>
      </section>
      <section className="catalog-panel">
        <div className="catalog-form-grid two-columns">
          <Field label={c.objectives} hint={c.objectiveHint}><textarea rows="6" value={form.objectives} onChange={set('objectives')} /></Field>
          <Field label={c.objectivesEn} hint={c.objectiveHint}><textarea rows="6" dir="ltr" value={form.objectives_en} onChange={set('objectives_en')} /></Field>
        </div>
      </section>
      <section className="catalog-panel">
        <h3 style={{ margin: '0 0 4px' }}>{c.skillsTitle}</h3>
        <p className="field-hint" style={{ margin: '0 0 14px' }}>{c.skillsIntro}</p>
        <Field label={c.certificateTitle} hint={c.certificateTitleHint}><input dir="rtl" maxLength={200} data-testid="certificate-title" value={form.certificate_title_ar} onChange={set('certificate_title_ar')} /></Field>
        <div className="catalog-form-grid two-columns">
          <Field label={c.skillsEn} hint={c.skillsHint}><textarea rows="9" dir="ltr" data-testid="skills-en" value={form.acquired_competencies_en} onChange={set('acquired_competencies_en')} /></Field>
          <Field label={c.skillsAr} hint={c.skillsHint}><textarea rows="9" dir="rtl" data-testid="skills-ar" value={form.acquired_competencies_ar} onChange={set('acquired_competencies_ar')} /></Field>
        </div>
        {skillLines(form.acquired_competencies_en).length > 0 && skillLines(form.acquired_competencies_ar).length > 0
          && skillLines(form.acquired_competencies_en).length !== skillLines(form.acquired_competencies_ar).length
          && <p role="status" style={{ margin: '10px 0 0' }}>{c.skillsUneven}</p>}
      </section>
      <ErrText>{error}</ErrText>
      <div className="catalog-form-actions">
        <button className="btn btn-filled" type="submit" disabled={saving}><Save size={16} /> {c.save}</button>
        <Link className="btn btn-text" to="/courses">{c.cancel}</Link>
      </div>
    </form>
  </section>;
}

function CourseList({ initialStatus = '' }) {
  const { language, t } = useAdminLanguage();
  const c = COPY[language];
  const [rows, setRows] = useState(null);
  // Seeded from the URL so a dashboard tile lands on the rows it counted.
  const [status, setStatus] = useState(() => initialStatus || '');
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [granting, setGranting] = useState(null);
  const visibleRows = useMemo(() => rows || [], [rows]);

  async function load() {
    setError('');
    try { setRows((await api.courses({ status, q: query })).courses || []); }
    catch { setError(language === 'en' ? 'Unable to load courses.' : 'تعذّر تحميل الدورات.'); }
  }
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [status]);

  async function togglePublish(course) {
    try { await api.courseUpdate(course.id, { status: course.status === 'published' ? 'unpublished' : 'published' }); await load(); }
    catch (error) { toast.error(errorMessage(error, language)); }
  }
  async function copyPayLink(course) {
    const url = `${window.location.origin}/buy/${course.slug}?go=1`;
    try {
      await navigator.clipboard.writeText(url);
      toast.success(c.payLinkCopied);
    } catch {
      // No clipboard permission, or an insecure origin. Showing the link is still useful:
      // it can be selected out of the toast by hand.
      toast.error(`${c.payLinkFailed} ${url}`);
    }
  }

  async function remove(course) {
    if (!await confirmDialog(c.deleteConfirm)) return;
    try { await api.courseDelete(course.id); await load(); }
    catch (error) { toast.error(errorMessage(error, language)); }
  }

  return <section>
    <div className="catalog-page-header"><h2>{c.courses}</h2><Link className="btn btn-filled" to="/courses/new"><Plus size={16} /> {c.newCourse}</Link></div>
    <div className="toolbar">
      <select aria-label={c.allStatuses} value={status} onChange={(event) => setStatus(event.target.value)}><option value="">{c.allStatuses}</option>{CATALOG_STATUSES.map((item) => <option key={item} value={item}>{t(`catalog.status.${item}`)}</option>)}</select>
      <input type="search" aria-label={c.search} placeholder={c.search} value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && load()} />
      <button className="btn btn-tonal btn-sm" type="button" onClick={load}><Search size={15} /> {t('common.search')}</button>
    </div>
    <ErrText>{error}</ErrText>
    {!rows ? <div className="empty">{c.loading}</div> : <div className="table-scroll"><table className="table"><thead><tr><th>{c.title}</th><th>{c.category}</th><th>{c.access}</th><th>{c.price}</th><th>{c.instructor}</th><th>{c.enrolled}</th><th>{c.actions}</th></tr></thead><tbody>
      {visibleRows.map((course) => <tr key={course.id}>
        <td><strong>{localizedCatalogValue(course, 'title', language)}</strong><br /><span className={`chip chip-${course.status}`}>{t(`catalog.status.${course.status}`)}</span></td>
        <td>{localizedCatalogValue(course.category, 'name', language) || '—'}</td>
        <td>{t(`catalog.access.${course.access_type}`)}</td>
        <td>{course.is_paid ? <>{course.price} {course.currency}{course.price_usd ? <><br /><span dir="ltr">${course.price_usd}</span></> : null}</> : '—'}</td>
        <td>{course.instructor?.name || '—'}</td><td>{course.enrolled_count ?? 0}</td>
        <td className="actions">
          {/* The direct payment link, for WhatsApp. `?go=1` sends the student straight to
              the gateway instead of to a page with another button on it.

              Only for a paid, published course: a free one has nothing to pay for, and a
              draft's link would 404 in front of a student. It is built from the current
              origin rather than a written-out domain so a staging admin hands out staging
              links. */}
          {course.is_paid && course.status === 'published' && (
            <button className="btn btn-tonal btn-sm" type="button" onClick={() => copyPayLink(course)}>
              <Link2 size={14} /> {c.payLink}
            </button>
          )}
          {/* Free seats for reviewers and influencers. Paid courses only: a free course is
              watched without any enrolment, so there is nothing to grant. */}
          {course.is_paid && (
            <button className="btn btn-tonal btn-sm" type="button" onClick={() => setGranting(course)}>
              <Gift size={14} /> {c.grant}
            </button>
          )}
          <Link className="btn btn-tonal btn-sm" to={`/courses/${course.id}/content`}><ListVideo size={14} /> {c.content}</Link>
          <Link className="btn btn-tonal btn-sm" to={`/courses/${course.id}/edit`}><Pencil size={14} /> {c.edit}</Link>
          <button className="btn btn-tonal btn-sm" type="button" onClick={() => togglePublish(course)}>{course.status === 'published' ? <EyeOff size={14} /> : <Eye size={14} />} {course.status === 'published' ? c.unpublish : c.publish}</button>
          <button className="btn btn-error btn-sm" type="button" onClick={() => remove(course)}><Trash2 size={14} /> {c.delete}</button>
        </td>
      </tr>)}
      {!visibleRows.length && <tr><td colSpan="7" className="empty">{c.noCourses}</td></tr>}
    </tbody></table></div>}
    {granting && <CourseGrantDialog course={granting} onClose={() => setGranting(null)} onDone={load} />}
  </section>;
}

export default function Courses({ routeParams = {}, searchParams }) {
  const location = useLocation();
  if (location.pathname.endsWith('/new') || location.pathname.endsWith('/edit')) {
    return <CourseEditor routeParams={routeParams} />;
  }
  return <CourseList initialStatus={searchParams?.get('status') || ''} />;
}
