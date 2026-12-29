// The browser half of Meta tracking (milestone 54). The server half, and the reasons, are in
// backend/app/services/meta_events.py.
//
// Off unless the site setting `meta_tracking` is "on", the same switch that changes the
// privacy policy, or this browser opened the site with ?meta_test=TEST1234 to try it. The
// decision is kept in a cookie because the server follows it too: no cookie, nothing sent.
import { getToken } from './api.js';

const PIXEL_ID = import.meta.env.VITE_META_PIXEL_ID || '2627683554410607';
const COOKIE = 'baytara_meta';
const FIRED_KEY = 'baytara_meta_fired';

let started = false;
let loaded = Promise.resolve();

const readCookie = () => (document.cookie.match(/(?:^|; )baytara_meta=([^;]*)/) || [])[1] || '';
const writeCookie = (value) => {
  document.cookie = `${COOKIE}=${value}; path=/; SameSite=Lax${window.location.protocol === 'https:' ? '; Secure' : ''}${value ? '' : '; max-age=0'}`;
};

/** The Meta test code this browser is using, or ''. ?meta_test=off ends it. */
export function testCode() {
  const asked = new URLSearchParams(window.location.search).get('meta_test');
  if (asked && /^TEST\d{1,12}$/.test(asked)) writeCookie(asked);
  else if (asked) writeCookie('');
  const current = readCookie();
  return current.startsWith('TEST') ? current : '';
}

/** Decide for this browser, and load the pixel if it is to be used. */
export function startMeta(trackingOn) {
  const test = testCode();
  const allowed = Boolean(test) || (trackingOn && !navigator.globalPrivacyControl);
  if (!allowed) {
    if (readCookie()) writeCookie('');
    return false;
  }
  if (!test) writeCookie('on');
  if (!started) {
    started = true;
    /* eslint-disable */
    const n = window.fbq = window._fbq = window.fbq || function () {
      n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments);
    };
    if (!n.queue) { n.push = n; n.loaded = true; n.version = '2.0'; n.queue = []; }
    /* eslint-enable */
    // Page views are sent from here on every route, so Meta's own guess is turned off, and so
    // is its reading of buttons and page text.
    window.fbq.disablePushState = true;
    window.fbq('set', 'autoConfig', false, PIXEL_ID);
    window.fbq('init', PIXEL_ID);
    loaded = new Promise((resolve) => {
      const script = document.createElement('script');
      script.async = true;
      script.src = 'https://connect.facebook.net/en_US/fbevents.js';
      // Until the pixel has set its _fbp cookie, which the server reads to match the visit.
      // Blocked or slow, the server reports without it.
      const wait = setInterval(() => {
        if (!/(?:^|; )_fbp=/.test(document.cookie)) return;
        clearInterval(wait);
        resolve();
      }, 100);
      const giveUp = () => { clearInterval(wait); resolve(); };
      script.onerror = giveUp;
      setTimeout(giveUp, 3000);
      document.head.appendChild(script);
    });
  }
  return true;
}

function fire({ name, id, custom, params }) {
  window.fbq?.(custom ? 'trackCustom' : 'track', name, params || {}, { eventID: id });
}

/** Repeat in the browser what the server just sent, once per event id: reloading the payment
 *  page must not look like another sale. */
export function fireServerEvents(track) {
  if (!started || !Array.isArray(track)) return;
  let fired = [];
  try { fired = JSON.parse(localStorage.getItem(FIRED_KEY)) || []; } catch { /* start again */ }
  for (const event of track) {
    if (!event?.id || fired.includes(event.id)) continue;
    fire(event);
    fired.push(event.id);
  }
  try { localStorage.setItem(FIRED_KEY, JSON.stringify(fired.slice(-50))); } catch { /* private mode */ }
}

const newId = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);

function report(name, params, extra = {}) {
  if (!started) return;
  const id = newId();
  const url = window.location.origin + window.location.pathname;
  fire({ name, id, params });
  loaded.then(() => fetch('/api/v1/meta/events', {
    method: 'POST',
    keepalive: true,
    headers: { 'Content-Type': 'application/json', ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}) },
    body: JSON.stringify({ name, id, url, ...extra }),
  })).catch(() => { /* tracking never disturbs the page */ });
}

export const pageView = () => report('PageView');

export function viewContent(course) {
  if (!course?.id) return;
  report('ViewContent', {
    content_ids: [`course-${course.id}`], content_type: 'product', content_name: course.title,
    value: Number(course.price) || 0, currency: 'EGP',
  }, { course_id: course.id });
}

// Announced by the API client rather than called from it, so api.js depends on nothing here.
if (typeof window !== 'undefined') {
  window.addEventListener('baytara:track', (event) => fireServerEvents(event.detail));
}
