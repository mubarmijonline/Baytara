import { useState } from 'react';
import { Modal, Field } from './ui.jsx';
import { useAdminLanguage } from './i18n.jsx';
import { pageCopy } from './page-copy.js';
import LocalizedField from './components/LocalizedField.jsx';

// Non-technical editor for an array of objects: table + add/edit modal + delete + reorder.
// fields: [{ key, label, type? ('text'|'textarea'|'number'|'checkbox'|'choices'), options? }]
// A checkbox is on until it is switched off, so items saved before the field existed keep
// showing. `choices` stores the chosen option values as an array.
const blank = (field) => {
  if (field.localized) return { ar: '', en: '' };
  if (field.type === 'checkbox') return true;
  return field.type === 'choices' ? [] : '';
};

export default function ListEditor({ title, items, fields, onChange, addLabel }) {
  const { language } = useAdminLanguage();
  const copy = pageCopy('list', language);
  const list = Array.isArray(items) ? items : [];
  const [form, setForm] = useState(undefined); // undefined=closed, {index, data}

  const openNew = () => setForm({
    index: -1,
    data: Object.fromEntries(fields.map((field) => [field.key, blank(field)])),
  });
  const openEdit = (i) => setForm({ index: i, data: { ...list[i] } });

  function save() {
    const next = list.slice();
    if (form.index === -1) next.push(form.data);
    else next[form.index] = form.data;
    onChange(next);
    setForm(undefined);
  }
  function del(i) { const next = list.slice(); next.splice(i, 1); onChange(next); }
  function move(i, dir) {
    const j = i + dir;
    if (j < 0 || j >= list.length) return;
    const next = list.slice();
    [next[i], next[j]] = [next[j], next[i]];
    onChange(next);
  }

  const cols = fields.slice(0, 3); // show first few in the table
  const translatedLabel = (field) => typeof field.label === 'string' ? field.label : field.label?.[language] || field.label?.ar || '';
  const display = (value) => {
    if (value && typeof value === 'object' && !Array.isArray(value)) return value[language] || value.ar || value.en || '';
    return String(value ?? '');
  };
  const rowName = (row, index) => {
    const namedField = fields.find((field) => field.localized) || fields[0];
    return display(row[namedField?.key]) || String(index + 1);
  };
  return (
    <div className="settings-list-editor">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h3 style={{ margin: 0 }}>{title}</h3>
        <button className="btn btn-filled btn-sm" onClick={openNew}>{addLabel || copy.add}</button>
      </div>
      {list.length === 0 ? <div className="empty" style={{ padding: 14 }}>{copy.empty}</div> : (
        <table className="table" style={{ marginTop: 10 }}>
          <thead><tr>{cols.map((f) => <th key={f.key}>{translatedLabel(f)}</th>)}<th>{copy.order}</th><th>{copy.actions}</th></tr></thead>
          <tbody>
            {list.map((row, i) => (
              <tr key={i}>
                {cols.map((f) => <td key={f.key} style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.type === 'checkbox' ? (row[f.key] === false ? copy.no : copy.yes) : display(row[f.key])}</td>)}
                <td className="actions">
                  <button aria-label={copy.moveUp(rowName(row, i))} className="btn btn-tonal btn-sm" disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                  <button aria-label={copy.moveDown(rowName(row, i))} className="btn btn-tonal btn-sm" disabled={i === list.length - 1} onClick={() => move(i, 1)}>↓</button>
                </td>
                <td className="actions">
                  <button className="btn btn-tonal btn-sm" onClick={() => openEdit(i)}>{copy.edit}</button>
                  <button className="btn btn-error btn-sm" onClick={() => del(i)}>{copy.delete}</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {form !== undefined && (
        <Modal title={form.index === -1 ? copy.addTitle : copy.editTitle} onClose={() => setForm(undefined)}>
          {fields.map((f) => (
            f.localized ? (
              <LocalizedField key={f.key} label={f.label} value={form.data[f.key]}
                multiline={f.type === 'textarea'}
                onChange={(value) => setForm({ ...form, data: { ...form.data, [f.key]: value } })} />
            ) : f.type === 'checkbox' ? (
              <label key={f.key} style={{ display: 'flex', gap: 8, alignItems: 'center', minHeight: 36 }}>
                <input type="checkbox" checked={form.data[f.key] !== false}
                  onChange={(e) => setForm({ ...form, data: { ...form.data, [f.key]: e.target.checked } })} />
                <span>{translatedLabel(f)}</span>
              </label>
            ) : f.type === 'choices' ? (
              <fieldset key={f.key} style={{ border: '1px solid var(--line, #ddd)', borderRadius: 8, padding: '8px 12px', margin: '8px 0 14px', maxHeight: 200, overflowY: 'auto' }}>
                <legend>{translatedLabel(f)}</legend>
                {(f.options || []).map((option) => {
                  const chosen = Array.isArray(form.data[f.key]) ? form.data[f.key] : [];
                  return (
                    <label key={option.value} style={{ display: 'flex', gap: 8, alignItems: 'center', minHeight: 36 }}>
                      <input type="checkbox" checked={chosen.includes(option.value)}
                        onChange={(e) => setForm({ ...form, data: { ...form.data, [f.key]: e.target.checked ? [...chosen, option.value] : chosen.filter((v) => v !== option.value) } })} />
                      <span>{option.label}</span>
                    </label>
                  );
                })}
              </fieldset>
            ) : (
              <Field key={f.key} label={translatedLabel(f)}>
                {f.type === 'textarea'
                  ? <textarea rows={4} value={form.data[f.key] ?? ''}
                      onChange={(e) => setForm({ ...form, data: { ...form.data, [f.key]: e.target.value } })} />
                  : <input type={f.type === 'number' ? 'number' : 'text'} value={form.data[f.key] ?? ''}
                      onChange={(e) => setForm({ ...form, data: { ...form.data, [f.key]: e.target.value } })} />}
              </Field>
            )
          ))}
          <div className="row"><button className="btn btn-filled" onClick={save}>{copy.save}</button><button className="btn btn-text" onClick={() => setForm(undefined)}>{copy.cancel}</button></div>
        </Modal>
      )}
    </div>
  );
}
