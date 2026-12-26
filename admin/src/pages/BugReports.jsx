import { useState, useCallback, useEffect } from 'react';
import { PageHeader, Section, Tabs, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/v1/bug-reports';

const STATUS_LABELS = { new: 'New', open: 'Open', closed: 'Closed' };
const STATUS_TONES = { new: 'err', open: 'warn', closed: 'ok' };

const META_GRID_STYLE = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
  gap: 'var(--sp-3)',
};

function statusBadge(status) {
  const key = String(status || '').toLowerCase();
  return <Badge tone={STATUS_TONES[key] || 'warn'}>{STATUS_LABELS[key] || key || 'Unknown'}</Badge>;
}

function Meta({ label, children }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--text)', overflowWrap: 'anywhere' }}>{children || '—'}</div>
    </div>
  );
}

function TextBlock({ label, children }) {
  return (
    <div style={{ marginBottom: 'var(--sp-4)' }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--text)', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.55 }}>
        {children || '—'}
      </div>
    </div>
  );
}

export default function BugReports() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState({ new: 0, open: 0, closed: 0, total: 0 });
  const [filters, setFilters] = useState({ status: '', module: '', version: '', q: '', limit: 50, offset: 0 });
  const [selected, setSelected] = useState(null);
  const [selectedId, setSelectedId] = useState('');
  const [notes, setNotes] = useState('');
  const [status, setStatus] = useState('new');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async (next = filters) => {
    setLoading(true);
    setError('');
    const params = new URLSearchParams();
    Object.entries(next).forEach(([k, v]) => {
      if (v !== '' && v !== undefined && v !== null) params.set(k, v);
    });
    try {
      const resp = await fetch(`${API}?${params.toString()}`, { credentials: 'include' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setItems(data.items || []);
      setTotal(data.total || 0);
      setFilters(next);
      if (!next.status && !next.module && !next.version && !next.q) {
        const s = await fetch(`${API}/stats`, { credentials: 'include' }).then((r) => r.json());
        if (s.ok) setCounts(s.counts || counts);
      }
    } catch (err) {
      console.error('Bug reports load failed:', err);
      setError(err?.message || 'Failed to load bug reports');
    } finally {
      setLoading(false);
    }
  }, [counts]);

  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const openDetail = async (id) => {
    setSelectedId(id);
    setError('');
    try {
      const resp = await fetch(`${API}/${encodeURIComponent(id)}`, { credentials: 'include' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      const item = data.item;
      setSelected(item);
      setNotes(item.notes || '');
      setStatus(item.status || 'new');
    } catch (err) {
      setError(err?.message || 'Failed to load report detail');
    }
  };

  const closeDetail = () => { setSelected(null); setSelectedId(''); };

  const saveDetail = async () => {
    setSaving(true);
    setError('');
    try {
      const resp = await fetch(`${API}/${encodeURIComponent(selectedId)}`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, notes }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      setSelected(data.item);
      setNotes(data.item.notes || '');
      setStatus(data.item.status || 'new');
      load();
    } catch (err) {
      setError(err?.message || 'Failed to save report');
    } finally {
      setSaving(false);
    }
  };

  const clearFilters = () => {
    const blank = { status: '', module: '', version: '', q: '', limit: 50, offset: 0 };
    setFilters(blank);
    load(blank);
  };

  const selectStatus = (nextStatus) => {
    const next = { ...filters, status: nextStatus, offset: 0 };
    setFilters(next);
    load(next);
  };

  const statusTabs = [
    { id: '', label: 'All', count: counts.total },
    { id: 'new', label: 'New', count: counts.new },
    { id: 'open', label: 'Open', count: counts.open },
    { id: 'closed', label: 'Closed', count: counts.closed },
  ];

  const detail = selected;
  const pageLimit = filters.limit || 50;

  return (
    <div>
      <PageHeader
        title="Bug reports"
        subtitle="Reports sent from the OPS ROOM app with optional diagnostics."
        actions={
          <button className="btn btn-sm" onClick={() => load()} disabled={loading}>
            {loading ? 'Loading…' : 'Refresh'}
          </button>
        }
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={() => load()} /></div>}

      <Tabs tabs={statusTabs} value={filters.status} onChange={selectStatus} />

      <Toolbar>
        <div className="form-group" style={{ marginBottom: 0, flex: '2 1 220px' }}>
          <input
            aria-label="Search bug reports"
            value={filters.q}
            placeholder="Search report ID, description, contact…"
            onChange={(e) => setFilters({ ...filters, q: e.target.value, offset: 0 })}
            onKeyDown={(e) => { if (e.key === 'Enter') load(); }}
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '1 1 140px' }}>
          <input
            aria-label="Filter by module"
            value={filters.module}
            placeholder="Module, e.g. Dispatch"
            onChange={(e) => setFilters({ ...filters, module: e.target.value, offset: 0 })}
            onKeyDown={(e) => { if (e.key === 'Enter') load(); }}
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '0 1 130px' }}>
          <input
            aria-label="Filter by version"
            value={filters.version}
            placeholder="Version"
            onChange={(e) => setFilters({ ...filters, version: e.target.value, offset: 0 })}
            onKeyDown={(e) => { if (e.key === 'Enter') load(); }}
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '0 1 110px' }}>
          <select
            aria-label="Reports per page"
            value={filters.limit}
            onChange={(e) => setFilters({ ...filters, limit: Number(e.target.value), offset: 0 })}
          >
            <option value={25}>25 per page</option>
            <option value={50}>50 per page</option>
            <option value={100}>100 per page</option>
          </select>
        </div>
        <button className="btn btn-sm btn-primary" onClick={() => load()} disabled={loading}>Apply</button>
        <button className="btn btn-sm" onClick={clearFilters} disabled={loading}>Clear</button>
      </Toolbar>

      {detail && (
        <Section
          title={`Report ${detail.report_id}`}
          subtitle="Status and internal notes"
          actions={
            <>
              {detail.diagnosticsIncluded && (
                <a
                  className="btn btn-sm"
                  href={`${API}/${encodeURIComponent(detail.report_id)}/download`}
                  download
                >
                  Download diagnostics ZIP
                </a>
              )}
              <button className="btn btn-sm" onClick={closeDetail}>Close</button>
            </>
          }
        >
          <div className="grid-2" style={{ marginBottom: 'var(--sp-5)' }}>
            <div>
              <div style={META_GRID_STYLE}>
                <Meta label="Status">{statusBadge(detail.status)}</Meta>
                <Meta label="Received">{detail.received_at}</Meta>
                <Meta label="Timestamp">{detail.timestamp_utc}</Meta>
                <Meta label="Version">{`${detail.version || '—'}${detail.build ? ` (${detail.build})` : ''}`}</Meta>
                <Meta label="Codename">{detail.codename}</Meta>
                <Meta label="Module">{detail.module}</Meta>
                <Meta label="Simulator">{detail.simulator}</Meta>
                <Meta label="Aircraft">{detail.aircraft}</Meta>
                <Meta label="Airport">{detail.airport}</Meta>
                <Meta label="Route">{detail.route}</Meta>
                <Meta label="Addons">{detail.addons}</Meta>
                <Meta label="Contact">{detail.contact}</Meta>
                <Meta label="Integration">{detail.integration_summary}</Meta>
                <Meta label="Error">{detail.error_summary}</Meta>
                <Meta label="Diagnostics">
                  {detail.diagnosticsIncluded
                    ? `${detail.zip_filename || 'diagnostics.zip'} (${detail.zip_size_bytes || 0} bytes)`
                    : 'None'}
                </Meta>
              </div>
            </div>
            <div>
              <TextBlock label="What happened">{detail.user_description}</TextBlock>
              <TextBlock label="Expected result">{detail.expected_result}</TextBlock>
              <TextBlock label="Steps to reproduce">{detail.steps_to_reproduce}</TextBlock>
            </div>
          </div>

          <div style={{ marginBottom: 'var(--sp-5)' }}>
            <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 6 }}>Full report text</div>
            <pre className="manifest-preview">{detail.report_text || '(no report text)'}</pre>
          </div>

          <div className="grid-2">
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="bug-report-status">Status</label>
              <select id="bug-report-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="new">New</option>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="bug-report-notes">Internal notes</label>
              <textarea
                id="bug-report-notes"
                value={notes}
                rows={4}
                placeholder="Notes about this report…"
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
          </div>
          <div style={{ marginTop: 'var(--sp-4)', display: 'flex', justifyContent: 'flex-end' }}>
            <button className="btn btn-primary" onClick={saveDetail} disabled={saving}>
              {saving ? 'Saving…' : 'Save status & notes'}
            </button>
          </div>
        </Section>
      )}

      <Section
        title="Reports"
        subtitle={total === 1 ? '1 report' : `${total} reports`}
        flush
      >
        {loading && !items.length && <div style={{ padding: 'var(--sp-4)' }}><Loading label="Loading bug reports…" /></div>}
        {!loading && !items.length && (
          <EmptyState title="No bug reports">
            No reports match the current filters. Clear the filters or choose another status.
          </EmptyState>
        )}
        {items.length > 0 && (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Received (UTC)</th>
                    <th>Status</th>
                    <th>Report</th>
                    <th>Module</th>
                    <th>Description</th>
                    <th aria-label="Actions" />
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.report_id}>
                      <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                        {String(item.received_at || '').slice(0, 16).replace('T', ' ')}
                      </td>
                      <td>{statusBadge(item.status)}</td>
                      <td>
                        <div className="mono-dim" style={{ color: 'var(--text)' }}>{item.report_id}</div>
                        <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>
                          {item.version ? `v${item.version}` : '—'}{item.build ? ` · ${item.build}` : ''}
                        </div>
                      </td>
                      <td>
                        <div>{item.module || '—'}</div>
                        <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>
                          {[item.aircraft, item.airport].filter(Boolean).join(' · ') || '—'}
                        </div>
                      </td>
                      <td style={{ maxWidth: '340px' }}>
                        <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--text-dim)' }}>
                          {item.user_description || '—'}
                        </div>
                      </td>
                      <td style={{ whiteSpace: 'nowrap', textAlign: 'right' }}>
                        <button className="btn btn-sm" onClick={() => openDetail(item.report_id)}>View</button>
                        {item.diagnosticsIncluded && (
                          <a
                            className="btn btn-sm"
                            style={{ marginLeft: 6 }}
                            href={`${API}/${encodeURIComponent(item.report_id)}/download`}
                            download
                          >
                            ZIP
                          </a>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {total > pageLimit && (
              <div style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--sp-2)',
                padding: '12px 16px', borderTop: '1px solid var(--border)',
              }}>
                <span style={{ fontSize: 12, color: 'var(--text-dim)' }}>
                  {filters.offset + 1}–{Math.min(filters.offset + pageLimit, total)} of {total}
                </span>
                <div style={{ display: 'flex', gap: 'var(--sp-2)' }}>
                  <button
                    className="btn btn-sm"
                    disabled={!filters.offset}
                    onClick={() => load({ ...filters, offset: Math.max(0, filters.offset - pageLimit) })}
                  >
                    Previous
                  </button>
                  <button
                    className="btn btn-sm"
                    disabled={filters.offset + pageLimit >= total}
                    onClick={() => load({ ...filters, offset: filters.offset + pageLimit })}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </Section>
    </div>
  );
}
