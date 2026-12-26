import { useState, useEffect } from 'react';
import { PageHeader, Section, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/discord';
const HEADERS = { 'Content-Type': 'application/json' };

function typeTone(type) {
  if (type === 'command' || type === 'ofp') return 'accent';
  if (type === 'join' || type === 'welcome') return 'ok';
  if (type === 'error' || type === 'api_failure' || type === 'purge') return 'err';
  if (type === 'ticket' || type === 'ticket_created' || type === 'ticket_closed' || type === 'ticket_claimed') return 'accent';
  if (type === 'bug') return 'warn';
  if (type === 'announce') return 'accent';
  if (type === 'betatester' || type === 'beta_tester') return 'accent';
  return 'neutral';
}

export default function DiscordAudit() {
  const [logs, setLogs] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [eventFilter, setEventFilter] = useState('');
  const [userIdFilter, setUserIdFilter] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [types, setTypes] = useState([]);
  const [offset, setOffset] = useState(0);

  const fetchApi = async (path, opts = {}) => {
    const resp = await fetch(`${API}${path}`, { headers: HEADERS, credentials: 'include', ...opts });
    if (!resp.ok) throw new Error(`${resp.status}: ${resp.statusText}`);
    return resp.json();
  };

  useEffect(() => {
    fetchApi('/audit-logs/types').then(setTypes).catch(() => {});
  }, []);

  const loadLogs = (newOffset = 0) => {
    setLoading(true);
    setError('');
    setOffset(newOffset);
    const params = new URLSearchParams({ limit: '50', offset: newOffset.toString() });
    if (eventFilter) params.set('event_type', eventFilter);
    if (userIdFilter) params.set('user_id', userIdFilter);
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    fetchApi(`/audit-logs?${params}`)
      .then(setLogs)
      .catch((e) => setError(`Load failed: ${e.message}`))
      .finally(() => setLoading(false));
  };

  useEffect(() => { loadLogs(); }, []); // eslint-disable-line

  const exportCsv = () => {
    if (!logs?.events?.length) {
      alert('No events to export.');
      return;
    }
    const header = ['id', 'event_type', 'user_id', 'username', 'guild_id', 'channel_id', 'detail', 'created_at'];
    const esc = (v) => {
      const s = String(v ?? '');
      return /[,"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const rows = [header.join(',')];
    logs.events.forEach((ev) => {
      rows.push(header.map((h) => esc(ev[h])).join(','));
    });
    const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const stamp = new Date().toISOString().slice(0, 10);
    a.href = url;
    a.download = `opsroom-audit-${stamp}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <PageHeader title="Discord audit log" subtitle="Bot events with filters and CSV export." />

      <Section>
        <form
          onSubmit={(e) => { e.preventDefault(); loadLogs(0); }}
          style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 'var(--sp-3)', alignItems: 'end' }}
        >
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="audit-type">Event type</label>
            <select id="audit-type" value={eventFilter} onChange={(e) => setEventFilter(e.target.value)}>
              <option value="">All types</option>
              {types.map((t) => (
                <option key={t.event_type} value={t.event_type}>{t.event_type} ({t.count})</option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="audit-user">User ID</label>
            <input id="audit-user" placeholder="Discord user ID" value={userIdFilter} onChange={(e) => setUserIdFilter(e.target.value)} />
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="audit-from">From date</label>
            <input id="audit-from" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="audit-to">To date</label>
            <input id="audit-to" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
          </div>
          <div style={{ display: 'flex', gap: 'var(--sp-2)', flexWrap: 'wrap' }}>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Loading…' : 'Filter'}
            </button>
            <button type="button" className="btn" onClick={exportCsv} disabled={!logs?.events?.length}>Export CSV</button>
          </div>
        </form>
      </Section>

      {error && <div className="mb-1"><ErrorState message={error} onRetry={() => loadLogs(offset)} /></div>}

      {loading && !logs ? (
        <Loading label="Loading audit events…" />
      ) : logs && (
        <Section
          title="Events"
          subtitle={`${logs.total} total · showing ${logs.total === 0 ? 0 : logs.offset + 1}–${Math.min(logs.offset + logs.events.length, logs.total)}`}
          flush
        >
          {logs.events.length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Type</th>
                    <th>When</th>
                    <th>User</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.events.map((ev) => (
                    <tr key={ev.id}>
                      <td><Badge tone={typeTone(ev.event_type)}>{ev.event_type}</Badge></td>
                      <td className="dim" style={{ whiteSpace: 'nowrap' }}>{ev.created_at?.slice(0, 19)}</td>
                      <td>
                        {ev.username || '-'}
                        {ev.user_id && <div className="mono-dim" style={{ fontSize: 11 }}>ID {ev.user_id}</div>}
                      </td>
                      <td className="dim" style={{ maxWidth: '64ch' }}>{ev.detail ? ev.detail.slice(0, 200) : '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No events match these filters">Change the filters or clear them to see more.</EmptyState>
          )}

          <div style={{ padding: 'var(--sp-3) var(--sp-4)', borderTop: '1px solid var(--border)' }}>
            <Toolbar>
              <button type="button" className="btn btn-sm" disabled={offset === 0} onClick={() => loadLogs(Math.max(0, offset - 50))}>
                Previous
              </button>
              <span className="dim" style={{ fontSize: 12.5 }}>Page {Math.floor(offset / 50) + 1}</span>
              <button type="button" className="btn btn-sm" disabled={logs.events.length < 50} onClick={() => loadLogs(offset + 50)}>
                Next
              </button>
            </Toolbar>
          </div>
        </Section>
      )}
    </div>
  );
}
