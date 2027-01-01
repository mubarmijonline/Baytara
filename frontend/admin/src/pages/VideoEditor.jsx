import { ArrowLeft, Eye, FolderInput, Save, Trash2, Upload } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { confirmDialog } from '../dialog.jsx';
import { toast } from '../toast.jsx';
import { askAboutLecture } from '../courseAccess.js';
import { ACCESS_TYPES, localizedCatalogValue, providerReady, usdPayload } from '../catalog.js';
import VideoFolderTree from '../components/VideoFolderTree.jsx';
import ThumbnailPicker from '../components/ThumbnailPicker.jsx';
import VideoSection, { LECTURES } from '../components/VideoSection.jsx';
import { Field, ErrText, catalogErrorText } from '../ui.jsx';
import { uploadForm } from '../vdocipher-upload.js';
import { useAdminLanguage } from '../i18n.jsx';

const emptyForm = {
  title: '', title_en: '', description: '', description_en: '', duration_minutes: '', category_id: '', instructor_id: '',
  // Free by default: a paid default sent every video nobody changed to VdoCipher (client, 2026-12-21).
  price: '0', price_usd: '', currency: 'EGP', access_days: '', access_type: 'free', status: 'draft', course_ids: [],
  is_protected: false, poster: '', poster_tall: null,
};

function payload(form, includeCourses = false) {
  const { course_ids, ...metadata } = form;
  return {
    ...metadata,
    ...(includeCourses ? { course_ids } : {}),
    category_id: form.category_id ? Number(form.category_id) : null,
    instructor_id: form.instructor_id ? Number(form.instructor_id) : null,
    price: Number(form.price || 0),
    price_usd: usdPayload(form.price_usd),
    access_days: form.access_days === '' ? null : Number(form.access_days),
    duration_minutes: form.duration_minutes === '' ? null : Number(form.duration_minutes),
  };
}

function payloadWithProvider(form, provider, includeCourses = false) {
  const catalogPayload = payload(form, includeCourses);
  // A picture kept on our server was chosen, or cut from the video itself; the host's only
  // fills an empty place.
  const ours = (form.poster || '').startsWith('/api/v1/uploads/');
  const poster = ours ? form.poster : provider?.poster || form.poster || '';
  return {
    ...catalogPayload,
    sync_provider_metadata: true,
    poster,
    poster_tall: ours ? form.poster_tall || null : null,
    duration_minutes: form.duration_minutes === '' && provider?.duration_seconds
      ? Math.max(1, Math.round(provider.duration_seconds / 60))
      : catalogPayload.duration_minutes,
  };
}

function previewUrl(preview) {
  return `https://player.vdocipher.com/v2/?otp=${encodeURIComponent(preview.otp)}&playbackInfo=${encodeURIComponent(preview.playbackInfo)}`;
}

function FormSection({ title, children }) {
  return <fieldset className="video-form-section"><legend>{title}</legend>{children}</fieldset>;
}

function CoursePicker({ form, setForm, courses, dropped, language, t }) {
  const [query, setQuery] = useState('');
  const toggle = (id) => setForm({ ...form, course_ids: form.course_ids.includes(id) ? form.course_ids.filter((value) => value !== id) : [...form.course_ids, id] });
  const needle = query.trim().toLowerCase();
  // Only the video's own instructor's courses. The server refuses any other pairing
  // (course_instructor_mismatch), and a picker that offers a choice the save will
  // reject is worse than one that offers nothing.
  const owned = courses.filter((course) => Number(course.instructor?.id ?? course.instructor_id) === Number(form.instructor_id));
  const shown = needle
    ? owned.filter((course) => localizedCatalogValue(course, 'title', language).toLowerCase().includes(needle))
    : owned;

  // Nothing is selectable until an instructor is chosen: a video can only join a
  // course its own instructor owns, so without one there is no list to draw.
  if (!form.instructor_id) return <p className="video-picker-note">{t('video.pickInstructorFirst')}</p>;
  if (!owned.length) return <p className="video-picker-warning">{t('video.coursePickerNoneForInstructor')}</p>;

  return <>
    {dropped > 0 && <p className="video-picker-warning">{t('video.coursesDropped', { n: dropped })}</p>}
    <p className="video-picker-note">{t('video.coursePickerSameInstructor')}</p>
    <div className="video-picker-head">
      <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t('video.searchCourses')} />
      <span className="chip">{t('video.coursesSelected', { n: form.course_ids.length })}</span>
    </div>
    <div className="course-picker">
      {shown.map((course) => (
        <label key={course.id}>
          <input type="checkbox" checked={form.course_ids.includes(course.id)} onChange={() => toggle(course.id)} />
          {localizedCatalogValue(course, 'title', language)}
        </label>
      ))}
      {!courses.length && <span>{t('video.noInstructorCourses')}</span>}
      {!!courses.length && !shown.length && <span>{t('video.noCourses')}</span>}
    </div>
  </>;
}

