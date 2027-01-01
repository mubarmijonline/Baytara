import { useEffect, useRef, useState } from 'react';
import { Link, useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { Check, LockKeyhole } from 'lucide-react';
import PageLoader from '../components/PageLoader.jsx';
import PaymentBadges from '../components/PaymentBadges.jsx';
import PaymentSeal from '../components/PaymentSeal.jsx';
import { webapi, auth } from '../lib/api.js';
import { useAuth } from '../lib/auth.jsx';
import { useI18n } from '../lib/i18n.jsx';
import { toast } from '../lib/toast.jsx';

export default function Buy() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const [sp] = useSearchParams();
  const isBundle = sp.get('type') === 'bundle';
  // `?go=1` turns this page into a direct payment link: the student taps a link in
  // WhatsApp and lands on the gateway, without a second tap here. The course and the price
  // are still painted first, so a slow gateway leaves them looking at what they are about
  // to pay for rather than at a blank page.
  //
  // It is a link for OUTSIDE the app on purpose. The iOS app offers no purchase and no
  // link to one (mobile_app/lib/features/payments/data/purchase_availability.dart);
  // WhatsApp, email and the website are where Apple has no say, and where this audience
  // already is.
  const auto = sp.get('go') === '1';
  const kind = isBundle ? 'bundle' : (sp.get('kind') === 'renewal' ? 'renewal' : 'enroll');
  const { user, loading } = useAuth();
  const { t } = useI18n();
  const [item, setItem] = useState(null);       // display item (course or bundle)
  const [target, setTarget] = useState(null);   // {kind, course_id|bundle_id}
  const [price, setPrice] = useState(null);      // server-quoted amount
  // Outside Egypt the price is in dollars and Kashier takes its value in pounds, so the
  // buyer is told both before paying: the pounds are what the bank statement will say.
  const [money, setMoney] = useState({ currency: '', charge: null });
  // The code is a string the server judges. Nothing here computes a discount: the figures
  // below are whatever /payment/quote answered, and checkout recomputes them again.
  const [code, setCode] = useState('');
  const [promo, setPromo] = useState(null);     // { code, kind, value } once accepted
  const [discount, setDiscount] = useState(0);
  const [promoError, setPromoError] = useState('');
  const [checking, setChecking] = useState(false);
  const [state, setState] = useState('idle');    // idle | working | error | done
  // Fires the automatic checkout exactly once. A state check is not enough on its own:
  // React runs effects twice on mount in development, and both runs would see `idle` and
  // open two payments against one link.
  const started = useRef(false);
  const [msg, setMsg] = useState('');

  useEffect(() => {
    // The sign-in round trip has to carry `go` too, or a link sent to someone who is not
    // signed in loses the one thing that made it direct.
    const params = new URLSearchParams();
    if (isBundle) params.set('type', 'bundle');
    if (kind === 'renewal') params.set('kind', 'renewal');
    if (auto) params.set('go', '1');
    const query = params.toString();
    const back = `/buy/${slug}${query ? `?${query}` : ''}`;
    if (!loading && !user) { navigate(`/auth?next=${encodeURIComponent(back)}`); return; }
    if (!user) return;
    const load = isBundle
      ? webapi.bundle(slug).then((r) => { setItem(r.bundle); return { kind: 'bundle', bundle_id: r.bundle.id }; })
      : webapi.course(slug).then((r) => { setItem(r.course); return { kind, course_id: r.course.id }; });
    load.then((tg) => {
      setTarget(tg);
      return auth.quote(tg).then(applyQuote).catch((e) => {
        const er = e.data && e.data.error;
        if (er === 'needs_baytarian') { toast.error(t('lock.needs_baytarian')); navigate('/pricing'); }
        else if (er === 'already_enrolled' || er === 'already_entitled') { setState('done'); setMsg('already'); }
        else if (er === 'coming_soon') { setState('error'); setMsg(t('pay.err.coming_soon')); }
        else if (er === 'rate_unavailable') { setState('error'); setMsg(t('pay.rateUnavailable')); }
      });
    }).catch(() => setMsg(t(isBundle ? 'pay.err.bundle' : 'pay.err.course')));
  }, [slug, user, loading, navigate, isBundle, kind, auto, t]);

  const isPaid = item ? (isBundle ? true : (item.is_paid ?? Number(item.price) > 0)) : false;

  // Every figure on this page comes from here. final_amount is the list price when there is
  // no code, so one reader serves the plain quote and the discounted one.
  function applyQuote(q) {
    setPrice(q.final_amount ?? q.expected_amount);
    setMoney({ currency: q.currency || '', charge: q.charge_amount ?? null });
  }

  async function enrollFree() {
    setState('working'); setMsg('');
    try { await auth.enroll(item.id); setState('done'); setMsg('enrolled'); }
    catch (e) {
      const er = e.data && e.data.error;
      if (e.status === 409) { setState('done'); setMsg('already'); }
      else { setState('error'); setMsg(er === 'instructors_only' ? t('lock.instructors_only') : t('pay.err.enroll')); }
    }
  }

  async function applyCode() {
    const entered = code.trim();
    if (!entered || !target) return;
    setChecking(true); setPromoError('');
    try {
      const r = await auth.quote({ ...target, code: entered });
      if (r.promo_error) {
        setPromo(null); setDiscount(0);
        setPromoError(t(`promo.err.${r.promo_error}`));
      } else {
        setPromo(r.promo); setDiscount(Number(r.discount) || 0);
        applyQuote(r);
        toast.success(t('promo.applied'));
      }
    } catch {
      setPromoError(t('promo.err.generic'));
    } finally { setChecking(false); }
  }

  function clearCode() {
    setCode(''); setPromo(null); setDiscount(0); setPromoError('');
    if (target) auth.quote(target).then(applyQuote).catch(() => {});
  }

  async function payNow() {
    setState('working'); setMsg('');
    try {
      const r = await auth.checkout({ ...target, code: promo ? code.trim() : undefined });
      window.location.href = r.url;
    } catch (e) {
      const er = e.data && e.data.error;
      if (er === 'already_enrolled' || er === 'already_entitled') { setState('done'); setMsg('already'); return; }
      setState('error');
      setMsg(er === 'needs_baytarian' ? t('lock.needs_baytarian')
        : (er || '').startsWith('promo_') ? t(`promo.err.${er}`)
        : er === 'rate_unavailable' ? t('pay.rateUnavailable')
        : ['gateway_not_configured', 'coming_soon', 'gateway_error'].includes(er) ? t(`pay.err.${er}`)
        : t('pay.err.start'));
      if (er === 'needs_baytarian') navigate('/pricing');
    }
  }

  // Back from Kashier with the browser's own button: the page returns exactly as it was left,
  // still "opening the payment page", with nothing happening behind it.
  useEffect(() => {
    const back = (event) => { if (event.persisted) setState((now) => (now === 'working' ? 'idle' : now)); };
    window.addEventListener('pageshow', back);
    return () => window.removeEventListener('pageshow', back);
  }, []);

  // The page is replaced by one short message, and the button that did it is at the bottom of a
  // phone's screen: without this the message would be above, out of sight.
  useEffect(() => { if (state === 'working' || state === 'done') window.scrollTo({ top: 0, behavior: 'instant' }); }, [state]);

  // The direct link's one job. Deliberately after the quote rather than on page load: the
  // amount comes from the server, and sending someone to pay before we know what they owe
  // is how a price on a shared link and a price at the gateway end up different.
  useEffect(() => {
    if (!auto || started.current) return;
    if (state !== 'idle' || !item || !isPaid || price == null) return;
    started.current = true;
    payNow();
  });

  if (!item && !msg) return <PageLoader page />;
  if (!item) {
    return (
      <div className="pay-page"><section className="pay-receipt"><div className="pay-weave" aria-hidden="true" />
        <div className="pay-status" role="status"><PaymentSeal state="failed" /><h1>{msg}</h1></div>
        <div className="pay-actions"><Link className="pay-button" to="/courses">{t('receipt.courses')}</Link></div>
      </section></div>
    );
  }

  const total = price != null ? price : Number(item.price || 0);
  const code3 = money.currency || item.currency || 'EGP';
  const abroad = code3 === 'USD';
  const currency = code3 === 'EGP' ? t('common.egp') : code3;
  const amount = (value) => `${Number(value).toLocaleString('en-US')} ${currency}`;
  const image = item.image;
  const facts = isBundle
    ? [item.courses?.length ? t('pay.bundleItems', { n: item.courses.length }) : null]
    : [
      item.access_days ? t('course.includes.days', { n: item.access_days }) : t('access.lifetime'),
      item.lessons_count > 0 ? (item.video_minutes >= 60
        ? t('course.includes.lessons', { n: item.lessons_count, m: Math.round(item.video_minutes / 60) })
        : t('course.includes.lessonsMinutes', { n: item.lessons_count, m: item.video_minutes || 0 })) : null,
      item.has_certificate ? t('course.includes.certificate') : null,
      t('course.includes.devices'),
    ];

  // Going to the gateway, or nothing left to pay: one thing to say, so one thing on the page.
  if (state === 'done' || (state === 'working' && isPaid)) {
    const done = state === 'done';
    return (
      <div className="pay-page">
        <section className="pay-receipt">
          <div className="pay-weave" aria-hidden="true" />
          <div className="pay-status" role="status" aria-live="polite">
            <PaymentSeal state={done ? 'paid' : 'working'} />
            <h1>{t(done ? `pay.${msg}` : 'pay.going')}</h1>
            <p>{t(done ? `pay.${msg}Sub` : 'pay.goingSub')}</p>
          </div>
          <dl className="pay-lines">
            <div><dt>{t(isBundle ? 'receipt.item.bundle' : 'receipt.item.course')}</dt><dd><bdi>{item.title}</bdi></dd></div>
            {!done && <div><dt>{t('receipt.amount')}</dt><dd><bdi>{amount(total)}</bdi></dd></div>}
          </dl>
          {done
            ? <div className="pay-actions"><Link className="pay-button" to="/dashboard">{t('pay.dashboard')}</Link></div>
            : <p className="pay-by">{t('receipt.by')} <img src="/brand/pay/kashier.png" alt="Kashier" width={151} height={38} /></p>}
        </section>
      </div>
    );
  }

  return (
    <div className="pay-page">
      <div className="pay-order">
        <header><h1>{t(`pay.head.${kind}`)}</h1><p>{!isPaid ? t('pay.freeIntro') : kind === 'renewal' ? t('pay.renewIntro') : t(abroad ? 'pay.introAbroad' : 'pay.intro')}</p></header>

        <section className="pay-item">
          {image && <img src={image} alt="" />}
          <div>
            <h2><bdi>{item.title}</bdi></h2>
            {item.instructor?.name && <p><bdi>{item.instructor.name}</bdi></p>}
            <ul>{facts.filter(Boolean).map((fact) => <li key={fact}><Check size={16} aria-hidden="true" />{fact}</li>)}</ul>
          </div>
        </section>

        <section className="pay-box" aria-label={t('pay.summary')}>
          <div className="pay-weave" aria-hidden="true" />
          <h2>{t('pay.summary')}</h2>
          {!isPaid ? (
            <button type="button" className="pay-button" onClick={enrollFree} disabled={state === 'working'}>{state === 'working' ? t('common.loading') : t('pay.freeEnroll')}</button>
          ) : (
            <>
              {/* The code sits above the total, because a buyer who has one wants to see the new
                  figure before committing, not after. */}
              {promo ? (
                <div className="pay-code-on"><bdi>{promo.code}</bdi><button type="button" onClick={clearCode}>{t('promo.remove')}</button></div>
              ) : (
                <div className="pay-code">
                  <label htmlFor="pay-code">{t('pay.haveCode')}</label>
                  <div>
                    <input id="pay-code" value={code} dir="ltr" autoComplete="off" placeholder={t('promo.placeholder')}
                      aria-invalid={Boolean(promoError)} aria-describedby={promoError ? 'pay-code-error' : undefined}
                      onChange={(e) => { setCode(e.target.value); setPromoError(''); }} onKeyDown={(e) => e.key === 'Enter' && applyCode()} />
                    <button type="button" onClick={applyCode} disabled={checking || !code.trim()}>{checking ? t('common.loading') : t('promo.apply')}</button>
                  </div>
                  {promoError && <p id="pay-code-error" role="alert">{promoError}</p>}
                </div>
              )}
              <dl className="pay-lines pay-sums">
                {discount > 0 && <div><dt>{t('pay.price')}</dt><dd><bdi>{amount(Number(total) + discount)}</bdi></dd></div>}
                {discount > 0 && <div className="pay-off"><dt>{t('pay.discount')}</dt><dd><bdi>−{amount(discount)}</bdi></dd></div>}
                <div className="pay-total"><dt>{t('pay.total')}</dt><dd><bdi>{amount(total)}</bdi></dd></div>
              </dl>
              {abroad && money.charge != null && (
                <p className="pay-note" data-testid="charged-in-egp">
                  {t('pay.chargedInEgp').replace('{amount}', Number(money.charge).toLocaleString('en-US', { minimumFractionDigits: 2 }))}
                </p>
              )}
              <button type="button" className="pay-button" onClick={payNow} disabled={!target}>
                <LockKeyhole size={18} aria-hidden="true" />{kind === 'renewal' ? t('renew.pay') : t('pay.now')} · {amount(total)}
              </button>
              {msg && state === 'error' && <p className="pay-error" role="alert">{msg}</p>}
              <p className="pay-note">{t('pay.after')} <Link to="/privacy">{t('footer.privacy')}</Link></p>
              <div className="pay-methods"><PaymentBadges tone="light" align="center" /></div>
            </>
          )}
          {!isPaid && msg && state === 'error' && <p className="pay-error" role="alert">{msg}</p>}
        </section>
      </div>
    </div>
  );
}
