import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import PaymentSeal from '../components/PaymentSeal.jsx';
import { auth } from '../lib/api.js';
import { useI18n } from '../lib/i18n.jsx';

const DONE = { paid: 'paid', partially_refunded: 'paid', refunded: 'refunded' };
const LOST = new Set(['failed', 'expired']);
const TRIES = 6;

// After the gateway redirects back. Its notice confirms the payment server-side; here we ask for
// our own record a few times. The server also looks the payment up at Kashier: from the third
// try, or at once when the buyer came back with a failure, so a late or lost notice does not
// leave a paid buyer waiting.
//
// The record decides, never the address bar. Kashier has sent a buyer back with `serverError` two
// seconds after its own notice had confirmed the payment, and this page then said "failed" over a
// course that was open (client, 2026-12-22). So after a reported failure the page says so once
// Kashier agrees twice, but goes on asking quietly, and changes its answer if money did arrive.
export default function PaymentCallback() {
  const { t, lang } = useI18n();
  const [params] = useSearchParams();
  const status = params.get('status');       // success | fail | pending
  const pid = params.get('pid');
  const [state, setState] = useState(pid || status !== 'fail' ? 'working' : 'failed');
  const [payment, setPayment] = useState(null);
  const round = useRef(0);

  const ask = useCallback(() => {
    if (!pid) return;
    round.current += 1;
    const mine = round.current;
    const told = status === 'fail';
    let tries = 0;
    let looked = false;   // whether Kashier itself has been asked, not only our record
    const later = () => setTimeout(tick, 2000);
    function tick() {
      const check = looked || told || tries >= 2;
      looked = check;
      auth.paymentStatus(pid, check).then(({ payment: row }) => {
        if (mine !== round.current) return;
        setPayment(row);
        const now = row.status;
        if (DONE[now]) { setState(DONE[now]); return; }
        // Never "failed" on our word alone: the buyer may have been charged on a second attempt.
        if (LOST.has(now)) { if (check) setState('failed'); else { looked = true; tick(); } return; }
        tries += 1;
        if (told && tries >= 2) setState('failed');
        if (tries < TRIES) later();
        else if (!told) setState('pending');
      }).catch(() => {
        if (mine !== round.current) return;
        tries += 1;
        if (tries < TRIES) later(); else setState((shown) => (shown === 'working' ? 'pending' : shown));
      });
    }
    tick();
  }, [pid, status]);

  useEffect(() => { ask(); return () => { round.current += 1; }; }, [ask, lang]);

  const key = state === 'working' ? 'checking' : state;
  const item = payment?.item;
  const money = payment?.amount != null
    ? `${Number(payment.amount).toLocaleString('en-US')} ${payment.currency === 'EGP' ? t('common.egp') : payment.currency}` : '';
  const when = payment?.paid_at || payment?.created_at;
  const again = item?.slug && item.type !== 'video'
    ? `/buy/${item.slug}${item.type === 'bundle' ? '?type=bundle' : payment.kind === 'renewal' ? '?kind=renewal' : ''}` : '/courses';
  const start = item?.type === 'course' ? `/courses/${item.slug}` : item?.type === 'video' ? `/videos/${item.id}` : '/dashboard';

  return (
    <div className="pay-page">
      <section className="pay-receipt">
        <div className="pay-weave" aria-hidden="true" />
        <div className="pay-status" role="status" aria-live="polite">
          <PaymentSeal state={state} />
          <h1>{t(`receipt.${key}`)}</h1>
          <p>{t(`receipt.${key}Sub`)}</p>
        </div>
        {payment && (
          <dl className="pay-lines">
            {item && <div><dt>{t(`receipt.item.${item.type}`)}</dt><dd><bdi>{item.title}</bdi></dd></div>}
            {money && <div><dt>{t('receipt.amount')}</dt><dd><bdi>{money}</bdi></dd></div>}
            {payment.reference && <div><dt>{t('receipt.reference')}</dt><dd dir="ltr">{payment.reference}</dd></div>}
            {when && <div><dt>{t('receipt.date')}</dt><dd>{new Date(when).toLocaleString(lang === 'en' ? 'en-GB' : 'ar-EG', { dateStyle: 'long', timeStyle: 'short' })}</dd></div>}
          </dl>
        )}
        {payment?.is_test && <p className="pay-test"><strong>{t('receipt.test')}</strong> {t('receipt.testSub')}</p>}
        <div className="pay-actions">
          {state === 'paid' && <Link className="pay-button" to={start}>{item?.type === 'course' ? t('receipt.start') : t('pay.dashboard')}</Link>}
          {state === 'failed' && <><Link className="pay-button" to={again}>{t('receipt.retry')}</Link><Link className="pay-button pay-button-quiet" to="/contact">{t('receipt.contact')}</Link></>}
          {state === 'pending' && <button type="button" className="pay-button" onClick={() => { setState('working'); ask(); }}>{t('receipt.again')}</button>}
          {state === 'refunded' && <Link className="pay-button" to="/courses">{t('receipt.courses')}</Link>}
          {(state === 'pending' || state === 'refunded' || (state === 'paid' && item?.type === 'course')) && <Link className="pay-button pay-button-quiet" to="/dashboard">{t('pay.dashboard')}</Link>}
        </div>
        <p className="pay-by">{t('receipt.by')} <img src="/brand/pay/kashier.png" alt="Kashier" width={151} height={38} /></p>
      </section>
    </div>
  );
}
