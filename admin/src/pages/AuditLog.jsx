import { useState, useEffect, useCallback } from 'react';
import { PageHeader, Section, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/audit';

function badgeFor(action) {
  const a = (action || '').toLowerCase();
  if (a.includes('publish')) return <Badge tone="ok">Publish</Badge>;
  if (a.includes('upload')) return <Badge tone="accent">Upload</Badge>;
  if (a.includes('rollback')) return <Badge tone="warn">Rollback</Badge>;
  if (a.includes('archive')) return <Badge tone="neutral">Archive</Badge>;
  if (a.includes('test') || a.includes('validate')) return <Badge tone="accent">Test</Badge>;
  if (a.includes('delete') || a.includes('fail')) return <Badge tone="err">Failed</Badge>;
  return <Badge tone="neutral">{action || 'Action'}</Badge>;
}

function detailOf(e) {
  if (e.error) return e.error;
  if (e.filename) return e.filename;
  if (e.result) return `${e.result}${e.state ? ` / ${e.state}` : ''}`;
  return '-';
}

export default function AuditLog() {
  const [entries, setEntries] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [limit, setLimit] = useState(50);
  const [query, setQuery] = useState('');

  const load = useCallback(() => {
    setLoading(true);
    fetch(`${API}?limit=${limit}`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((d) => { setEntries(d.entries || []); setError(''); })
      .catch(() => setError('Failed to load audit log'))
      .finally(() => setLoading(false));
  }, [limit]);

  useEffect(() => { load(); }, [load]);

  const needle = query.trim().toLowerCase();
  const shown = needle
    ? entries.filter((e) => {
        const hay = [e.action, e.user, e.version, detailOf(e)].filter(Boolean).join(' ').toLowerCase();
        return hay.includes(needle);
      })
    : entries;

  return (
    <div>
      <PageHeader
        title="Audit log"
        subtitle="Uploads, publishes, rollbacks and other release admin actions."
        actions={
          <button className="btn btn-sm" onClick={load} disabled={loading}>
            {loading ? 'Loading…' : 'Refresh'}
          </button>
        }
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={load} /></div>}

      <Toolbar>
        <div className="form-group" style={{ marginBottom: 0, flex: '2 1 240px' }}>
          <input
            aria-label="Filter audit entries"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by action, user, version or detail…"
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '0 1 140px' }}>
          <select
            aria-label="Entries to load"
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
          >
            <option value={25}>Show 25</option>
            <option value={50}>Show 50</option>
            <option value={100}>Show 100</option>
            <option value={200}>Show 200</option>
          </select>
        </div>
      </Toolbar>

      <Section
        title="Entries"
        subtitle={
          entries.length > 0
            ? `${shown.length} of ${entries.length} loaded${limit !== 50 ? ` (max ${limit})` : ''}`
            : undefined
        }
        flush
      >
        {loading && !entries.length && <div style={{ padding: 'var(--sp-4)' }}><Loading label="Loading audit log…" /></div>}
        {!loading && entries.length === 0 && (
          <EmptyState title="No audit entries yet">
            Actions like uploads, publishes and rollbacks will appear here.
          </EmptyState>
        )}
        {entries.length > 0 && shown.length === 0 && (
          <EmptyState title="No matching entries">
            No loaded entry matches “{query}”. Clear the filter to see all entries.
          </EmptyState>
        )}
        {shown.length > 0 && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 160 }}>Time (UTC)</th>
                  <th style={{ width: 110 }}>Action</th>
                  <th>User</th>
                  <th>Version</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((e, i) => (
                  <tr key={i}>
                    <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>{e.t?.slice(0, 19) || '-'}</td>
                    <td>{badgeFor(e.action)}</td>
                    <td>{e.user || '-'}</td>
                    <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>{e.version ? `v${e.version}` : '-'}</td>
                    <td style={{ maxWidth: '380px' }}>
                      <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--text-dim)' }}>
                        {detailOf(e)}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}
