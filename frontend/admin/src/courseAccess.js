// A course and each lecture in it say separately who may watch. When an admin makes the two
// differ, ask what was meant: the client once closed four lectures to verified vets and left their
// course free for everyone (2027-01-01). The server plays by the stricter of the two; these
// questions are so that nobody has to know that.
import { choiceDialog } from './dialog.jsx';

export const isFree = (access) => access === 'free' || access === 'vet_free';
const fill = (text, values) => Object.entries(values).reduce((all, [key, value]) => all.replaceAll(`{${key}}`, value), text);
const named = (item, language) => (language === 'en' ? item.title_en || item.title : item.title || item.title_en);

// A lecture in `course` is about to become `access`. Resolves to 'course' (set the whole course
// too), 'lecture' (this one only), or null (cancelled).
export async function askAboutLecture({ course, title, access, t, language }) {
  if (!course || course.access_type === access) return 'lecture';
  const values = {
    course: named(course, language), lecture: title,
    courseAccess: t(`catalog.access.${course.access_type}`), access: t(`catalog.access.${access}`),
  };
  const only = { value: 'lecture', label: fill(t('access.onlyLecture'), values) };
  if (isFree(course.access_type) && isFree(access)) {
    const whole = { value: 'course', label: fill(t('access.wholeCourse'), values) };
    // Closing leads with the whole course; opening to everyone leads with the one lecture.
    return choiceDialog(fill(t('access.lectureDiffers'), values), access === 'free' ? [only, whole] : [whole, only],
      { detail: t(access === 'free' ? 'access.openWarning' : 'access.stricterWins') });
  }
  if (isFree(access)) {
    return choiceDialog(fill(t('access.previewAsk'), values), [{ value: 'lecture', label: t('access.previewConfirm') }],
      { detail: t(access === 'free' ? 'access.openWarning' : 'access.previewVets') });
  }
  if (isFree(course.access_type)) {
    return choiceDialog(fill(t('access.paidInFree'), values), [only], { detail: t('access.paidInFreeDetail') });
  }
  return 'lecture';
}

// The course is about to become `access`, and these lectures (api.courseAccessCheck) would not
// match. Resolves to 'all', 'course' (leave the lectures), or null (cancelled).
export async function askAboutCourse({ lectures, access, t, language }) {
  if (!lectures.length) return 'course';
  const values = { count: lectures.length, access: t(`catalog.access.${access}`) };
  const items = lectures.map((lecture) => {
    const notes = [t(`catalog.access.${lecture.access_type}`)];
    if (lecture.blocked) notes.push(t(lecture.blocked === 'bundle' ? 'access.blockedBundle' : 'access.blockedLocal'));
    if (lecture.other_courses?.length) notes.push(`${t('access.alsoIn')} ${lecture.other_courses.join(language === 'en' ? ', ' : '، ')}`);
    return `${named(lecture, language)} (${notes.join(' · ')})`;
  });
  const all = { value: 'all', label: fill(t('access.allLectures'), values) };
  const keep = { value: 'course', label: t(isFree(access) ? 'access.keepLectures' : 'access.keepPreviews') };
  const can = lectures.some((lecture) => !lecture.blocked);
  // In a paid course an open lecture is usually the preview somebody chose, so keeping it leads.
  const options = !can ? [keep] : isFree(access) ? [all, keep] : [keep, all];
  return choiceDialog(fill(t('access.courseDiffers'), values), options, { items });
}
