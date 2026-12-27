import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import './secondary-b.css';

function fmtRate(value) {
  if (value === null || value === undefined) return '-';
  return `${Math.round(value)} fpm`;
}

function fmtDate(value) {
  if (!value) return '';
  try {
    const d = new Date(String(value).replace(' ', 'T') + (String(value).includes('Z') ? '' : 'Z'));
    if (Number.isNaN(d.getTime())) return value;
    return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
  } catch {
    return value;
  }
}

export default function PilotProfile() {
  const { username } = useParams();
  const [state, setState] = useState({ loading: true, error: null, data: null });

  useEffect(() => {
    let alive = true;
    setState({ loading: true, error: null, data: null });
    fetch(`/api/community/profile?user=${encodeURIComponent(username || '')}`, { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((d) => { if (alive) setState({ loading: false, error: null, data: d }); })
      .catch((e) => { if (alive) setState({ loading: false, error: e.message, data: null }); });
    return () => { alive = false; };
  }, [username]);

  const stats = state.data?.stats || {};
  const flights = state.data?.flights || [];

  return (
    <>
      <SEO
        title={`${username || 'Pilot'} — Flight Profile · OPS ROOM`}
        description={`${username || 'Pilot'}'s public flight log: hours flown, landings and landing rate, tracked by the OPS ROOM community.`}
        path={`profile/${encodeURIComponent(username || '')}`}
      />
      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Public flight profile</span>
            <h1>{username || 'Pilot'}</h1>
            <p className="lead">
              Flights shared publicly with the OPS ROOM community. Only public-visibility
              flights appear here.
            </p>
          </div>

          {state.loading && <div className="lb-state">Loading profile…</div>}

          {state.error && !state.loading && (
            <div className="surface surface-pad" style={{ maxWidth: '640px' }}>
              <p className="muted" style={{ marginBottom: '1rem' }}>
                This profile could not be loaded. The pilot may not have shared any public flights yet.
              </p>
              <Link to="/leaderboard" className="btn btn-secondary">Back to leaderboard</Link>
            </div>
          )}

          {!state.loading && !state.error && (
            <>
              <div className="pf-stats">
                {[
                  ['Flights', String(stats.flights ?? 0)],
                  ['Hours', String(stats.hours ?? 0)],
                  ['Avg landing', fmtRate(stats.average_landing_rate_fpm)],
                  ['Best landing', fmtRate(stats.best_landing_rate_fpm)],
                  ['Airframes', String((stats.aircraft || []).length || '-')],
                ].map(([label, value]) => (
                  <div key={label} className="pf-stat">
                    <div className="pf-stat-label">{label}</div>
                    <div className="pf-stat-value">{value}</div>
                  </div>
                ))}
              </div>

              {flights.length === 0 ? (
                <div className="surface">
                  <div className="pf-empty">
                    No public flights yet. Fly with OPS ROOM and choose Public visibility in the app to build this log.
                    <div>
                      <Link to="/download" className="btn btn-primary">Get OPS ROOM</Link>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="pf-table-wrap">
                  <table className="pf-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Callsign</th>
                        <th>Route</th>
                        <th>Aircraft</th>
                        <th>Hours</th>
                        <th>Landing</th>
                        <th>G</th>
                        <th>Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {flights.map((f, i) => (
                        <tr key={i}>
                          <td>{fmtDate(f.submitted_at)}</td>
                          <td className="pf-mono">{f.callsign || '-'}</td>
                          <td className="pf-mono">{f.departure || '----'} to {f.arrival || '----'}</td>
                          <td>{f.aircraft || '-'}{f.registration ? ` · ${f.registration}` : ''}</td>
                          <td className="pf-mono">{f.duration_min != null ? (f.duration_min / 60).toFixed(1) : '-'}</td>
                          <td className="pf-mono">{fmtRate(f.landing_rate_fpm)}</td>
                          <td className="pf-mono">{f.touchdown_g != null ? Number(f.touchdown_g).toFixed(2) : '-'}</td>
                          <td className="pf-mono">{f.score != null ? Math.round(f.score) : '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="pf-actions">
                <Link to="/leaderboard" className="btn btn-secondary">Back to leaderboard</Link>
              </div>
            </>
          )}
        </div>
      </section>
    </>
  );
}
