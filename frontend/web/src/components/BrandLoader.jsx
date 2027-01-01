// The Baytara mark as a loading sign, the same movement as in the app
// (mobile_app/lib/core/design/brand_loader.dart): the mark is an open book whose pages make an
// animal's face, so the pages swing open from the spine, the face comes in piece by piece, a gold
// light crosses it, and the book closes again. All of it is CSS (theme/global.css), so it goes on
// moving while the page is busy. Each page is half of the same drawing.
import { useId } from 'react';
import { BOOK, FACE } from '../lib/brandMark.js';

function Mark({ fill }) {
  return (
    <svg viewBox="0 0 100 100" fill={fill}>
      <path d={BOOK} fillRule="evenodd" />
      {FACE.map((d, i) => <path key={d.slice(0, 16)} className={`brand-face brand-face-${i}`} d={d} fillRule="evenodd" />)}
    </svg>
  );
}

export default function BrandLoader({ size = 56, color = '#3048A0' }) {
  const id = useId();
  return (
    <span className="brand-loader" style={{ width: size, height: size }} aria-hidden="true">
      <span className="brand-page brand-page-left"><Mark fill={color} /></span>
      <span className="brand-page brand-page-right"><Mark fill={color} /></span>
      <svg className="brand-shine" viewBox="0 0 100 100">
        <defs>
          <mask id={`${id}m`}><path d={BOOK} fill="#fff" fillRule="evenodd" />{FACE.map((d) => <path key={d.slice(0, 16)} d={d} fill="#fff" fillRule="evenodd" />)}</mask>
          <linearGradient id={`${id}g`} x1="0" y1="0" x2="1" y2=".35"><stop stopColor="#E9BE43" stopOpacity="0" /><stop offset=".5" stopColor="#E9BE43" /><stop offset="1" stopColor="#E9BE43" stopOpacity="0" /></linearGradient>
        </defs>
        <g mask={`url(#${id}m)`}><rect className="brand-light" x="-60" y="-10" width="60" height="120" fill={`url(#${id}g)`} /></g>
      </svg>
    </span>
  );
}
