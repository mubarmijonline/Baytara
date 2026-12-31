import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Play } from 'lucide-react';
import { colors } from '../theme/tokens.js';
import { useI18n } from '../lib/i18n.jsx';
import { isAuthed } from '../lib/api.js';
import { followLight } from '../lib/glow.js';

export default function VideoCard({ video }) {
  const navigate = useNavigate();
  const { t } = useI18n();
  const [posterFailed, setPosterFailed] = useState(false);
  const locked = !video.can_play || video.requires_auth || video.requires_phone;
  const anonymous = !isAuthed() || video.requires_auth;
  const cta = video.requires_phone && !anonymous ? t('video.addPhone') : anonymous ? t('video.registerToWatch') : t('video.accessRequired');
  const authTarget = `/auth?next=${encodeURIComponent(`/videos/${video.id}`)}`;

  return (
    <article className="glow-card" onPointerMove={followLight} style={{ '--edge': locked ? '#d9def2' : colors.line, '--rest': locked ? '0 14px 30px rgba(30,42,94,.07)' : '0 0 0 transparent', borderRadius: 14, overflow: 'hidden', background: '#fff', minWidth: 0 }}>
      <button
        type="button"
        onClick={() => navigate(`/videos/${video.id}`)}
        aria-label={`${t('video.open')}: ${video.title}`}
        className="zoom-frame"
        style={{ display: 'block', width: '100%', padding: 0, border: 0, background: colors.ink, cursor: 'pointer', position: 'relative', aspectRatio: '16 / 9' }}
      >
        {video.poster && !posterFailed ? (
          <img src={video.poster} alt={video.title} onError={() => setPosterFailed(true)} style={{ width: '100%', height: '100%', display: 'block', objectFit: 'cover' }} />
        ) : (
          <span aria-hidden="true" style={{ display: 'grid', placeItems: 'center', width: '100%', height: '100%', color: colors.gold, fontSize: 24, fontWeight: 900 }}>BAYTARA</span>
        )}
        <span style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center' }}>
          <span style={{ width: 52, height: 52, borderRadius: '50%', background: colors.utilityBar, display: 'grid', placeItems: 'center', boxShadow: '0 5px 18px rgba(0,0,0,.22)', color: '#fff', fontWeight: 900 }}>
            {locked ? (
              <span
                className="video-status-icon video-status-icon-unlock"
                role="img"
                aria-label={`${t('video.unlockToWatch')} ${video.title}`}
              />
            ) : (
              <Play size={20} fill="#fff" color="#fff" aria-hidden="true" />
            )}
          </span>
        </span>
        {locked && <span style={{ position: 'absolute', insetInlineStart: 12, top: 12, color: '#fff', background: 'rgba(20,30,66,.82)', padding: '5px 9px', borderRadius: 5, fontSize: 12, fontWeight: 900 }}>{t('video.protectedPlayback')}</span>}
        {video.duration_minutes > 0 && (
          <span style={{ position: 'absolute', insetInlineStart: 10, bottom: 10, color: '#fff', background: 'rgba(20,30,66,.85)', padding: '3px 8px', borderRadius: 6, fontSize: 11, fontWeight: 700 }}>
            {video.duration_minutes} {t('common.minutesShort')}
          </span>
        )}
      </button>
      <div style={{ padding: 15 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 9 }}>
          <span style={{ color: colors.accent, fontSize: 12.5, fontWeight: 800 }}>{video.category?.name}</span>
          {video.access_type === 'free' && <span style={{ color: '#176b45', background: '#e8f6ef', padding: '3px 8px', borderRadius: 4, fontSize: 12, fontWeight: 800 }}>{t('common.free')}</span>}
        </div>
        <h3 style={{ margin: 0, fontSize: 15, lineHeight: 1.5, fontWeight: 700, color: colors.ink }}><bdi>{video.title}</bdi></h3>
        {video.course_title && <p style={{ margin: '4px 0 0', color: colors.muted, fontSize: 12.5, lineHeight: 1.6, fontWeight: 600 }}><bdi>{video.course_title}</bdi></p>}
        {video.description && <p style={{ margin: '8px 0 0', color: colors.muted2, fontSize: 12.5, lineHeight: 1.6, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}><bdi>{video.description}</bdi></p>}
        {locked && (
          <Link
            to={anonymous ? authTarget : `/videos/${video.id}`}
            aria-label={`${cta} ${video.title}`}
            style={{ marginTop: 14, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', minHeight: 38, borderRadius: 6, background: colors.accentSoft, color: colors.accent, padding: '0 13px', fontWeight: 900, fontSize: 14 }}
          >
            {cta}
          </Link>
        )}
      </div>
    </article>
  );
}
