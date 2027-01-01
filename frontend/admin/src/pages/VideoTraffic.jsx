import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { bytes } from '../bytes.js';
import { useAdminLanguage } from '../i18n.jsx';
import { pageCopy } from '../page-copy.js';

const STALE_AFTER = 60 * 60 * 1000; // the server reads its log every ten minutes

const usd = (value) => {
  if (value == null) return '—';
  return value > 0 && value < 0.01 ? '< $0.01' : `$${value.toFixed(2)}`;
};

/** What the videos on our own server sent, month by month, and the amount due for it. */
export default function VideoTraffic({ searchParams, setSearchParams }) {
  const { language } = useAdminLanguage();
  const copy = pageCopy('videoTraffic', language);
  const month = searchParams.get('month') || '';
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let live = true;
    setError(false);
    api.videoTraffic(month)
      .then((r) => live && setData(r))
      .catch(() => live && setError(true));
    return () => { live = false; };
  }, [month, reload]);

  const locale = language === 'ar' ? 'ar-EG' : 'en-GB';
  const monthName = (key) => new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(`${key}-01T00:00:00Z`));
  const egp = (value) => (value == null ? '' : `${value.toFixed(2)} ${copy.egp}`);
  const stale = data && (!data.read_at || Date.now() - new Date(data.read_at) > STALE_AFTER);

  const share = (rows, heading, name, extra) => (
    <section className="stat-group">
      <h3>{heading}</h3>
      <div className="table-scroll">
        <table className="table traffic-table">
          <thead><tr><th>{copy.name}</th>{extra && <th>{copy.viewers}</th>}<th>{copy.traffic}</th><th>{copy.amount}</th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>{name(row)}</td>
                {extra && <td>{row.viewers}</td>}
                <td><bdi dir="ltr">{bytes(row.bytes)}</bdi></td>
                <td><bdi dir="ltr">{usd(row.charge_usd)}</bdi></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );

  return (
    <section className="video-report-page">
      <header className="report-header">
        <div><h2>{copy.heading}</h2><p>{copy.subtitle}</p></div>
        <div className="report-actions">
          <button type="button" className="btn btn-tonal btn-sm" onClick={() => setReload((n) => n + 1)}>
            <RefreshCw size={16} />{copy.refresh}
          </button>
        </div>
      </header>
      {error && <div className="empty" role="alert">{copy.loadError}</div>}
      {!error && !data && <div className="empty">{copy.loading}</div>}
      {!error && data && (
        <>
          {stale && <div className="empty" role="alert">{copy.stale}</div>}
          <section className="stat-group">
            <h3>{monthName(data.month)}{data.estimated && ` (${copy.estimated})`}</h3>
            <div className="storage-card">
              <div className="storage-figures">
                <div><b><bdi dir="ltr">{bytes(data.bytes)}</bdi></b><span>{copy.traffic}</span></div>
                <div><b><bdi dir="ltr">{usd(data.charge_usd)}</bdi></b><span>{copy.amountDue}</span></div>
                {data.charge_egp != null && <div><b>{egp(data.charge_egp)}</b><span>{copy.atRate} {data.usd_rate}</span></div>}
                <div><b>{data.viewers}</b><span>{copy.viewers}</span></div>
              </div>
              {data.percent != null && (
                <p className="video-field-hint" data-testid="traffic-parts">
                  {copy.google} <bdi>{usd(data.google_usd)}</bdi> + {copy.percent} <bdi>{data.percent}%</bdi> = <bdi>{usd(data.charge_usd)}</bdi>. {copy.onlyYou}
                </p>
              )}
              {data.charge_usd == null && <p className="video-field-hint">{copy.noPercent}</p>}
            </div>
          </section>

          {data.months.length === 0 ? <div className="empty">{copy.empty}</div> : (
            <section className="stat-group">
              <h3>{copy.months}</h3>
              <div className="table-scroll">
                <table className="table traffic-table">
                  <thead><tr><th>{copy.month}</th><th>{copy.traffic}</th><th>{copy.amount}</th><th>{copy.egp}</th></tr></thead>
                  <tbody>
                    {data.months.map((row) => (
                      <tr key={row.month}>
                        <td>
                          <button type="button" className="btn btn-text btn-sm" aria-pressed={row.month === data.month}
                                  onClick={() => setSearchParams({ month: row.month })}>{monthName(row.month)}</button>
                          {row.estimated && <span className="chip chip-draft">{copy.estimated}</span>}
                        </td>
                        <td><bdi dir="ltr">{bytes(row.bytes)}</bdi></td>
                        <td><bdi dir="ltr">{usd(row.charge_usd)}</bdi></td>
                        <td>{row.charge_egp == null ? '—' : row.charge_egp.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {data.videos.length > 0 && share(data.videos, copy.byVideo, (row) => (
            row.title ? <Link to={`/videos/${row.id}`}>{row.title}</Link> : `${copy.deletedVideo} #${row.id}`), true)}
          {data.students.length > 0 && share(data.students, copy.byStudent, (row) => (
            row.name ? <><Link to={`/users/${row.id}`}>{row.name}</Link> <small><bdi>{row.email}</bdi></small></> : `${copy.deletedUser} #${row.id}`))}
          <p className="video-field-hint">{copy.note}</p>
        </>
      )}
    </section>
  );
}
