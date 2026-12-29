import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { pageView, startMeta, testCode } from '../lib/metaPixel.js';
import { useSiteSettings } from '../lib/site-settings.jsx';

/** Starts Meta tracking when it is allowed, reports each page, and shows a tester that this
 *  browser is in test mode. Renders nothing for everyone else. */
export default function MetaPixel() {
  const { pathname } = useLocation();
  const settings = useSiteSettings();
  const on = settings?.meta_tracking === 'on';
  const [active, setActive] = useState(false);

  useEffect(() => {
    if (window.self !== window.top) return; // the admin's live preview is not a visit
    setActive(startMeta(on));
  }, [on]);
  useEffect(() => { if (active) pageView(); }, [active, pathname]);

  const test = active ? testCode() : '';
  if (!test) return null;
  return (
    <div role="status" style={{ position: 'fixed', insetInlineStart: 12, bottom: 12, zIndex: 9999, background: '#1a1a1a', color: '#fff', borderRadius: 10, padding: '8px 12px', fontSize: 12.5, fontWeight: 700, direction: 'ltr' }}>
      Meta test: {test} <a href="/?meta_test=off" style={{ color: '#E9BE43', marginLeft: 8 }}>stop</a>
    </div>
  );
}
