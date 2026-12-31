// The platform's own clips as what they are: upright reels, side by side, scrolled sideways.
// As ordinary wide cards they sat between two dark bars and looked like the free lectures
// further up the page (client, 2026-12-31).
import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Play } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Container, SectionHeading } from './Primitives.jsx';
import { useI18n } from '../lib/i18n.jsx';

// The light inside the card sits under the pointer. Written straight to the element: a render
// for every pixel the mouse moves would be felt.
function followLight(event) {
  if (event.pointerType === 'touch') return;
  const box = event.currentTarget.getBoundingClientRect();
  event.currentTarget.style.setProperty('--x', `${event.clientX - box.left}px`);
  event.currentTarget.style.setProperty('--y', `${event.clientY - box.top}px`);
}

function Reel({ video }) {
  const { t } = useI18n();
  // The upright picture; failing that the wide one, whose middle is the clip itself.
  const pictures = [video.poster_tall, video.poster].filter(Boolean);
  const [failed, setFailed] = useState(0);
  return (
    <Link to={`/videos/${video.id}`} className="reel" aria-label={`${t('video.open')}: ${video.title}`} onPointerMove={followLight}>
      {pictures[failed] && <img src={pictures[failed]} alt="" loading="lazy" onError={() => setFailed(failed + 1)} />}
      <span className="reel-play" aria-hidden="true"><span><Play size={18} fill="#fff" color="#fff" /></span></span>
      {/* Its own direction: on the English page an Arabic title kept its full stop on the wrong
          side, and the badge has to stay on the side the title starts from. */}
      <span className="reel-foot" dir={/[\u0600-\u06FF]/.test(video.title) ? 'rtl' : 'ltr'}>
        {video.duration_minutes > 0 && <span className="reel-time" dir="auto">{video.duration_minutes} {t('common.minutesShort')}</span>}
        <span className="reel-title">{video.title}</span>
      </span>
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
      <Container className="home-section reel-heading" style={{ padding: '38px 24px 0' }}><SectionHeading title={title} subtitle={subtitle} action={!(at.start && at.end) && (
        <div className="reel-arrows">
          <button type="button" aria-label={t('reels.previous')} disabled={at.start} onClick={() => move(-1)}><Back size={20} aria-hidden="true" /></button>
          <button type="button" aria-label={t('reels.next')} disabled={at.end} onClick={() => move(1)}><On size={20} aria-hidden="true" /></button>
        </div>
      )} /></Container>
      <div className="reel-window">
        <ul ref={strip} className="reel-strip">
          {videos.map((video) => <li key={video.id}><Reel video={video} /></li>)}
        </ul>
        {['start', 'end'].map((side) => <div key={side} className={`reel-glass reel-glass-${side}`} aria-hidden="true"><span /><span /><span /></div>)}
      </div>
    </>
  );
}
