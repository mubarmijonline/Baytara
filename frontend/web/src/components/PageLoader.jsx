// "Loading", wherever a page or a list is not here yet: the Baytara mark opening and closing. It
// waits a moment before it shows, because most waits are shorter than noticing it. The word is
// still there for a screen reader.
import BrandLoader from './BrandLoader.jsx';
import { useI18n } from '../lib/i18n.jsx';

export default function PageLoader({ page = false }) {
  const { t } = useI18n();
  return (
    <div className={`page-loader${page ? ' page-loader-page' : ''}`} role="status">
      <BrandLoader size={page ? 76 : 52} />
      <span className="sr-only">{t('common.loading')}</span>
    </div>
  );
}
