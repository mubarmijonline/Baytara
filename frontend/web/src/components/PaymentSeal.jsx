// The seal at the top of the payment pages, in the making. While the bank is being asked, gold
// threads weave the ring of Baytara's certificates and the mark is engraved in the middle: traced
// in outline, then filled with ink. When the answer is in it is stamped on that same seal: a tick
// with a burst from the ring, or a cross, one stroke after the other, and a small shake.
// (The mark that opens like a book is the site's ordinary loading sign: BrandLoader.jsx.)
import { useId, useMemo } from 'react';
import { BOOK, FACE } from '../lib/brandMark.js';

const TAU = Math.PI * 2;
const TONES = {
  working: '#3048A0', paid: '#1a7f4b', failed: '#b3261e', pending: '#9a6b00', refunded: '#3048A0',
};
// Each stroke on its own, so they can be drawn in turn.
const SIGNS = {
  paid: ['M51 71.5 64.5 85 91 57'],
  failed: ['M57 57 83 83', 'M83 57 57 83'],
  pending: ['M70 50V71', 'M70 71 83 79'],
  refunded: ['M60 54 49 65 60 76', 'M50 65H78a12 12 0 0 1 0 24H66'],
};
const RAYS = Array.from({ length: 12 }, (_, i) => (360 / 12) * i);

function woven(radius, depth, waves, strands) {
  return Array.from({ length: strands }, (_, s) => {
    let d = '';
    for (let i = 0; i <= 720; i += 1) {
      const a = (TAU * i) / 720;
      const r = radius + depth * Math.cos(waves * a + (TAU * s) / strands);
      d += `${i ? 'L' : 'M'}${(70 + r * Math.cos(a)).toFixed(2)} ${(70 + r * Math.sin(a)).toFixed(2)}`;
    }
    return `${d}Z`;
  });
}

export default function PaymentSeal({ state = 'working', size = 132 }) {
  const id = useId();
  const ring = useMemo(() => woven(56, 7.5, 24, 5), []);
  const tone = TONES[state] || TONES.working;
  return (
    <span className={`pay-seal pay-seal-${state}`} style={{ width: size, height: size }} aria-hidden="true">
      {/* Keyed by state: a new answer is a new drawing, so its movement starts from the start. */}
      <svg key={state} viewBox="0 0 140 140" fill="none">
        <defs><clipPath id={id}><rect className="pay-ink" x="0" y="0" width="100" height="100" /></clipPath></defs>
        {state === 'paid' && <g className="pay-seal-rays" stroke="#E9BE43" strokeWidth="3" strokeLinecap="round">{RAYS.map((turn) => <g key={turn} transform={`rotate(${turn} 70 70)`}><path d="M70 -4V-13" pathLength="1" /></g>)}</g>}
        {(state === 'paid' || state === 'failed') && <circle className="pay-seal-wave" cx="70" cy="70" r="67.5" stroke={tone} strokeWidth="2" />}
        <g className="pay-seal-ring" stroke={tone} strokeWidth=".8">{ring.map((d) => <path key={d.slice(0, 24)} d={d} />)}</g>
        <circle cx="70" cy="70" r="67.5" stroke={tone} strokeWidth="1.2" />
        <circle cx="70" cy="70" r="44" stroke={tone} strokeWidth="1.2" />
        {state === 'working'
          ? <>
              <g className="pay-threads" stroke="#D9A520" strokeWidth="1.5" strokeLinecap="round">{ring.map((d, n) => <path key={d.slice(0, 24)} className={`pay-thread-${n}`} d={d} pathLength="1" />)}</g>
              <g className="pay-engrave" transform="translate(43.5 45.5) scale(.53)">
                <g clipPath={`url(#${id})`} fill={tone} fillRule="evenodd"><path d={BOOK} />{FACE.map((d) => <path key={d.slice(0, 16)} d={d} />)}</g>
                <g stroke={tone} strokeWidth="1.9" strokeLinejoin="round"><path className="pay-line" d={BOOK} pathLength="1" />{FACE.map((d) => <path key={d.slice(0, 16)} className="pay-line pay-line-face" d={d} pathLength="1" />)}</g>
              </g>
            </>
          : <>
              <circle className="pay-seal-disc" cx="70" cy="70" r="40" fill={tone} />
              {SIGNS[state].map((d, n) => <path key={d} className={`pay-seal-sign pay-seal-sign-${n}`} d={d} pathLength="1" stroke="#fff" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />)}
            </>}
      </svg>
    </span>
  );
}
