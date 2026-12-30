// What vets said about a course (client, 2026-12-30): one quote under the pay button, all of
// them lower on the page, and the same card on the home page. Written in the admin under
// Settings > Homepage. They have no star rating because nobody gave one: rated reviews by
// enrolled learners are ReviewList.
import { Quote, Stethoscope } from 'lucide-react';
import { colors } from '../theme/tokens.js';
import { useI18n } from '../lib/i18n.jsx';
import { useSiteSettings } from '../lib/site-settings.jsx';

const SECTION_ID = 'vet-testimonials';

// The server already leaves unpublished ones out; the admin's live preview does not.
const published = (item) => item?.quote && item.published !== false;

export function useCourseTestimonials(courseId) {
  const { testimonials } = useSiteSettings();
  return (testimonials || []).filter((item) => published(item) && item.courses?.includes(courseId));
}

export function useHomeTestimonials() {
  const { testimonials } = useSiteSettings();
  return (testimonials || []).filter((item) => published(item) && item.home !== false);
}

function Author({ item }) {
  return (
    <figcaption style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      <span aria-hidden="true" style={{ width: 36, height: 36, flex: 'none', borderRadius: '50%', display: 'grid', placeItems: 'center', background: colors.accentSoft, color: colors.accent }}>
        <Stethoscope size={18} />
      </span>
      <span style={{ minWidth: 0 }}>
        {item.name && <span style={{ display: 'block', fontSize: 14, fontWeight: 700, color: colors.ink }}>{item.name}</span>}
        {item.role && <span style={{ display: 'block', fontSize: 12.5, color: colors.muted, lineHeight: 1.6 }}>{item.role}</span>}
      </span>
    </figcaption>
  );
}

export function TestimonialCard({ item }) {
  return (
    <figure style={{ background: colors.surface, border: `1px solid ${colors.line}`, borderRadius: 16, padding: 22, margin: 0, display: 'flex', flexDirection: 'column', gap: 14 }}>
      <Quote size={20} aria-hidden="true" fill="currentColor" style={{ color: colors.gold, flex: 'none' }} />
      <blockquote dir="auto" style={{ margin: 0, flex: 1, fontSize: 15, lineHeight: 1.9, color: colors.ink2 }}>{item.quote}</blockquote>
      <Author item={item} />
    </figure>
  );
}

/** One quote, right under the pay button, and the way to the rest. */
export function TestimonialStrip({ courseId, style }) {
  const { t } = useI18n();
  const items = useCourseTestimonials(courseId);
  if (!items.length) return null;
  return (
    <div data-testid="testimonial-strip" style={{ background: colors.surfaceMuted, border: `1px solid ${colors.line}`, borderRadius: 12, padding: 16, ...style }}>
      <figure style={{ margin: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <blockquote dir="auto" style={{ margin: 0, fontSize: 14, lineHeight: 1.85, color: colors.ink2 }}>{items[0].quote}</blockquote>
        <Author item={items[0]} />
      </figure>
      {items.length > 1 && (
        <a href={`#${SECTION_ID}`} style={{ display: 'flex', alignItems: 'center', minHeight: 44, marginBottom: -10, fontSize: 13.5, fontWeight: 700, color: colors.accent }}>
          {t('testimonials.readAll', { n: items.length })}
        </a>
      )}
    </div>
  );
}

export default function CourseTestimonials({ courseId }) {
  const { t } = useI18n();
  const items = useCourseTestimonials(courseId);
  if (!items.length) return null;
  return (
    <section id={SECTION_ID} style={{ scrollMarginTop: 96 }}>
      <h2 style={{ margin: '0 0 14px', fontSize: 20, fontWeight: 700, color: colors.utilityBar }}>{t('testimonials.title')}</h2>
      <div className={items.length > 1 ? 'grid-2' : undefined}>
        {items.map((item) => <TestimonialCard key={item.quote} item={item} />)}
      </div>
    </section>
  );
}
