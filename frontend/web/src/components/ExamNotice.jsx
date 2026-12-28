// The exam at the end of a course, said before it opens (client, 2026-12-28).
//
// The exam opens only when every lecture is watched, and until then nothing on the page said
// it existed, so a student who looked for it found nothing. This says what opens it, how far
// along they are, and turns into the way in once it is open.
import { Award, LockKeyhole } from 'lucide-react';
import { Link } from 'react-router-dom';
import { colors } from '../theme/tokens.js';
import { useI18n } from '../lib/i18n.jsx';

export default function ExamNotice({ course, progress, style }) {
  const { t } = useI18n();
  if (!course?.has_exam || progress?.expired) return null;

  const total = progress?.total || 0;
  const done = progress?.completed || 0;
  const percent = progress?.percent || 0;
  const open = Boolean(progress?.enrolled) && total > 0 && percent >= 100;
  const Icon = open ? Award : LockKeyhole;

  return (
    <section data-testid="exam-notice" style={{ display: 'flex', gap: 14, alignItems: 'flex-start', padding: '16px 18px', borderRadius: 14, background: open ? '#e8f4ee' : '#fdf6e3', border: `1px solid ${open ? '#b9dfca' : '#f0dba0'}`, ...style }}>
      <span aria-hidden="true" style={{ flex: 'none', width: 38, height: 38, borderRadius: '50%', display: 'grid', placeItems: 'center', background: open ? '#1a7f4b' : colors.gold, color: open ? '#fff' : '#1a1a1a' }}>
        <Icon size={19} />
      </span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <h3 style={{ margin: '0 0 4px', fontSize: 15.5, fontWeight: 800, color: colors.ink }}>
          {open ? t('exam.noticeOpenTitle') : t('exam.noticeTitle')}
        </h3>
        <p style={{ margin: 0, fontSize: 14, lineHeight: 1.8, color: colors.ink2 }}>
          {open ? t('exam.noticeOpenBody') : t(course.has_certificate ? 'exam.noticeBody' : 'exam.noticeBodyNoCertificate')}
        </p>
        {!open && progress?.enrolled && total > 0 && (
          <>
            <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label={t('exam.noticeTitle')}
              style={{ height: 8, borderRadius: 100, background: 'rgba(30,42,94,.12)', overflow: 'hidden', margin: '12px 0 8px' }}>
              <span style={{ display: 'block', width: `${percent}%`, height: '100%', background: colors.accent }} />
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', fontSize: 13, fontWeight: 700, color: colors.ink }}>
              <span>{t('exam.noticeDone', { done, total, percent })}</span>
              <span>{t('exam.noticeLeft', { left: total - done })}</span>
            </div>
            <p style={{ margin: '6px 0 0', fontSize: 12.5, color: colors.muted, lineHeight: 1.7 }}>{t('exam.noticeHint')}</p>
          </>
        )}
        {open && (
          <Link to={`/courses/${course.slug}/exam`} style={{ display: 'inline-block', marginTop: 12, background: '#1a7f4b', color: '#fff', padding: '11px 20px', borderRadius: 10, fontWeight: 800, fontSize: 14, textDecoration: 'none' }}>
            {t('course.takeExam')}
          </Link>
        )}
      </div>
    </section>
  );
}
