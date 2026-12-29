import { useState, useCallback, useEffect } from 'react';
import { PageHeader, Section, Tabs, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/v1/feedback';

const STATUS_LABELS = { new: 'New', open: 'Open', accepted: 'Accepted', planned: 'Planned', closed: 'Closed' };
const STATUS_TONES = { new: 'err', open: 'warn', accepted: 'ok', planned: 'accent', closed: 'neutral' };
const KIND_LABELS = { feedback: 'Feedback', feature_request: 'Feature request', bug: 'Bug' };
const KIND_TONES = { feedback: 'neutral', feature_request: 'accent', bug: 'warn' };

function statusBadge(status) {
  const key = String(status || '').toLowerCase();
  return <Badge tone={STATUS_TONES[key] || 'warn'}>{STATUS_LABELS[key] || key || 'Unknown'}</Badge>;
}

function kindBadge(kind) {
  const key = String(kind || '').toLowerCase();
  return <Badge tone={KIND_TONES[key] || 'neutral'}>{KIND_LABELS[key] || key || 'Other'}</Badge>;
}

function Meta({ label, children }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--text)', overflowWrap: 'anywhere' }}>{children || '-'}</div>
    </div>
  );
}

export default function Feedback() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState({ new: 0, open: 0, accepted: 0, planned: 0, closed: 0, total: 0 });
  const [filters, setFilters] = useState({ status: '', kind: '', q: '', limit: 50, offset: 0 });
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
      if (!next.status && !next.kind && !next.q) {
        const s = await fetch(`${API}/stats`, { credentials: 'include' }).then((r) => r.json());
        if (s.ok) setCounts(s.counts || counts);
      }
    } catch (err) {
      console.error('Feedback load failed:', err);
      setError(err?.message || 'Failed to load feedback');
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
      setError(err?.message || 'Failed to load detail');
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
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      if (!data.ok) throw new Error(data.detail || 'Save failed');
      setSelected(data.item);
      await load();
    } catch (err) {
      setError(err?.message || 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const selectStatus = (nextStatus) => {
    const next = { ...filters, status: nextStatus, offset: 0 };
    setFilters(next);
    load(next);
  };

  const statusTabs = [
    { id: '', label: 'All', count: counts.total },
    ...Object.keys(STATUS_LABELS).map((s) => ({
      id: s,
      label: STATUS_LABELS[s],
      count: counts[s] ?? 0,
    })),
  ];

  const detail = selected;

  return (
    <div>
      <PageHeader
        title="Feedback"
        subtitle="Feedback, feature requests and bug notes from the website and app."
        actions={
          <button className="btn btn-sm" onClick={() => load()} disabled={loading}>
            {loading ? 'Loading…' : 'Refresh'}
          </button>
        }
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={() => load()} /></div>}

      <Tabs tabs={statusTabs} value={filters.status} onChange={selectStatus} />

      <Toolbar>
        <div className="form-group" style={{ marginBottom: 0, flex: '0 1 190px' }}>
          <select
            aria-label="Filter by kind"
            value={filters.kind}
            onChange={(e) => load({ ...filters, kind: e.target.value, offset: 0 })}
          >
            <option value="">All kinds</option>
            {Object.keys(KIND_LABELS).map((k) => (
              <option key={k} value={k}>{KIND_LABELS[k]}</option>
            ))}
          </select>
        </div>
        <div className="form-group" style={{ marginBottom: 0, flex: '2 1 240px' }}>
          <input
            aria-label="Search feedback"
            value={filters.q}
            onChange={(e) => load({ ...filters, q: e.target.value, offset: 0 })}
            placeholder="Search title, description, contact…"
          />
        </div>
      </Toolbar>

      {detail && (
        <Section
          title={detail.title || detail.id}
          subtitle={detail.id}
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
            <Meta label="Kind">{kindBadge(detail.kind)}</Meta>
            <Meta label="Status">{statusBadge(detail.status)}</Meta>
            <Meta label="Source">{detail.source}</Meta>
            <Meta label="Contact">{detail.contact}</Meta>
            <Meta label="Received">{detail.received_at}</Meta>
            <Meta label="ID">{detail.id}</Meta>
          </div>

          <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 4 }}>Description</div>
          <div style={{ fontSize: 13, color: 'var(--text)', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', lineHeight: 1.55, marginBottom: 'var(--sp-5)' }}>
            {detail.description || '-'}
          </div>

          <div className="grid-2">
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="feedback-status">Status</label>
              <select id="feedback-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                {Object.keys(STATUS_LABELS).map((s) => (
                  <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                ))}
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="feedback-notes">Internal notes</label>
              <input
                id="feedback-notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Notes about this item…"
              />
            </div>
          </div>
          <div style={{ marginTop: 'var(--sp-4)', display: 'flex', justifyContent: 'flex-end' }}>
            <button className="btn btn-primary" onClick={saveDetail} disabled={saving}>
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </Section>
      )}

      <Section
        title="Items"
        subtitle={total === 1 ? '1 item' : `${total} items`}
        flush
      >
        {loading && !items.length && <div style={{ padding: 'var(--sp-4)' }}><Loading label="Loading feedback…" /></div>}
        {!loading && !items.length && (
          <EmptyState title="No feedback">
            Nothing matches the current filters. Try another status or clear the search.
          </EmptyState>
        )}
        {items.length > 0 && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Received (UTC)</th>
                  <th>Kind</th>
                  <th>Status</th>
                  <th>Title</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                      {String(item.received_at || '').slice(0, 16).replace('T', ' ')}
                    </td>
                    <td>{kindBadge(item.kind)}</td>
                    <td>{statusBadge(item.status)}</td>
                    <td>
                      <div>{item.title || '-'}</div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-faint)' }}>{item.id}</div>
                    </td>
                    <td style={{ whiteSpace: 'nowrap', textAlign: 'right' }}>
                      <button className="btn btn-sm" onClick={() => openDetail(item.id)}>View</button>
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
