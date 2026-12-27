import { useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { useCommunityLeaderboard } from '../hooks/useCommunity.js';
import './secondary-b.css';

const PERIODS = [
  { id: 'alltime', label: 'All time' },
  { id: 'month', label: '30 days' },
  { id: 'week', label: '7 days' },
];

function fmtRate(value) {
  if (value === null || value === undefined) return '-';
  return `${Math.round(value)} fpm`;
}

// #119: sortable numeric columns. Default = HOURS descending (matches the
// API's hours-first ordering). Landing rates are always negative fpm and a
// soft touchdown is close to 0 (e.g. -220 fpm), so the landing columns sort
// by absolute value: the default descending click shows the softest
// touchdown first and any junk positive rates sink to the bottom.
const SORT_COLUMNS = [
  { key: 'flights', label: 'Flights', value: (r) => r.flights },
  { key: 'hours', label: 'Hours', value: (r) => r.hours },
  { key: 'avg', label: 'Avg landing', value: (r) => r.avg_landing_rate_fpm, byAbs: true },
  { key: 'best', label: 'Best landing', value: (r) => r.best_landing_rate_fpm, byAbs: true },
];

function sortRows(rows, key, dir) {
  const col = SORT_COLUMNS.find((c) => c.key === key);
  if (!col) return rows;
  return [...rows].sort((a, b) => {
    const va = col.value(a);
    const vb = col.value(b);
    if (va == null && vb == null) return 0;
    if (va == null) return 1; // nulls always sort last
    if (vb == null) return -1;
    if (va === vb) return 0;
    if (!col.byAbs) {
      const cmp = va < vb ? -1 : 1;
      return dir === 'asc' ? cmp : -cmp;
    }
    // Landing fpm columns: a real touchdown is negative, so positive or
    // zero rates are junk data and always sink to the bottom in both sort
    // directions. Among real landings, descending shows the softest first
    // (closest to 0 fpm) and ascending shows the hardest first.
    const junkA = va >= 0;
    const junkB = vb >= 0;
    if (junkA !== junkB) return junkA ? 1 : -1;
    const ka = -Math.abs(va);
    const kb = -Math.abs(vb);
    const cmp = ka < kb ? -1 : 1;
    return dir === 'asc' ? cmp : -cmp;
  });
}

export default function Leaderboard() {
  const [period, setPeriod] = useState('alltime');
  const [sortKey, setSortKey] = useState('hours');
  const [sortDir, setSortDir] = useState('desc');
  const { leaderboard, loading, error } = useCommunityLeaderboard(period);
  const rows = sortRows(leaderboard, sortKey, sortDir);

  const toggleSort = (key) => {
    if (key === sortKey) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(key);
      setSortDir('desc');
    }
  };

  return (
    <>
      <SEO
        title={PAGE_TITLES.leaderboard}
        description="OPS ROOM community flight leaderboard: hours flown, landings, and landing rate, ranked across pilots who opted into public visibility."
        path="/leaderboard"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Community</span>
            <h1>Community flight leaderboard.</h1>
            <p className="lead">
              Ranked from flights logged by OPS ROOM pilots who opted into public
              visibility. Landing rate is the softest touchdown. A rate closer to
              zero is better.
            </p>
          </div>

          <div className="lb-tabs" role="tablist" aria-label="Leaderboard period">
            {PERIODS.map((p) => (
              <button
                key={p.id}
                type="button"
                role="tab"
                aria-selected={period === p.id}
                className={`lb-tab ${period === p.id ? 'active' : ''}`}
                onClick={() => setPeriod(p.id)}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="lb-panel">
            {loading ? (
              <div className="lb-state">Loading leaderboard…</div>
            ) : error ? (
              <div className="lb-state">The leaderboard is not available right now. Try again in a moment.</div>
            ) : leaderboard.length === 0 ? (
              <div className="lb-state">
                No public flights yet. Link Discord in OPS ROOM and set visibility
                to <strong>public</strong> to appear here.
              </div>
            ) : (
              <table className="lb-table">
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Pilot</th>
                    {SORT_COLUMNS.map((col) => (
                      <th key={col.key} aria-sort={
                        sortKey === col.key
                          ? sortDir === 'asc' ? 'ascending' : 'descending'
                          : 'none'
                      }>
                        <button
                          type="button"
                          className={`lb-sort ${sortKey === col.key ? 'active' : ''}`}
                          onClick={() => toggleSort(col.key)}
                        >
                          {col.label}
                          <span className="lb-arrow" aria-hidden="true">
                            {sortKey === col.key ? (sortDir === 'asc' ? '▲' : '▼') : ''}
                          </span>
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => (
                    <tr key={row.username || i}>
                      <td className="lb-rank">{i + 1}</td>
                      <td className="lb-pilot">
                        {row.username ? (
                          <Link to={`/profile/${encodeURIComponent(row.username)}`}>{row.username}</Link>
                        ) : (
                          'pilot'
                        )}
                      </td>
                      <td className="lb-num">{row.flights}</td>
                      <td className="lb-num">{row.hours.toFixed(1)}</td>
                      <td className="lb-num">{fmtRate(row.avg_landing_rate_fpm)}</td>
                      <td className="lb-num">{fmtRate(row.best_landing_rate_fpm)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <p className="lb-foot">
            Flights appear here only when a pilot turns on public visibility.{' '}
            <Link to="/download">Get OPS ROOM and join the leaderboard</Link>.
          </p>
        </div>
      </section>
    </>
  );
}