// A video uploaded in VdoCipher's own dashboard, linked by pasting its ID instead of
// uploading a file here. It opens the screen the library already uses for a VdoCipher
// video that has no Baytara record yet, where it is imported with its title and poster.
function LinkExisting({ t, onOpen }) {
  const [id, setId] = useState('');
  const open = (event) => {
    event.preventDefault();
    if (id.trim()) onOpen(id.trim());
  };
  return <form className="video-link-existing" onSubmit={open}>
    <strong>{t('video.linkExisting')}</strong>
    <p>{t('video.linkExistingHint')}</p>
    <div className="course-add-link">
      <Field label={t('video.linkExistingId')}><input dir="ltr" value={id} placeholder="1234567890abcdef" onChange={(event) => setId(event.target.value)} /></Field>
      <button className="btn btn-tonal" type="submit" disabled={!id.trim()}>{t('video.linkExistingOpen')}</button>
    </div>
  </form>;
}

function CatalogFields({ form, setForm, categories, instructors, courses, dropped, language, t, uploadLocal, removeLocal, uploading }) {
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  // paid videos always enforce the macOS Safari rule; free ones are opt-in
  const paidTier = form.access_type === 'baytarian' || form.access_type === 'general';
  return <>
    <FormSection title={t('video.sectionIdentity')}>
      <div className="video-form-columns"><Field label={t('video.titleArabic')}><input value={form.title} onChange={set('title')} /></Field><Field label={t('video.titleEnglish')}><input dir="ltr" value={form.title_en} onChange={set('title_en')} /></Field></div>
      <div className="video-form-columns"><Field label={t('video.descriptionArabic')}><textarea value={form.description} onChange={set('description')} /></Field><Field label={t('video.descriptionEnglish')}><textarea dir="ltr" value={form.description_en} onChange={set('description_en')} /></Field></div>
      <div className="video-form-columns"><VideoSection form={form} setForm={setForm} categories={categories} language={language} t={t} /><Field label={t('video.duration')}><input type="number" min="0" value={form.duration_minutes} onChange={set('duration_minutes')} /></Field></div>
      <Field label={t('thumb.label')} hint={t('thumb.hint')}>
        <ThumbnailPicker poster={form.poster} tall={form.poster_tall} removable={!form.id}
          onChange={(picture) => setForm((current) => ({ ...current, ...picture }))} />
      </Field>
    </FormSection>

    <FormSection title={t('video.sectionOwnership')}>
      <Field label={t('video.instructor')}>
        <select value={form.instructor_id} onChange={set('instructor_id')}>
          <option value="">{t('video.chooseInstructor')}</option>
          {instructors.map((person) => (
            <option value={person.id} key={person.id}>
              {person.name}{person.is_active === false ? ` (${t('video.inactiveInstructor')})` : ''}
            </option>
          ))}
        </select>
        <span className="video-field-hint">{t('video.instructorHint')}</span>
      </Field>
      <Field label={t('video.assignCourses')}>
        <CoursePicker form={form} setForm={setForm} courses={courses} dropped={dropped} language={language} t={t} />
      </Field>
    </FormSection>

    <FormSection title={t('video.sectionAccess')}>
      <div className="video-form-columns"><Field label={t('catalog.accessType')}><select value={form.access_type} onChange={set('access_type')}>{ACCESS_TYPES.map((access) => <option value={access} key={access}>{t(`catalog.access.${access}`)}</option>)}</select></Field><Field label={t('catalog.status')}><select value={form.status} onChange={set('status')}>{['draft', 'published', 'unpublished'].map((status) => <option value={status} key={status}>{t(`catalog.status.${status}`)}</option>)}</select></Field></div>
      <div className="video-form-columns"><Field label={t('catalog.priceEgypt')}><input type="number" min="0" value={form.price} onChange={set('price')} /></Field><Field label={t('catalog.priceAbroad')} hint={t('catalog.priceAbroadHint')}><input type="number" min="1" step="0.01" data-testid="price-usd" value={form.price_usd} onChange={set('price_usd')} /></Field><Field label={t('catalog.accessDays')}><input type="number" min="1" value={form.access_days} onChange={set('access_days')} /></Field></div>
      {form.id && (
        // Where this video plays from, said outright (client, 2026-12-21: videos were ending
        // up on VdoCipher, on this server, or both, without the page saying which).
        <p className="video-field-hint" data-testid="video-where-now" style={{ margin: '0 0 10px', fontWeight: 700 }}>
          {t('video.whereNow')}: {form.source === 'local' ? t('video.whereLocal') : form.vdocipher_video_id ? t('video.whereVdo') : '—'}
        </p>
      )}
      {!paidTier && <Field label={t('video.selfHosted')}>
        <div className="video-selfhost">
          <div style={{ fontSize: 12, color: 'var(--muted, #6b6b80)', marginBottom: 6 }}>{t('video.selfHostedHint')}</div>
          <input type="file" accept="video/mp4,video/quicktime,video/x-matroska,video/webm"
                 disabled={!form.id || uploading}
                 onChange={(event) => event.target.files?.[0] && uploadLocal(event.target.files[0])} />
          {!form.id && <div style={{ fontSize: 12, color: 'var(--muted, #6b6b80)' }}>{t('video.selfHostedSaveFirst')}</div>}
          {uploading > 0 && <div style={{ fontSize: 12 }}>{t('video.uploading')} {uploading}%</div>}
          {form.source === 'local' && (
            <div style={{ fontSize: 12, marginTop: 4 }}>
              {t('video.selfHostedStatus')}: <b>{form.local_status || '—'}</b>
              {form.local_status === 'ready' && ' ✅'}
              {form.local_error && <span style={{ color: '#b3261e' }}> — {form.local_error}</span>}
              <button type="button" className="btn btn-text btn-sm" onClick={removeLocal}>{t('video.selfHostedRemove')}</button>
            </div>
          )}
        </div>
      </Field>}
      <Field label={t('video.captureProtection')}>
        <label className="video-protection-toggle" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <input
            type="checkbox"
            checked={paidTier || !!form.is_protected}
            disabled={paidTier}
            onChange={(event) => setForm({ ...form, is_protected: event.target.checked })}
          />
          <span>{paidTier ? t('video.captureProtectionPaid') : t('video.captureProtectionHint')}</span>
        </label>
      </Field>
    </FormSection>
  </>;
}

