// A free course gives a certificate too (client, 2026-12-31). Nothing is joined on a free
// course, so this is the only place that says it, shows how near it is, and leads to it.
import { Award } from 'lucide-react';
import { Link } from 'react-router-dom';
import { isAuthed } from '../lib/api.js';
import { useI18n } from '../lib/i18n.jsx';
import { colors } from '../theme/tokens.js';

export default function FreeCertificateNotice({ course, progress, style }) {
  const { t } = useI18n();
  const paid = course?.is_paid ?? course?.price > 0;
  if (!course?.has_certificate || paid || course.has_exam) return null;

  const { completed = 0, total = 0, percent = 0, serial = null } = progress?.free_certificate || {};
  return (
    <section data-testid="free-certificate" style={{ display: 'flex', gap: 14, alignItems: 'flex-start', padding: '16px 18px', borderRadius: 14, background: serial ? '#e8f4ee' : colors.accentSoft, border: `1px solid ${serial ? '#b9dfca' : '#d3ddf5'}`, ...style }}>
      <span aria-hidden="true" style={{ flex: 'none', width: 38, height: 38, borderRadius: '50%', display: 'grid', placeItems: 'center', background: serial ? '#1a7f4b' : colors.accent, color: '#fff' }}>
        <Award size={19} />
      </span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <h3 style={{ margin: '0 0 4px', fontSize: 15.5, fontWeight: 800, color: colors.ink }}>{t(serial ? 'freeCert.doneTitle' : 'freeCert.title')}</h3>
        <p style={{ margin: 0, fontSize: 14, lineHeight: 1.8, color: colors.ink2 }}>
          {t(serial ? 'freeCert.doneBody' : 'freeCert.body')}{!serial && !isAuthed() && ` ${t('freeCert.signIn')}`}
        </p>
        {!serial && completed > 0 && (
          <>
            <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label={t('freeCert.title')}
              style={{ height: 8, borderRadius: 100, background: 'rgba(30,42,94,.12)', overflow: 'hidden', margin: '12px 0 8px' }}>
              <span style={{ display: 'block', width: `${percent}%`, height: '100%', background: colors.accent }} />
            </div>
            <span style={{ fontSize: 13, fontWeight: 700, color: colors.ink }}>{t('exam.noticeDone', { done: completed, total, percent })}</span>
          </>
        )}
        {serial && (
          <Link to={`/certificates/${serial}`} style={{ display: 'inline-block', marginTop: 12, background: '#1a7f4b', color: '#fff', padding: '11px 20px', borderRadius: 10, fontWeight: 800, fontSize: 14, textDecoration: 'none' }}>
            {t('profile.viewCertificate')}
          </Link>
        )}
      </div>
    </section>
  );
}
