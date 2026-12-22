// "Free lectures for verified veterinarians" (client, 2026-12-21): full-length lectures that
// cost nothing but need a verified vet. They are the videos whose tier is vet_free; an admin
// files one there by choosing "free for verified vets". Shown on the library and, since the
// client asked for it as promotion (2026-12-22), as a spotlight on the home page.
import { Link } from 'react-router-dom';
import { isAuthed } from '../lib/api.js';
import { useAuth } from '../lib/auth.jsx';
import { colors } from '../theme/tokens.js';

export const LECTURES = 'vet_free';
export const LECTURES_PATH = `/videos?access_type=${LECTURES}`;

/** "Verify to watch them free", for anyone not verified yet. Signing in comes first. */
export function VerifyForLectures({ t, onDark = false }) {
  const { user } = useAuth();
  if (user?.is_baytarian) return null;
  const to = isAuthed() ? '/pricing' : `/auth?next=${encodeURIComponent(LECTURES_PATH)}`;
  return (
    <Link to={to} data-testid="vet-lectures-verify"
      style={{ display: 'inline-block', marginTop: 12, background: onDark ? colors.gold : colors.accent,
        color: onDark ? colors.ink : '#fff', padding: '10px 18px', borderRadius: 10, fontWeight: 800,
        fontSize: 14, textDecoration: 'none' }}>
      {t('video.vetLecturesVerify')}
    </Link>
  );
}
