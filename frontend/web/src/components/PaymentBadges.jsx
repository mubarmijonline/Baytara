// The accepted payment methods, shown in the footer and on the checkout page.
//
// Kashier's merchant checklist asks for these to be visible in both places, and the reason
// is not decoration: a buyer who cannot see that their card is accepted before they commit
// is a buyer who abandons, and a gateway reviewer checks that the site does not promise a
// method it cannot take.
//
// The companies' own marks, unaltered and on white as their rules ask (public/brand/pay/):
// Visa (2021) and Mastercard (2019) from Wikimedia Commons, Meeza and Kashier from
// kashier.io. `height` is per mark, because equal heights do not look equal: a wordmark at the
// height of a symbol shouts.
import { colors } from '../theme/tokens.js';
import { useI18n } from '../lib/i18n.jsx';

const METHODS = [
  { key: 'visa', label: 'Visa', src: '/brand/pay/visa.svg', height: 15 },
  { key: 'mastercard', label: 'Mastercard', src: '/brand/pay/mastercard.svg', height: 25 },
  { key: 'meeza', label: 'ميزة Meeza', src: '/brand/pay/meeza.png', height: 27 },
  { key: 'kashier', label: 'Kashier', src: '/brand/pay/kashier.png', height: 17 },
];

export default function PaymentBadges({ tone = 'dark', align = 'start' }) {
  const { t } = useI18n();
  const onDark = tone === 'dark';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 9, alignItems: align === 'center' ? 'center' : 'flex-start' }}>
      <span style={{ fontSize: 12.5, color: onDark ? '#9a9ab4' : colors.muted2, fontWeight: 600 }}>
        {t('pay.accepted')}
      </span>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: align === 'center' ? 'center' : 'flex-start' }}>
        {METHODS.map(({ key, label, src, height }) => (
          <span
            key={key}
            // dir="ltr" so the Latin wordmarks keep their own order inside an RTL page.
            dir="ltr"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              minWidth: 70,
              height: 42,
              padding: '0 12px',
              borderRadius: 8,
              background: '#fff',
              border: `1px solid ${onDark ? 'rgba(255,255,255,.25)' : colors.line}`,
            }}
          >
            <img src={src} alt={label} style={{ height, width: 'auto', display: 'block' }} />
          </span>
        ))}
      </div>
      <span style={{ fontSize: 11.5, color: onDark ? '#8a8aa6' : colors.muted2, lineHeight: 1.7 }}>
        {t('pay.secured')}
      </span>
    </div>
  );
}
