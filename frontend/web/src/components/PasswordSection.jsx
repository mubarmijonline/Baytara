import { useEffect, useRef, useState } from 'react';
import { Check } from 'lucide-react';
import { colors } from '../theme/tokens.js';
import { auth as authApi, getLang } from '../lib/api.js';
import { googleSignInBlocked, loadGoogleIdentity } from '../lib/google.js';
import { useAuth } from '../lib/auth.jsx';
import { useI18n } from '../lib/i18n.jsx';

const MIN = 8;

const field = {
  width: '100%', border: '1px solid #e3e6ef', background: colors.surfaceMuted,
  borderRadius: 10, height: 46, padding: '0 14px', fontSize: 14.5, color: colors.ink,
};
const label = { display: 'block', fontSize: 12.5, fontWeight: 700, color: colors.ink, marginBottom: 8 };

// Sets a password, knowing the old one or not. Nothing here can email a reset link, so
// somebody who forgot theirs, or joined with Google and never had one, confirms with the
// Google account linked to this one instead. The server checks either proof.
export default function PasswordSection({ card, heading }) {
  const { user, setPassword } = useAuth();
  const { t } = useI18n();
  const [next, setNext] = useState('');
  const [current, setCurrent] = useState('');
  const [credential, setCredential] = useState('');
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');
  const [clientId, setClientId] = useState('');
  const googleHost = useRef(null);
  const offersGoogle = user.has_google && !googleSignInBlocked();

  useEffect(() => {
    if (!offersGoogle) return undefined;
    let live = true;
    authApi.googleConfig()
      .then((r) => { if (live) setClientId(r.client_id || ''); })
      .catch(() => {});
    return () => { live = false; };
  }, [offersGoogle]);

  // The button is drawn again after a confirmation is used up or refused.
  useEffect(() => {
    if (!clientId || credential) return undefined;
    let live = true;
    loadGoogleIdentity().then(() => {
      if (!live || !googleHost.current) return;
      window.google.accounts.id.initialize({
        client_id: clientId,
        login_hint: user.email,
        callback: (answer) => { setError(''); setCredential(answer.credential); },
      });
      googleHost.current.innerHTML = '';
      window.google.accounts.id.renderButton(googleHost.current, {
        theme: 'outline', size: 'large', shape: 'pill', text: 'continue_with', locale: getLang(),
      });
    }).catch(() => { if (live) setClientId(''); });
    return () => { live = false; };
  }, [clientId, credential, user.email]);

  async function save(event) {
    event.preventDefault();
    setDone(false);
    if (next.length < MIN) { setError(t('profile.passwordShort')); return; }
    if (!credential && !current) {
      setError(t(clientId ? 'profile.passwordNeedsProof' : 'profile.passwordNeedsCurrent'));
      return;
    }
    setError(''); setBusy(true);
    try {
      await setPassword(next, credential ? { credential } : { current_password: current });
      setNext(''); setCurrent(''); setDone(true);
    } catch (e) {
      const code = e.data?.error;
      setError(t(
        code === 'wrong_password' ? 'profile.passwordWrong'
          : code === 'google_account_mismatch' ? 'profile.passwordOtherGoogle'
            : code === 'invalid_google_token' ? 'profile.passwordGoogleAgain'
              : e.status === 422 ? 'profile.passwordShort' : 'profile.passwordError',
      ));
    }
    // A confirmation is for one attempt, good or bad.
    setCredential('');
    setBusy(false);
  }

  return (
    <section style={card} aria-labelledby="password-title">
      <h2 id="password-title" style={heading}>{t('profile.passwordTitle')}</h2>
      <p style={{ margin: '0 0 14px', fontSize: 13.5, color: colors.muted, lineHeight: 1.8 }}>
        {t(user.has_password ? 'profile.passwordBody' : 'profile.passwordBodyNone', { email: user.email })}
      </p>
      <form onSubmit={save} noValidate>
        {/* Tells a password manager which account this belongs to. */}
        <input type="email" autoComplete="username" value={user.email} readOnly hidden />
        <div style={{ display: 'grid', gap: 14, maxWidth: 420 }}>
          <label>
            <span style={label}>{t('profile.passwordNew')}</span>
            <input type={shown ? 'text' : 'password'} autoComplete="new-password" dir="ltr"
              value={next} onChange={(e) => setNext(e.target.value)} style={field} />
          </label>
          {user.has_password && !credential && (
            <label>
              <span style={label}>{t('profile.passwordCurrent')}</span>
              <input type={shown ? 'text' : 'password'} autoComplete="current-password" dir="ltr"
                value={current} onChange={(e) => setCurrent(e.target.value)} style={field} />
            </label>
          )}
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13.5, color: colors.ink2 }}>
            <input type="checkbox" checked={shown} onChange={(e) => setShown(e.target.checked)} />
            {t('auth.showPassword')}
          </label>
          {clientId && !credential && (
            <div>
              <p style={{ margin: '0 0 10px', fontSize: 13.5, color: colors.muted, lineHeight: 1.8 }}>
                {t(user.has_password ? 'profile.passwordForgot' : 'profile.passwordConfirm')}
              </p>
              <div ref={googleHost} style={{ minHeight: 44, colorScheme: 'light' }} />
            </div>
          )}
          {credential && (
            <p role="status" style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 7, color: '#1a7f4b', fontSize: 13.5, fontWeight: 600 }}>
              <Check size={16} aria-hidden="true" /> {t('profile.passwordConfirmed')}
            </p>
          )}
        </div>
        {error && <p role="alert" style={{ color: '#b3261e', fontSize: 13.5, margin: '12px 0 0' }}>{error}</p>}
        {done && <p role="status" style={{ color: '#1a7f4b', fontSize: 13.5, margin: '12px 0 0' }}>{t('profile.passwordDone')}</p>}
        <button type="submit" disabled={busy}
          style={{ marginTop: 16, background: colors.accent, color: '#fff', fontSize: 14.5, fontWeight: 700, padding: '13px 24px', borderRadius: 10, border: 'none', cursor: 'pointer' }}>
          {busy ? t('common.loading') : t('profile.passwordSave')}
        </button>
      </form>
    </section>
  );
}
