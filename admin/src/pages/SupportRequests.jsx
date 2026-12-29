import { useState, useCallback, useEffect } from 'react';
import { PageHeader, Section, Tabs, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/v1/support';

const STATUS_LABELS = { new: 'New', open: 'Open', closed: 'Closed' };
const STATUS_TONES = { new: 'err', open: 'warn', closed: 'ok' };

function statusBadge(status) {
  const key = String(status || '').toLowerCase();
  return <Badge tone={STATUS_TONES[key] || 'warn'}>{STATUS_LABELS[key] || key || 'Unknown'}</Badge>;
}

function Meta({ label, children }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--text)', overflowWrap: 'anywhere' }}>{children || '-'}</div>
    </div>
  );
}

export default function SupportRequests() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState({ new: 0, open: 0, closed: 0, total: 0 });
  const [filters, setFilters] = useState({ status: '', q: '', limit: 50, offset: 0 });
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
      if (!next.status && !next.q) {
        const s = await fetch(`${API}/stats`, { credentials: 'include' }).then((r) => r.json());
        if (s.ok) setCounts(s.counts || counts);
      }
    } catch (err) {
      console.error('Support requests load failed:', err);
      setError(err?.message || 'Failed to load support requests');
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
      setError(err?.message || 'Failed to load message detail');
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
      setError(err?.message || 'Failed to save message');
    } finally {
      setSaving(false);
    }
  };

  const clearFilters = () => {
    const blank = { status: '', q: '', limit: 50, offset: 0 };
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
        title="Support requests"
        subtitle="Messages from the opsroom.live support form."
        actions={
          <button className="btn btn-sm" onClick={() => load()} disabled={loading}>
            {loading ? 'Loading…' : 'Refresh'}
          </button>
        }
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={() => load()} /></div>}

      <Tabs tabs={statusTabs} value={filters.status} onChange={selectStatus} />

      <Toolbar>
        <div className="form-group" style={{ marginBottom: 0, flex: '2 1 240px' }}>
          <input
            aria-label="Search support requests"
            value={filters.q}
            placeholder="Search ID, name, email, subject, message…"
            onChange={(e) => setFilters({ ...filters, q: e.target.value, offset: 0 })}
            onKeyDown={(e) => { if (e.key === 'Enter') load(); }}
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '0 1 130px' }}>
          <select
            aria-label="Messages per page"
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
          title={`Message ${detail.id}`}
          subtitle={detail.subject || undefined}
          actions={<button className="btn btn-sm" onClick={closeDetail}>Close</button>}
        >
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
              gap: 'var(--sp-3)',
              marginBottom: 'var(--sp-4)',
            }}
          >
            <Meta label="Status">{statusBadge(detail.status)}</Meta>
            <Meta label="Received">{detail.received_at}</Meta>
            <Meta label="Name">{detail.name}</Meta>
            <Meta label="Email">{detail.email}</Meta>
            <Meta label="Subject">{detail.subject}</Meta>
            <Meta label="Source ref">{detail.source_ip}</Meta>
          </div>

          <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 4 }}>Message</div>
          <div style={{ fontSize: 13, color: 'var(--text)', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.55, marginBottom: 'var(--sp-5)' }}>
            {detail.message || '-'}
          </div>

          <div className="grid-2">
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="support-request-status">Status</label>
              <select id="support-request-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="new">New</option>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="support-request-notes">Internal notes</label>
              <textarea
                id="support-request-notes"
                value={notes}
                rows={4}
                placeholder="Notes about this message…"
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
        title="Messages"
        subtitle={total === 1 ? '1 message' : `${total} messages`}
        flush
      >
        {loading && !items.length && <div style={{ padding: 'var(--sp-4)' }}><Loading label="Loading support requests…" /></div>}
        {!loading && !items.length && (
          <EmptyState title="No support requests">
            No messages match the current filters. Clear the filters or choose another status.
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
                    <th>From</th>
                    <th>Subject</th>
                    <th>Message</th>
                    <th aria-label="Actions" />
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                        {String(item.received_at || '').slice(0, 16).replace('T', ' ')}
                      </td>
                      <td>{statusBadge(item.status)}</td>
                      <td>
                        <div>{item.name || '-'}</div>
                        <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>{item.email || '-'}</div>
                      </td>
                      <td style={{ maxWidth: '220px' }}>
                        <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {item.subject || '-'}
                        </div>
                        <div className="mono-dim" style={{ fontSize: 11 }}>{item.id}</div>
                      </td>
                      <td style={{ maxWidth: '320px' }}>
                        <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--text-dim)' }}>
                          {item.message || '-'}
                        </div>
                      </td>
                      <td style={{ whiteSpace: 'nowrap', textAlign: 'right' }}>
                        <button className="btn btn-sm" onClick={() => openDetail(item.id)}>View</button>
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
                  {filters.offset + 1}-{Math.min(filters.offset + pageLimit, total)} of {total}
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
