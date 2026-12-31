import { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { colors } from '../theme/tokens.js';
import { useAuth } from '../lib/auth.jsx';
import { useI18n } from '../lib/i18n.jsx';
import { auth as authApi, getLang } from '../lib/api.js';
import { googleSignInBlocked, loadGoogleIdentity } from '../lib/google.js';
import { isEmail, normalizeMobile } from '../lib/validate.js';
import PhoneField from '../components/PhoneField.jsx';

export default function Auth() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const requestedNext = params.get('next') || '/dashboard';
  const next = requestedNext.startsWith('/') && !requestedNext.startsWith('//') ? requestedNext : '/dashboard';
  const { login, register, loginWithGoogle } = useAuth();
  const { t } = useI18n();
  // ?mode=signup opens on the sign-up form, for links that invite someone to join.
  const [mode, setMode] = useState(params.get('mode') === 'signup' ? 'signup' : 'login');
  const isSignup = mode === 'signup';
  const title = isSignup ? t('auth.titleSignUp') : t('auth.titleSignIn');
  const [showPassword, setShowPassword] = useState(false);
  const authPerks = [t('auth.perk1'), t('auth.perk2'), t('auth.perk3')];
  const [f, setF] = useState({ name: '', email: '', phone: '', password: '' });
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // Set by a device-limit refusal: the token it carried, any request already waiting, and
  // what became of asking. Someone the cap keeps out of every device can ask from here,
  // since they cannot reach the request inside the account (client, 2026-12-19).
  const [limit, setLimit] = useState(null);
  const [resetReason, setResetReason] = useState('');
  const [googleClientId, setGoogleClientId] = useState('');
  const googleHost = useRef(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  // A signed-in student with no phone cannot watch anything (the number is burned
  // into the video watermark), so send them straight to the profile step and come
  // back here-ward afterwards.
  const goAfterAuth = (user) => navigate(
    user && !user.phone ? `/dashboard/profile?next=${encodeURIComponent(next)}` : next
  );

  function showError(e) {
    const code = e.data && e.data.error;
    setLimit(code === 'device_limit_reached' && e.data.request_token
      ? { token: e.data.request_token, state: e.data.reset_request ? 'sent' : 'ask' }
      : null);
    setErr(
      code === 'device_limit_reached' ? t('devices.limitReached')
      : code === 'account_disabled' ? t('auth.errDisabled')
      : code === 'too_many_requests' ? t('auth.errTooMany')
      : code === 'google_not_configured' ? t('auth.errGoogleOff')
      : code === 'invalid_google_token' ? t('auth.errGoogleToken')
      : e.status === 401 ? t('auth.errCredentials')
      : e.status === 409 ? t('auth.errEmailTaken')
      : e.status === 422 ? t('auth.errInvalid')
      : t('auth.errGeneric')
    );
    setBusy(false);
  }

  async function submit() {
    // Checked here as well as on the server: a rejected signup that only says
    // "check your details" leaves people guessing which field is wrong.
    if (!isEmail(f.email)) { setErr(t('validation.email')); return; }
    if (isSignup && !normalizeMobile(f.phone)) { setErr(t('validation.phone')); return; }

    setErr(''); setLimit(null); setBusy(true);
    try {
      const user = isSignup
        ? await register(f.name, f.email, f.password, normalizeMobile(f.phone))
        : await login(f.email, f.password);
      goAfterAuth(user);
    } catch (e) {
      showError(e);
    }
  }

  // Google sign-in is available only once the API reports a client id.
  useEffect(() => {
    if (googleSignInBlocked()) return;
    let live = true;
    authApi.googleConfig()
      .then((r) => { if (live) setGoogleClientId(r.client_id || ''); })
      .catch(() => {});
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!googleClientId) return;
    let live = true;
    loadGoogleIdentity().then(() => {
      if (!live || !googleHost.current) return;
      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: async ({ credential }) => {
          setErr(''); setBusy(true);
          try {
            goAfterAuth(await loginWithGoogle(credential));
          } catch (e) {
            showError(e);
          }
        },
      });
      googleHost.current.innerHTML = '';  // renderButton appends; don't stack on re-render
      window.google.accounts.id.renderButton(googleHost.current, {
        theme: 'outline', size: 'large', shape: 'pill', width: 340, locale: getLang(),
        text: isSignup ? 'signup_with' : 'signin_with',
      });
    }).catch(() => { if (live) setGoogleClientId(''); });
    return () => { live = false; };
  }, [googleClientId, isSignup]);

  async function askReset() {
    setBusy(true);
    try {
      await authApi.deviceResetRequest({ request_token: limit.token, reason: resetReason });
      setLimit({ ...limit, state: 'sent' });
    } catch (e) {
      const code = e.data && e.data.error;
      setLimit({ ...limit, state: code === 'not_at_limit' ? 'free' : code === 'invalid_request_token' ? 'expired' : 'ask' });
      if (code !== 'not_at_limit' && code !== 'invalid_request_token') setErr(t('auth.errGeneric'));
    }
    setBusy(false);
  }

  const resetPanel = limit && (
    <div data-testid="device-reset" style={{ background: colors.surfaceAlt, borderRadius: 12, padding: 14, marginBottom: 14, fontSize: 14, lineHeight: 1.8 }}>
      {limit.state === 'ask' && (
        <>
          <p style={{ margin: '0 0 10px' }}>{t('devices.resetAsk')}</p>
          <input value={resetReason} onChange={(e) => setResetReason(e.target.value)} maxLength={500}
            placeholder={t('devices.resetReason')}
            style={{ width: '100%', border: '1px solid #ddd', borderRadius: 10, padding: '10px 12px', fontSize: 14, marginBottom: 10 }} />
          <button type="button" onClick={askReset} disabled={busy}
            style={{ width: '100%', border: `1.5px solid ${colors.accent}`, background: '#fff', color: colors.accent, borderRadius: 10, padding: 11, fontWeight: 800, fontSize: 14.5, cursor: 'pointer' }}>
            {t('devices.resetSend')}
          </button>
        </>
      )}
      {limit.state === 'sent' && <p role="status" style={{ margin: 0, fontWeight: 700 }}>{t('devices.resetSent')}</p>}
      {limit.state === 'free' && <p role="status" style={{ margin: 0, fontWeight: 700 }}>{t('devices.resetFree')}</p>}
      {limit.state === 'expired' && <p role="status" style={{ margin: 0 }}>{t('devices.resetExpired')}</p>}
    </div>
  );

  const tab = (active, label, onClick) => (
    <button
      onClick={onClick}
      style={{
        flex: 1,
        border: 'none',
        borderRadius: 9,
        padding: 11,
        fontSize: 15,
        fontWeight: 800,
        cursor: 'pointer',
        background: active ? '#fff' : 'transparent',
        color: active ? colors.ink : colors.muted,
      }}
    >
      {label}
    </button>
  );

  const field = (label, input) => (
    <div style={{ marginBottom: 16 }}>
      <label style={{ display: 'block', fontSize: 14, fontWeight: 700, marginBottom: 8 }}>{label}</label>
      {input}
    </div>
  );

  const inputStyle = {
    width: '100%',
    border: '1px solid #ddd',
    borderRadius: 12,
    padding: '14px 16px',
    fontSize: 15,
    outline: 'none',
  };

  return (
    <div className="grid-collapse-2" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', minHeight: 620 }}>
      {/* Left panel */}
      <div
        className="hide-md"
        style={{
          background: 'linear-gradient(150deg,#1E2A5E,#16255C)',
          color: '#fff',
          padding: 60,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          position: 'relative',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            position: 'absolute',
            top: -80,
            left: -60,
            width: 300,
            height: 300,
            background: 'radial-gradient(circle, rgba(48,72,160,.4), transparent 70%)',
            filter: 'blur(20px)',
          }}
        />
        <div style={{ position: 'relative' }}>
          <div style={{ fontWeight: 800, fontSize: 30, marginBottom: 26 }}>
            {t('auth.brand')}<span style={{ color: colors.accent }}>.</span>
          </div>
          <h2 style={{ fontSize: 34, fontWeight: 900, lineHeight: 1.3, margin: '0 0 18px' }}>
            {t('auth.heroTitle')}
          </h2>
          <p style={{ fontSize: 17, color: '#c9c9dc', lineHeight: 1.7, margin: '0 0 30px', maxWidth: 380 }}>
            {t('auth.heroBody')}
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {authPerks.map((p) => (
              <div key={p} style={{ display: 'flex', alignItems: 'center', gap: 12, fontSize: 15 }}>
                <span
                  style={{
                    width: 26,
                    height: 26,
                    borderRadius: '50%',
                    background: colors.accent,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontWeight: 900,
                    flex: 'none',
                  }}
                >
                  ✓
                </span>{' '}
                {p}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Form */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 50 }}>
        <div style={{ width: '100%', maxWidth: 380 }}>
          <div style={{ display: 'flex', background: colors.surfaceAlt, borderRadius: 12, padding: 5, marginBottom: 28 }}>
            {tab(!isSignup, t('auth.tabSignIn'), () => setMode('login'))}
            {tab(isSignup, t('auth.tabSignUp'), () => setMode('signup'))}
          </div>
          <h2 style={{ fontSize: 24, fontWeight: 900, margin: '0 0 22px' }}>{title}</h2>
          {isSignup && field(t('auth.fullName'), <input placeholder={t('auth.fullNamePlaceholder')} style={inputStyle} value={f.name} onChange={set('name')} />)}
          {field(t('auth.email'), <input type="email" inputMode="email" placeholder="you@email.com" style={inputStyle} value={f.email} onChange={set('email')} />)}
          {isSignup && field(t('auth.phone'),
            <>
              <PhoneField id="signup-phone" defaultValue={f.phone}
                onChange={(value) => setF((current) => ({ ...current, phone: value }))} />
              <div style={{ fontSize: 12, color: colors.muted, marginTop: 6, lineHeight: 1.7 }}>{t('auth.phoneHint')}</div>
            </>)}
          {field(t('auth.password'),
            // The eye shows what was typed, so a long password can be checked before sending.
            <div style={{ position: 'relative' }}>
              <input type={showPassword ? 'text' : 'password'} placeholder="••••••••"
                autoComplete={isSignup ? 'new-password' : 'current-password'}
                style={{ ...inputStyle, paddingInlineEnd: 52 }} value={f.password} onChange={set('password')}
                onKeyDown={(e) => e.key === 'Enter' && submit()} />
              <button type="button" className="auth-eye" onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                aria-pressed={showPassword} title={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                style={{ position: 'absolute', insetInlineEnd: 4, top: '50%', transform: 'translateY(-50%)',
                  width: 44, height: 44, border: 'none', background: 'transparent', borderRadius: 10,
                  cursor: 'pointer', color: colors.muted, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                {showPassword ? (
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                    <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                    <path d="M14.12 14.12a3 3 0 1 1-4.24-4.24" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                ) : (
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>)}
          {err && <div role="alert" style={{ color: colors.accent, fontWeight: 700, fontSize: 14, marginBottom: 12 }}>{err}</div>}
          {resetPanel}
          <button
            onClick={submit}
            disabled={busy}
            style={{
              width: '100%',
              background: colors.accent,
              border: 'none',
              borderRadius: 12,
              color: '#fff',
              fontSize: 16,
              fontWeight: 800,
              padding: 15,
              cursor: 'pointer',
              marginBottom: 18,
              opacity: busy ? 0.6 : 1,
            }}
          >
            {busy ? '…' : title}
          </button>
          {googleClientId && (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18, color: colors.muted2, fontSize: 13 }}>
                <span style={{ flex: 1, height: 1, background: '#eee' }} /> {t('auth.or')} <span style={{ flex: 1, height: 1, background: '#eee' }} />
              </div>
              <div ref={googleHost} data-testid="google-signin" style={{ display: 'flex', justifyContent: 'center' }} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