export default function VideoEditor({ routeParams, searchParams, setSearchParams }) {
  const { language, t } = useAdminLanguage();
  const navigate = useNavigate();
  const videoId = routeParams.videoId;
  const creating = !videoId;
  const addingLecture = creating && searchParams.get('section') === 'lectures';
  const [form, setForm] = useState(() => {
    const courseId = Number(searchParams.get('course'));
    return {
      ...emptyForm,
      // The library's "add a free lecture" button: already in the lectures section, and
      // published, so it shows on the site as soon as the upload finishes processing.
      ...(addingLecture ? { access_type: LECTURES, status: 'published' } : {}),
      course_ids: Number.isInteger(courseId) && courseId > 0 ? [courseId] : [],
    };
  });
  const [categories, setCategories] = useState([]);
  const [instructors, setInstructors] = useState([]);
  const [courses, setCourses] = useState([]);
  // What the server has, to know whether a save changes who may watch.
  const saved = useRef(null);
  const [dropped, setDropped] = useState(0);
  const [provider, setProvider] = useState(null);
  const [providerOnly, setProviderOnly] = useState(false);
  const [providerTitle, setProviderTitle] = useState('');
  const [providerDescription, setProviderDescription] = useState('');
  const [file, setFile] = useState(null);
  const [phase, setPhase] = useState('idle');
  const [progress, setProgress] = useState(0);
  const [recovery, setRecovery] = useState(null);
  const [localError, setLocalError] = useState('');
  const [providerError, setProviderError] = useState('');
  const [uploading, setUploading] = useState(0);
  // Where a new video's file goes. Asked, never inferred: the page used to send every new
  // video to VdoCipher while the upload page sent every one to this server, and nothing said
  // which (client, 2026-12-21). Paid videos can only go to VdoCipher (no DRM here).
  const [destination, setDestination] = useState('local');
  const paidTier = form.access_type === 'baytarian' || form.access_type === 'general';
  const where = paidTier ? 'vdocipher' : destination;

  // Upload a file to our own server; the backend packages it as encrypted HLS in the
  // background, so poll until local_status settles.
  const uploadLocal = async (file) => {
    if (!videoId) return;
    setUploading(1);
    setLocalError('');
    try {
      const res = await api.videoUpload(videoId, file, setUploading);
      setForm((current) => ({ ...current, source: 'local', local_status: res?.video?.local_status || 'packaging' }));
      const poll = setInterval(async () => {
        try {
          const fresh = await api.video(videoId);
          const video = fresh.video || fresh;
          setForm((current) => ({ ...current, source: video.source, local_status: video.local_status, local_error: video.local_error }));
          if (video.local_status === 'ready' || video.local_status === 'failed') clearInterval(poll);
        } catch { clearInterval(poll); }
      }, 4000);
    } catch (error) {
      setLocalError(error.message);
    } finally {
      setUploading(0);
    }
  };

  const removeLocal = async () => {
    try {
      const res = await api.videoUploadDelete(videoId);
      setForm((current) => ({ ...current, source: res?.video?.source || 'vdocipher', local_status: null, local_error: null }));
    } catch (error) { setLocalError(error.message); }
  };

  const [providerDetail, setProviderDetail] = useState('');
  const [preview, setPreview] = useState(null);

  const providerId = form.vdocipher_video_id || provider?.id || '';
  const folderId = searchParams.get('folder') || 'root';
  const busy = phase !== 'idle';
  const canPreview = useMemo(() => providerReady(provider), [provider]);

  const selectFolder = (id) => {
    const next = new URLSearchParams(searchParams);
    if (id === 'root') next.delete('folder');
    else next.set('folder', id);
    setSearchParams(next);
  };

  useEffect(() => {
    api.categories().then((result) => setCategories(result.categories || [])).catch(() => setCategories([]));
  }, []);

  // Only instructors who can still be given work, plus whoever this video already
  // points at, so editing a deactivated instructor's video does not blank the select.
  useEffect(() => {
    const include = Number(form.instructor_id) || 0;
    api.users({ role: 'instructor', per_page: 100, active: 1, ...(include ? { include } : {}) })
      .then((result) => setInstructors(result.users || []))
      .catch(() => setInstructors([]));
  }, [form.instructor_id]);

  // A video may only join its own instructor's courses, so the picker follows the
  // instructor. Anything already ticked that the new instructor does not own is
  // dropped here rather than being refused by the server on save.
  useEffect(() => {
    const instructorId = Number(form.instructor_id) || 0;
    if (!instructorId) { setCourses([]); setDropped(0); return undefined; }
    let alive = true;
    const before = form.course_ids;
    api.courses({ per_page: 100, instructor_id: instructorId })
      .then((result) => {
        if (!alive) return;
        const list = result.courses || [];
        const allowed = new Set(list.map((course) => course.id));
        setCourses(list);
        setDropped(before.filter((id) => !allowed.has(id)).length);
        setForm((current) => ({ ...current, course_ids: current.course_ids.filter((id) => allowed.has(id)) }));
      })
      // A failed load must not look like "this instructor owns nothing", which would
      // silently unassign every course the video already had.
      .catch(() => alive && setLocalError(t('common.loadError')));
    return () => { alive = false; };
  }, [form.instructor_id]);
  useEffect(() => {
    if (!videoId) return;
    let active = true;
    const set = (fn) => active && fn();
    const loadProvider = async (id, catalogVideo) => {
      try {
        const result = await api.vdocipherVideo(id);
        const video = result.video || result;
        set(() => { setProvider(video); setProviderTitle(video.title || ''); setProviderDescription(video.description || ''); });
        const metadata = {};
        if (!catalogVideo.poster && video.poster) metadata.poster = video.poster;
        if (!catalogVideo.duration_minutes && video.duration_seconds) metadata.duration_minutes = Math.max(1, Math.round(video.duration_seconds / 60));
        if (Object.keys(metadata).length) {
          // Silent: this is a repair nobody asked for, and the data-changed event remounts
          // the page. That threw away whatever the admin had started typing, and whenever
          // the next load still lacked the poster it went round again, for good.
          await api.videoUpdate(videoId, metadata, { silent: true });
          // Keep the form in step, so a later Save does not send the old empty values back.
          set(() => setForm((current) => ({
            ...current,
            ...(metadata.poster ? { poster: metadata.poster } : {}),
            ...(metadata.duration_minutes && (current.duration_minutes === '' || current.duration_minutes == null)
              ? { duration_minutes: metadata.duration_minutes } : {}),
          })));
        }
      } catch (error) { set(() => setProviderError(error.message)); }
    };
    (async () => {
      try {
        const result = await api.video(videoId);
        const video = result.video;
        set(() => { saved.current = { access_type: video.access_type, course_ids: (video.courses || []).map((course) => course.id) }; });
        set(() => setForm({ ...emptyForm, ...video, category_id: video.category?.id || '', instructor_id: video.instructor?.id || video.instructor_id || '', price: String(video.price ?? 0), price_usd: video.price_usd ?? '', access_days: video.access_days ?? '', duration_minutes: video.duration_minutes ?? '', course_ids: (video.courses || []).map((course) => course.id) }));
        if (video.vdocipher_video_id) await loadProvider(video.vdocipher_video_id, video);
      } catch (error) {
        if (error.status !== 404) { set(() => setLocalError(error.message)); return; }
        try {
          const result = await api.vdocipherVideo(videoId);
          const video = result.video || result;
          set(() => { setProviderOnly(true); setProvider(video); setProviderTitle(video.title || ''); setProviderDescription(video.description || ''); setForm({ ...emptyForm, title: video.title || '', description: video.description || '', vdocipher_video_id: video.id }); });
        } catch (providerFailure) { set(() => setLocalError(providerFailure.message)); }
      }
    })();
    return () => { active = false; };
  }, [videoId]);

  const validate = (requiresUpload) => {
    if (!form.title.trim()) return t('video.validation.title');
    if (requiresUpload && !form.description.trim()) return t('video.validation.description');
    // Section and presenter are both optional, here as on the upload page: a promo or a
    // how-to clip belongs to no specialty and credits nobody, and refusing to save one
    // over that was blocking edits to videos that were already live.
    if (creating && !file) return t('video.validation.file');
    if (file && !file.type.startsWith('video/')) return t('video.validation.videoFile');
    return '';
  };
  const retryImport = async (savedRecovery) => {
    setPhase('import');
    try {
      const result = await api.vdocipherImport(savedRecovery.importPayload, { skipAdminDataChanged: true });
      setRecovery(null);
      navigate(`/videos/${result.video.id}`);
    } catch (error) { setRecovery({ ...savedRecovery, step: 'import' }); setLocalError(error.message); }
    finally { setPhase('idle'); }
  };
  const updateProviderThenImport = async (savedRecovery) => {
    setPhase('provider');
    try {
      await api.vdocipherVideoUpdate(savedRecovery.providerId, savedRecovery.providerPayload, { skipAdminDataChanged: true });
      setProviderError('');
      await retryImport({ ...savedRecovery, step: 'import' });
    } catch (error) { setRecovery({ ...savedRecovery, step: 'provider' }); setProviderError(error.message); setPhase('idle'); }
  };
  const uploadToServer = async () => {
    setPhase('storage');
    try {
      const created = await api.videoCreate(payload(form), { silent: true });
      const id = (created.video || created).id;
      await api.videoUpload(id, file, setProgress);
      if (form.course_ids.length) await api.videoCoursesSet(id, form.course_ids);
      navigate(`/videos/${id}`);
    } catch (error) { setLocalError(saveFailure(error)); setPhase('idle'); }
  };
  const upload = async () => {
    const invalid = validate(true);
    if (invalid) { setLocalError(invalid); return; }
    if (where === 'local') { setLocalError(''); setProgress(0); await uploadToServer(); return; }
    setLocalError(''); setProviderError(''); setRecovery(null); setProgress(0); setPhase('credentials');
    let credentials;
    try { credentials = await api.vdocipherUploadCredentials({ title: form.title.trim(), folder_id: folderId }); }
    catch (error) { setLocalError(error.message); setPhase('idle'); return; }
    const formData = new FormData();
    Object.entries(credentials.fields).forEach(([key, value]) => formData.append(key, value));
    formData.append('success_action_status', '201'); formData.append('success_action_redirect', ''); formData.append('file', file);
    setPhase('storage');
    try { await uploadForm(credentials.upload_link, formData, setProgress); }
    catch (error) { setLocalError('upload'); setPhase('idle'); return; }
    const savedRecovery = { providerId: credentials.video_id, providerPayload: { title: form.title.trim(), description: form.description }, importPayload: { ...payloadWithProvider(form, provider, true), video_id: credentials.video_id }, step: 'provider' };
    setRecovery(savedRecovery);
    await updateProviderThenImport(savedRecovery);
  };
  // The server refuses a video joining a course its instructor does not own. Show that
  // rule rather than the generic failure the catch would otherwise report.
  const saveFailure = (error) => ((error.data?.errors || []).includes('course_instructor_mismatch')
    ? 'course_instructor_mismatch'
    // Everything else the validator refuses names its own field, so say which one
    // rather than reporting the envelope.
    : catalogErrorText(error, t));

  // Removing the catalogue row also removes any packaged file on our server. The API
  // refuses while a course, purchase or watch history still points at it.
  const deleteVideo = async () => {
    if (!await confirmDialog(t('video.deleteConfirm').replace('{title}', form.title || `#${videoId}`))) return;
    setPhase('delete'); setLocalError('');
    try {
      await api.videoDelete(videoId);
      toast.success(t('video.deleted'));
      navigate('/videos');
    } catch (error) {
      setLocalError(error.data?.error === 'video_in_use' ? t('video.deleteInUse') : catalogErrorText(error, t));
      setPhase('idle');
    }
  };

  const saveCatalog = async () => {
    const invalid = validate(providerOnly);
    if (invalid) { setLocalError(invalid); return; }
    setPhase('local'); setLocalError('');
    try {
      if (providerOnly) {
        const result = await api.vdocipherImport({ ...payloadWithProvider(form, provider, true), video_id: providerId });
        navigate(`/videos/${result.video.id}`);
      } else {
        // Ask about each course this would leave with a different setting, before saving anything.
        const before = saved.current;
        const whole = [];
        for (const course of courses.filter((item) => form.course_ids.includes(item.id))) {
          if (before && before.access_type === form.access_type && before.course_ids.includes(course.id)) continue;
          const answer = await askAboutLecture({ course, title: form.title, access: form.access_type, t, language });
          if (!answer) return;
          if (answer === 'course') whole.push(course.id);
        }
        await api.videoUpdate(videoId, payloadWithProvider(form, provider));
        await api.videoCoursesSet(videoId, form.course_ids);
        for (const id of whole) await api.courseAccessAlign(id, form.access_type);
        saved.current = { access_type: form.access_type, course_ids: form.course_ids };
        if (whole.length) toast.success(t('access.saved'));
      }
    } catch (error) { setLocalError(saveFailure(error)); } finally { setPhase('idle'); }
  };
  const saveProvider = async () => {
    if (!providerId || !providerTitle.trim()) return;
    setPhase('provider'); setProviderError('');
    try { const result = await api.vdocipherVideoUpdate(providerId, { title: providerTitle.trim(), description: providerDescription }); setProvider(result.video || { ...provider, title: providerTitle, description: providerDescription }); }
    catch (error) { setProviderError(error.message); setProviderDetail(error.data?.detail || ''); } finally { setPhase('idle'); }
  };
  const moveVideo = async () => {
    if (!providerId) return;
    setPhase('move');
    try { await api.vdocipherMove({ folder_id: folderId, video_ids: [providerId], folder_ids: [] }); }
    catch (error) { setProviderError(error.message); setProviderDetail(error.data?.detail || ''); } finally { setPhase('idle'); }
  };
  const openPreview = async () => { try { setPreview(await api.vdocipherPreview(providerId)); } catch (error) { setProviderError(error.message); setProviderDetail(error.data?.detail || ''); } };
  const message = (error) => {
    const validationMessages = [t('video.validation.title'), t('video.validation.description'), t('video.validation.category'), t('video.validation.file'), t('video.validation.videoFile')];
    if (validationMessages.includes(error)) return error;
    if (error === 'no_api_key') return <>{t('video.noApiKey')} <Link to="/settings">{t('nav.settings')}</Link></>;
    // 403 = valid key, request refused (trial video cap, missing permission). Show VdoCipher's own words.
    if (error === 'vdocipher_forbidden') return <>{t('video.providerRefused')}{providerDetail ? ` — ${providerDetail}` : ''}</>;
    if (error === 'course_instructor_mismatch') return t('video.courseInstructorMismatch');
    if (error === 'upload') return t('video.uploadFailed');
    if (error === 'import_failed') return t('video.importFailed');
    return error ? t('errors.load') : '';
  };

  return <section className="video-editor"><Link className="back-link" to="/videos"><ArrowLeft size={16} /> {t('common.back')}</Link>
    <div className="video-editor-title">
      <h2>{addingLecture ? t('video.addLecture') : creating ? t('pages.videoNew') : t('pages.videoDetails')}</h2>
      {!creating && videoId && (
        <button className="btn btn-error btn-sm" type="button" disabled={phase === 'delete'} onClick={deleteVideo}>
          <Trash2 size={15} /> {phase === 'delete' ? t('video.deleting') : t('common.delete')}
        </button>
      )}
    </div>
    <ErrText>{message(localError)}</ErrText>
    {creating && <LinkExisting t={t} onOpen={(id) => navigate(`/videos/${encodeURIComponent(id)}`)} />}
    <div className="video-editor-layout"><section className="video-editor-panel"><h3>{t('video.catalogMetadata')}</h3><CatalogFields form={form} setForm={setForm} categories={categories} instructors={instructors} courses={courses} dropped={dropped} language={language} t={t} uploadLocal={uploadLocal} removeLocal={removeLocal} uploading={uploading} />
      {creating && (
        <Field label={t('video.where')}>
          <select data-testid="video-where" value={where} disabled={paidTier || busy} onChange={(event) => setDestination(event.target.value)}>
            <option value="local">{t('video.whereLocal')}</option>
            <option value="vdocipher">{t('video.whereVdo')}</option>
          </select>
          <span className="video-field-hint">{paidTier ? t('video.wherePaid') : where === 'local' ? t('video.whereHintLocal') : t('video.whereHintVdo')}</span>
        </Field>
      )}
      {((creating && where === 'vdocipher') || providerOnly) && <><h3>{t('video.folder')}</h3><VideoFolderTree selectedId={folderId} onSelect={selectFolder} picker /></>}
      {creating && <Field label={t('video.file')}><input type="file" accept="video/*" onChange={(event) => setFile(event.target.files?.[0] || null)} /></Field>}
      {creating && busy && <progress max="100" value={progress} />}
      <button className="btn btn-filled" type="button" disabled={busy} onClick={creating ? upload : saveCatalog}>{creating ? <><Upload size={16} /> {t('video.uploadVideo')}</> : providerOnly ? t('common.import') : <><Save size={16} /> {t('common.save')}</>}</button>
      {recovery && <div className="video-recovery"><p>{t('video.storageComplete')} <strong dir="ltr">{recovery.providerId}</strong></p><button className="btn btn-tonal" type="button" disabled={busy} onClick={() => recovery.step === 'provider' ? updateProviderThenImport(recovery) : retryImport(recovery)}>{recovery.step === 'provider' ? t('video.retryProvider') : t('video.retryImport')}</button></div>}
    </section>
    {!creating && <section className="video-editor-panel"><h3>{t('video.providerMetadata')}</h3><ErrText>{message(providerError)}</ErrText>{provider ? <><Field label={t('video.providerTitle')}><input dir="ltr" value={providerTitle} onChange={(event) => setProviderTitle(event.target.value)} /></Field><Field label={t('video.providerDescription')}><textarea dir="ltr" value={providerDescription} onChange={(event) => setProviderDescription(event.target.value)} /></Field><div className="row"><button className="btn btn-tonal" type="button" disabled={busy} onClick={saveProvider}>{t('common.save')}</button>{canPreview && <button className="btn btn-filled" type="button" onClick={openPreview}><Eye size={16} /> {t('video.preview')}</button>}</div><h3>{t('video.moveVideo')}</h3><VideoFolderTree selectedId={folderId} onSelect={selectFolder} picker /><button className="btn btn-tonal" type="button" disabled={busy} onClick={moveVideo}><FolderInput size={16} /> {t('video.moveHere')}</button>{!canPreview && <p className="video-encoding">{t('video.encoding')}</p>}{preview && <iframe className="video-preview" title={t('video.preview')} src={previewUrl(preview)} allow="encrypted-media" />}</> : <div className="video-skeletons"><span /><span /></div>}</section>}</div>
  </section>;
}
