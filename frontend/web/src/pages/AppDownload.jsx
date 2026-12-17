// /app: where "Download the app" leads (client, 2026-12-17).
//
// One page, three faces. An Android phone sees Google Play first and only, and the QR code's
// link (/app?go=1) takes it straight to the store. An iPhone sees the App Store badge marked
// "coming soon" with the honest alternative, the website in Safari, because the iOS app is
// not published yet. A computer sees both badges and a QR code to scan with a phone.
import { useEffect, useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Container } from '../components/Primitives.jsx';
import { useI18n } from '../lib/i18n.jsx';

export const PLAY_URL = 'https://play.google.com/store/apps/details?id=app.baytara.app';

/** 'android' | 'ios' | 'desktop', from the browser. iPadOS reports a Mac, so touch decides. */
export function devicePlatform(nav = typeof navigator === 'undefined' ? {} : navigator) {
  const ua = nav.userAgent || '';
  if (/Android/i.test(ua)) return 'android';
  if (/iPhone|iPad|iPod/i.test(ua)) return 'ios';
  if (/Macintosh/i.test(ua) && (nav.maxTouchPoints || 0) > 1) return 'ios';
  return 'desktop';
}

const playIcon = (
  <svg viewBox="0 0 24 26" width="28" height="30" aria-hidden="true">
    <path fill="#00A0FF" d="M1.2.6C.9.9.8 1.4.8 2v21.4c0 .6.1 1.1.4 1.4l12.1-12.1z" />
    <path fill="#00F076" d="M1.2.6l12.1 12.1 4.1-4.1L3.2.5C2.4.05 1.7.1 1.2.6z" />
    <path fill="#FF3A44" d="M1.2 24.8c.5.5 1.2.55 2 .1l14.2-8.1-4.1-4.1z" />
    <path fill="#FFD500" d="M17.4 8.6l-4.1 4.1 4.1 4.1 4.6-2.6c1.4-.8 1.4-2.2 0-3z" />
  </svg>
);

const appleIcon = (
  <svg viewBox="0 0 17 20" width="25" height="30" aria-hidden="true">
    <path fill="#fff" d="M14.1 10.6c0-2.6 2.1-3.8 2.2-3.9-1.2-1.8-3.1-2-3.7-2-1.6-.2-3.1.9-3.9.9-.8 0-2-.9-3.4-.9C3.6 4.8 2 5.8 1 7.4c-1.9 3.2-.5 8 1.3 10.6.9 1.3 1.9 2.7 3.3 2.7 1.3-.1 1.8-.9 3.4-.9s2 .9 3.4.8c1.4 0 2.3-1.3 3.2-2.6 1-1.5 1.4-2.9 1.4-3-.1 0-2.8-1.1-2.9-4.4zM11.6 3c.7-.9 1.2-2 1.1-3.1-1 0-2.3.7-3 1.5-.7.8-1.2 1.9-1.1 3.1 1.1.1 2.3-.6 3-1.5z" />
  </svg>
);

function StoreBadge({ href, icon, small, big, soon }) {
  const body = (
    <>
      {icon}
      <span className="app-badge-text">
        <small>{small}</small>
        <b>{big}</b>
      </span>
      {soon && <span className="app-badge-soon">{soon}</span>}
    </>
  );
  // A badge for a store the app is not in yet is not a link: nothing to open.
  return href ? (
    <a className="app-badge" href={href} target="_blank" rel="noopener noreferrer">{body}</a>
  ) : (
    <span className="app-badge app-badge-disabled" aria-disabled="true">{body}</span>
  );
}

export default function AppDownload() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const platform = useMemo(() => devicePlatform(), []);

  // Scanned from the QR code on an Android phone: straight to the store, no extra tap.
  useEffect(() => {
    if (platform === 'android' && params.get('go') === '1') window.location.replace(PLAY_URL);
  }, [platform, params]);

  const play = (
    <StoreBadge href={PLAY_URL} icon={playIcon} small={t('app.playSmall')} big="Google Play" />
  );
  const appStore = (
    <StoreBadge icon={appleIcon} small={t('app.appStoreSmall')} big="App Store" soon={t('app.soon')} />
  );

  return (
    <main className="app-page">
      <Container>
        <section className="app-hero">
          <div className="app-hero-copy">
            <img src="/brand/icon-192.png" alt="" width="64" height="64" className="app-hero-icon" />
            <h1>{t('app.title')}</h1>
            <p className="app-hero-lead">{t('app.lead')}</p>

            <div className="app-badges">
              {platform !== 'ios' && play}
              {platform !== 'android' && appStore}
            </div>

            {platform === 'ios' && (
              <div className="app-note">
                <p>{t('app.iosNote')}</p>
                <Link to="/auth" className="app-note-cta">{t('app.iosCta')}</Link>
              </div>
            )}

            {platform === 'desktop' && (
              <div className="app-qr">
                <img src="/brand/app/qr.svg" alt={t('app.qrAlt')} width="120" height="120" />
                <div>
                  <b>{t('app.qrTitle')}</b>
                  <span>{t('app.qrBody')}</span>
                </div>
              </div>
            )}
          </div>

          <div className="app-hero-phones" aria-hidden="true">
            <div className="app-phone app-phone-back">
              <img src="/brand/app/courses.webp" alt="" loading="lazy" />
            </div>
            <div className="app-phone app-phone-front">
              <img src="/brand/app/home.webp" alt="" />
            </div>
          </div>
        </section>
      </Container>
    </main>
  );
}
