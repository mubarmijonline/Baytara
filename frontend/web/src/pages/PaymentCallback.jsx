import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Container } from '../components/Primitives.jsx';
import { colors } from '../theme/tokens.js';
import { auth } from '../lib/api.js';

// After the gateway redirects back. Its notice confirms the payment server-side; here we ask
// for our own record a few times. From the third try the server also looks the payment up at
// Kashier, so a late or lost notice does not leave a paid buyer waiting.
export default function PaymentCallback() {
  const navigate = useNavigate();
  const [sp] = useSearchParams();
  const status = sp.get('status');       // success | fail | pending
  const pid = sp.get('pid');
  // Always asked of our own record when there is one. Kashier has sent the buyer back with
  // `serverError` two seconds after its own server notice had already confirmed the payment,
  // and this page then said "failed" over a course that was open (client, 2026-12-22).
  const [state, setState] = useState(pid ? 'checking' : (status === 'fail' ? 'failed' : 'checking'));

  useEffect(() => {
    if (!pid) return;
    let tries = 0;
    let asked = false;   // whether Kashier itself has been asked, not only our record
    let alive = true;
    const tick = () => {
      const check = asked || tries >= 2;
      asked = check;
      auth.paymentStatus(pid, check).then((r) => {
        if (!alive) return;
        const s = r.payment.status;
        if (s === 'paid' || s === 'partially_refunded') setState('paid');
        else if (s === 'refunded') setState('refunded');
        // Never "failed" on our word alone: the buyer may have been charged on a second attempt.
        else if ((s === 'failed' || s === 'expired') && !check) { asked = true; tick(); }
        else if (s === 'failed' || s === 'expired') setState('failed');
        else if (++tries < 6) setTimeout(tick, 2000);   // webhook may lag a few seconds
        // Still pending after the gateway itself said it failed: that is a failure.
        else setState(status === 'fail' ? 'failed' : 'pending');
      }).catch(() => { if (alive && ++tries < 6) setTimeout(tick, 2000); else setState('pending'); });
    };
    tick();
    return () => { alive = false; };
  }, [pid, status]);

  const view = {
    checking: { icon: '⏳', title: 'جارٍ تأكيد الدفع…', sub: 'لحظات من فضلك.' },
    paid: { icon: '✅', title: 'تم الدفع بنجاح', sub: 'تم تفعيل اشتراكك. ابدأ التعلّم الآن.' },
    pending: { icon: '🕓', title: 'الدفع قيد المعالجة', sub: 'سيصلك إشعار عند التأكيد. تابع من لوحتك.' },
    refunded: { icon: '↩', title: 'تم رد المبلغ', sub: 'هذه العملية تم رد مبلغها بالكامل، والاشتراك المرتبط بها مغلق.' },
    failed: { icon: '❌', title: 'لم تكتمل عملية الدفع', sub: 'يمكنك المحاولة مجدداً. إن خُصم أي مبلغ من حسابك فتواصل معنا وسنراجعه فوراً.' },
  }[state];

  return (
    <Container style={{ padding: '80px 24px', maxWidth: 520, textAlign: 'center' }}>
      <div style={{ fontSize: 56, marginBottom: 12 }}>{view.icon}</div>
      <h1 style={{ fontSize: 26, fontWeight: 900, margin: '0 0 10px' }}>{view.title}</h1>
      <p style={{ color: colors.muted, fontSize: 16, margin: '0 0 26px' }}>{view.sub}</p>
      <div style={{ display: 'flex', gap: 12, justifyContent: 'center', flexWrap: 'wrap' }}>
        <button onClick={() => navigate('/dashboard')}
          style={{ background: colors.accent, color: '#fff', border: 'none', borderRadius: 12, fontWeight: 800, fontSize: 15, padding: '12px 24px', cursor: 'pointer' }}>
          لوحتي
        </button>
        <button onClick={() => navigate('/courses')}
          style={{ background: '#fff', color: colors.ink, border: `1.5px solid ${colors.line}`, borderRadius: 12, fontWeight: 700, fontSize: 15, padding: '12px 24px', cursor: 'pointer' }}>
          تصفّح الدورات
        </button>
      </div>
    </Container>
  );
}
