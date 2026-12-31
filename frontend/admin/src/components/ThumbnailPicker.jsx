// A video's thumbnail, chosen by hand (client, 2026-12-31). Until now it was always cut from
// the video, a few seconds in, which for the lectures meant the same opening logo every time.
//
// The picture is uploaded the moment it is picked; saving it on the video is the caller's job,
// because each page saves at a different time.
import { useRef, useState } from 'react';
import { ImagePlus } from 'lucide-react';
import { api } from '../api.js';
import { useAdminLanguage } from '../i18n.jsx';

export const PICTURES = 'image/jpeg,image/png,image/webp';

export function thumbnailError(error, t) {
  if (error?.status === 413) return t('thumb.tooBig');
  if (error?.status === 415) return t('thumb.badType');
  return t('thumb.failed');
}

export default function ThumbnailPicker({ id, poster, tall, onChange, disabled = false, removable = false, compact = false }) {
  const { t } = useAdminLanguage();
  const input = useRef(null);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');

  async function pick(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(''); setWorking(true);
    try {
      const made = await api.uploadPoster(file);
      await onChange({ poster: made.poster, poster_tall: made.poster_tall || null });
    } catch (failure) { setError(thumbnailError(failure, t)); }
    finally {
      setWorking(false);
      if (input.current) input.current.value = '';   // the same file can be picked again
    }
  }

  return (
    <div className={`thumb-picker${compact ? ' thumb-picker-compact' : ''}`}>
      {poster
        ? <img className="thumb-wide" src={poster} alt={t('thumb.preview')} />
        : <div className="thumb-wide thumb-empty" aria-hidden="true"><ImagePlus size={compact ? 18 : 24} /></div>}
      {tall && !compact && <img className="thumb-tall" src={tall} alt={t('thumb.previewTall')} title={t('thumb.previewTall')} />}
      <div className="thumb-actions">
        <label className={`btn btn-tonal btn-sm thumb-button${disabled || working ? ' is-disabled' : ''}`}>
          {working ? t('thumb.working') : poster ? t('thumb.change') : t('thumb.pick')}
          <input id={id} ref={input} type="file" accept={PICTURES} aria-label={t('thumb.label')} disabled={disabled || working} onChange={pick} />
        </label>
        {removable && poster && (
          <button className="btn btn-text btn-sm" type="button" disabled={disabled || working} onClick={() => onChange({ poster: '', poster_tall: null })}>{t('thumb.remove')}</button>
        )}
        {error && <span role="alert" className="thumb-error">{error}</span>}
      </div>
    </div>
  );
}
