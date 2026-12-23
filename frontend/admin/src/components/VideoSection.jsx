// Where a video is filed: one of the specialties, or the free lectures for verified vets.
//
// The lectures are not a category in the database, they are the videos whose access type is
// vet_free. The client files videos by section, though, and asked to pick that one from the
// same list (2026-12-23) instead of uploading first and hunting for the video to move it.
// So the list offers it, and choosing it sets the access type. A lecture can still carry a
// specialty, which gets its own optional field so that neither choice wipes the other.
import { useState } from 'react';
import { localizedCatalogValue, orderedCategories } from '../catalog.js';
import { Field } from '../ui.jsx';

export const LECTURES = 'vet_free';

export function withSection(form, value) {
  if (value === LECTURES) return { ...form, access_type: LECTURES, price: '0' };
  return {
    ...form,
    category_id: value,
    access_type: form.access_type === LECTURES ? 'free' : form.access_type,
  };
}

export default function VideoSection({ form, setForm, categories, language, t, hint }) {
  const [left, setLeft] = useState(false);
  const lecture = form.access_type === LECTURES;
  const options = orderedCategories(categories).map((category) => (
    <option value={category.id} key={category.id}>{localizedCatalogValue(category, 'name', language)}</option>
  ));
  const choose = (event) => {
    // Leaving the lectures opens the video to every visitor, so that is said, not implied.
    setLeft(lecture && event.target.value !== LECTURES);
    setForm(withSection(form, event.target.value));
  };
  let note = hint;
  if (lecture) note = t(form.status === 'published' ? 'video.lecturesHint' : 'video.lecturesDraftHint');
  else if (left && form.access_type === 'free') note = t('video.lecturesLeftHint');

  return <>
    <Field label={t('catalog.category')} hint={note}>
      <select value={lecture ? LECTURES : form.category_id} onChange={choose}>
        <option value="">{t('video.chooseCategory')}</option>
        <option value={LECTURES}>{t('video.lecturesSection')}</option>
        {options}
      </select>
    </Field>
    {lecture && (
      <Field label={t('video.specialty')}>
        <select value={form.category_id} onChange={(event) => setForm({ ...form, category_id: event.target.value })}>
          <option value="">{t('video.noSpecialty')}</option>
          {options}
        </select>
      </Field>
    )}
  </>;
}
