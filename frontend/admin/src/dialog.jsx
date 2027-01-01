import { useEffect, useState } from 'react';
import { useAdminLanguage } from './i18n.jsx';

let resolver = null;
let listeners = [];
function open(req) {
  return new Promise((res) => { resolver = res; listeners.forEach((l) => l(req)); });
}
export function confirmDialog(message) { return open({ type: 'confirm', message }); }
export function promptDialog(message, def = '') { return open({ type: 'prompt', message, def }); }

// A question with more than two answers. Resolves to the chosen option's `value`, or null.
export function choiceDialog(message, options, { detail = '', items = [] } = {}) {
  return open({ type: 'choice', message, options, detail, items });
}

export function DialogHost() {
  const { t } = useAdminLanguage();
  const [req, setReq] = useState(null);
  const [val, setVal] = useState('');
  useEffect(() => {
    const fn = (r) => { setReq(r); setVal(r.def || ''); };
    listeners.push(fn);
    return () => { listeners = listeners.filter((l) => l !== fn); };
  }, []);
  if (!req) return null;
  const done = (result) => { setReq(null); if (resolver) { resolver(result); resolver = null; } };
  const cancel = () => done(req.type === 'confirm' ? false : null);
  return (
    <div className="modal-bg" onClick={cancel} style={{ zIndex: 10000 }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={req.message} onClick={(e) => e.stopPropagation()}>
        <p style={{ fontWeight: 700, marginBottom: 16, fontSize: 15 }}>{req.message}</p>
        {req.type === 'prompt' && (
          <input autoFocus value={val} onChange={(e) => setVal(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && done(val)}
            style={{ width: '100%', border: '1px solid var(--border)', borderRadius: 10, padding: 12, marginBottom: 16, font: 'inherit' }} />
        )}
        {req.detail && <p className="choice-detail">{req.detail}</p>}
        {req.items?.length > 0 && <ul className="choice-items">{req.items.map((item) => <li key={item}>{item}</li>)}</ul>}
        <div className={req.type === 'choice' ? 'choice-buttons' : 'row'} style={{ justifyContent: 'flex-end' }}>
          {req.type === 'choice' && req.options.map((option, index) => (
            <button key={option.value} type="button" className={`btn ${index === 0 ? 'btn-filled' : 'btn-tonal'}`} onClick={() => done(option.value)}>{option.label}</button>
          ))}
          <button className="btn btn-text" type="button" onClick={cancel}>{t('common.cancel')}</button>
          {req.type !== 'choice' && <button className="btn btn-filled" onClick={() => done(req.type === 'prompt' ? val : true)}>{t('common.confirm')}</button>}
        </div>
      </div>
    </div>
  );
}
