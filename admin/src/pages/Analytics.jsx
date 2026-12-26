import { useState, useCallback, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Stat,
  Badge,
  Loading,
  ErrorState,
  EmptyState,
} from '../components/ui.jsx';

const API = '/api/analytics/web';
const PERIODS = [
  ['24h', 'Last 24 hours'],
  ['7d', 'Last 7 days'],
  ['30d', 'Last 30 days'],
  ['90d', 'Last 90 days'],
];

const METRIC_TABS = [
  { id: 'pages', label: 'Pages', key: 'pages', column: 'Page' },
  { id: 'referrers', label: 'Referrers', key: 'referrers', column: 'Source' },
  { id: 'countries', label: 'Countries', key: 'countries', column: 'Country' },
  { id: 'browsers', label: 'Browsers', key: 'browsers', column: 'Browser' },
  { id: 'devices', label: 'Devices', key: 'devices', column: 'Device' },
];

function fmtNum(n) {
  const v = Number(n || 0);
  if (v >= 1000000) return `${(v / 1000000).toFixed(1)}M`;
  if (v >= 10000) return `${(v / 1000).toFixed(1)}k`;
  return v.toLocaleString();
}

function fmtTime(seconds) {
  const s = Number(seconds || 0);
  if (s < 60) return `${Math.round(s)}s`;
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m ${r}s`;
}

async function fetchJson(url) {
  const resp = await fetch(url, { credentials: 'include' });
  const text = await resp.text();
  let body = {};
  let parseError = '';
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      parseError = text.slice(0, 160);
    }
  }
  if (!resp.ok || parseError) {
    const detail = body.detail
      || (parseError ? `Server error (HTTP ${resp.status}): ${parseError}` : `HTTP ${resp.status}`);
    throw new Error(detail);
  }
  return body;
}

function MetricTable({ rows, column }) {
  if (!rows || rows.length === 0) {
    return <EmptyState title="No data for this period">Try a longer period or check back after visits arrive.</EmptyState>;
  }
  const max = rows[0]?.value || 1;
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr><th>{column}</th><th className="num">Count</th></tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const v = Number(row.value || 0);
            const pct = max > 0 ? Math.max(2, Math.min(100, Math.round((v / max) * 100))) : 0;
            return (
              <tr key={`${row.label || 'row'}-${i}`}>
                <td style={{ maxWidth: 420 }}>
                  <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={row.label || '-'}>
                    {row.label || '-'}
                  </div>
                  <div style={{ height: 3, background: 'rgba(255,255,255,0.06)', borderRadius: 2, marginTop: 5, overflow: 'hidden' }}>
                    <div style={{ width: `${pct}%`, height: '100%', background: 'var(--acc)', borderRadius: 2 }} />
                  </div>
                </td>
                <td className="num">{fmtNum(row.value)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function Analytics() {
  const [period, setPeriod] = useState('7d');
  const [status, setStatus] = useState(null);
  const [overview, setOverview] = useState(null);
  const [metrics, setMetrics] = useState({ pages: [], referrers: [], browsers: [], devices: [], countries: [] });
  const [metricTab, setMetricTab] = useState('pages');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (next = period) => {
    setLoading(true);
    setError('');
    try {
      const st = await fetchJson(`${API}/status`);
      setStatus(st);
      if (!st.ok) {
        setLoading(false);
        return;
      }
      const q = `period=${encodeURIComponent(next)}&limit=10`;
      const [ov, pages, referrers, browsers, devices, countries] = await Promise.all([
        fetchJson(`${API}/overview?${q}`),
        fetchJson(`${API}/top-pages?${q}`),
        fetchJson(`${API}/referrers?${q}`),
        fetchJson(`${API}/browsers?${q}`),
        fetchJson(`${API}/devices?${q}`),
        fetchJson(`${API}/countries?${q}`),
      ]);
      if (!ov.ok) throw new Error(ov.error || 'Umami data unavailable');
      setOverview(ov);
      setMetrics({
        pages: pages.rows || [],
        referrers: referrers.rows || [],
        browsers: browsers.rows || [],
        devices: devices.rows || [],
        countries: countries.rows || [],
      });
    } catch (err) {
      console.error('Analytics load failed:', err);
      setError(err?.message || 'Failed to load analytics');
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const changePeriod = (p) => {
    setPeriod(p);
    load(p);
  };

  const periodLabel = PERIODS.find(([k]) => k === period)?.[1] || period;
  const activeMetric = METRIC_TABS.find((t) => t.id === metricTab) || METRIC_TABS[0];

  return (
    <div>
      <PageHeader
        title="Analytics"
        subtitle="Website traffic from the Umami tracker."
        actions={
          <button className="btn btn-sm" onClick={() => load()} disabled={loading}>
            {loading ? 'Loading…' : 'Refresh'}
          </button>
        }
      />

      <Tabs
        tabs={PERIODS.map(([k, label]) => ({ id: k, label }))}
        value={period}
        onChange={changePeriod}
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={() => load()} /></div>}

      {status && !status.ok && (
        <Section title="Not configured" subtitle="Umami is deployed with the stack, but the admin API bridge has no credentials yet.">
          <p className="dim" style={{ fontSize: 13, margin: 0, lineHeight: 1.6 }}>
            Complete the one-time Umami setup on the VPS (create the admin account and the
            opsroom.live website), then add UMAMI_USERNAME, UMAMI_PASSWORD and UMAMI_WEBSITE_ID
            to the server .env and rebuild the admin-api container. Stats will appear here once
            the tracker starts receiving visits.
          </p>
        </Section>
      )}

      {loading && !overview && <Loading label="Loading analytics…" />}

      {overview && (
        <>
          <Section title="Summary" subtitle={periodLabel}>
            <div className="grid-4">
              <Stat
                label="Active now"
                value={<Badge tone="ok">{fmtNum(overview.active)}</Badge>}
              />
              <Stat label="Pageviews" value={fmtNum(overview.pageviews)} />
              <Stat label="Visitors" value={fmtNum(overview.visitors)} />
              <Stat label="Visits" value={fmtNum(overview.visits)} />
            </div>
            <div className="section-label">Engagement</div>
            <div className="grid-4">
              <Stat label="Bounce rate" value={`${Math.round(Number(overview.bounceRate || 0) * 100)}%`} />
              <Stat label="Avg visit" value={fmtTime(overview.averageTime)} />
              <Stat label="Total time" value={fmtTime(overview.totalTime)} />
              <Stat label="Period" value={periodLabel} />
            </div>
          </Section>

          <Section title="Breakdown" flush>
            <div style={{ padding: '14px 18px 0' }}>
              <Tabs
                tabs={METRIC_TABS.map((t) => ({ id: t.id, label: t.label, count: metrics[t.key]?.length }))}
                value={metricTab}
                onChange={setMetricTab}
              />
            </div>
            <MetricTable rows={metrics[activeMetric.key]} column={activeMetric.column} />
          </Section>
        </>
      )}
    </div>
  );
}
