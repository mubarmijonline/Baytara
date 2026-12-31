// The platform's own clips as what they are: upright reels, side by side, scrolled sideways.
// As ordinary wide cards they sat between two dark bars and looked like the free lectures
// further up the page (client, 2026-12-31).
import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Play } from 'lucide-react';
import { Link } from 'react-router-dom';
import { SectionHeading } from './Primitives.jsx';
import { useI18n } from '../lib/i18n.jsx';

function Reel({ video }) {
  const { t } = useI18n();
  // The upright picture; failing that the wide one, whose middle is the clip itself.
  const pictures = [video.poster_tall, video.poster].filter(Boolean);
  const [failed, setFailed] = useState(0);
  return (
    <Link to={`/videos/${video.id}`} className="reel" aria-label={`${t('video.open')}: ${video.title}`}>
      {pictures[failed] && <img src={pictures[failed]} alt="" loading="lazy" onError={() => setFailed(failed + 1)} />}
      {video.duration_minutes > 0 && <span className="reel-time">{video.duration_minutes} {t('common.minutesShort')}</span>}
      <span className="reel-play" aria-hidden="true"><span><Play size={18} fill="#fff" color="#fff" /></span></span>
      <span className="reel-title">{video.title}</span>
    </Link>
  );
}

export default function ReelStrip({ title, subtitle, videos }) {
  const { t, lang } = useI18n();
  const strip = useRef(null);
  const [at, setAt] = useState({ start: true, end: true });
  const forward = lang === 'en' ? 1 : -1;

  useEffect(() => {
    const row = strip.current;
    if (!row) return undefined;
    // Right to left, scrollLeft runs from zero downwards.
    const measure = () => {
      const gone = Math.abs(row.scrollLeft);
      setAt({ start: gone < 8, end: gone + row.clientWidth > row.scrollWidth - 8 });
    };
    measure();
    row.addEventListener('scroll', measure, { passive: true });
    window.addEventListener('resize', measure);
    return () => { row.removeEventListener('scroll', measure); window.removeEventListener('resize', measure); };
  }, [videos.length]);

  const move = (way) => strip.current?.scrollBy({ left: way * forward * strip.current.clientWidth * 0.8, behavior: 'smooth' });
  const Back = lang === 'en' ? ChevronLeft : ChevronRight;
  const On = lang === 'en' ? ChevronRight : ChevronLeft;

  return (
    <>
      <SectionHeading title={title} subtitle={subtitle} action={!(at.start && at.end) && (
        <div className="reel-arrows">
          <button type="button" aria-label={t('reels.previous')} disabled={at.start} onClick={() => move(-1)}><Back size={20} aria-hidden="true" /></button>
          <button type="button" aria-label={t('reels.next')} disabled={at.end} onClick={() => move(1)}><On size={20} aria-hidden="true" /></button>
        </div>
      )} />
      <ul ref={strip} className="reel-strip">
        {videos.map((video) => <li key={video.id}><Reel video={video} /></li>)}
      </ul>
    </>
  );
}
