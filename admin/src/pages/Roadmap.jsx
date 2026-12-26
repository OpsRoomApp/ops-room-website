import { useState, useCallback, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const API = '/api/v1/roadmap';

const STATUS_LABELS = { planned: 'Planned', in_progress: 'In progress', completed: 'Completed' };
const STATUS_TONE = { planned: 'warn', in_progress: 'accent', completed: 'ok' };

const fieldStyle = { flex: 1, minWidth: 0 };

export default function Roadmap() {
  const [data, setData] = useState({ current_sprint: '', revision: 0, items: [] });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState('planned');

  const [sprint, setSprint] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newStatus, setNewStatus] = useState('planned');
  const [publishStatus, setPublishStatus] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const resp = await fetch(API, { credentials: 'include' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const body = await resp.json();
      if (!body.ok) throw new Error(body.message || 'Failed to load roadmap');
      setData(body);
      setSprint(body.current_sprint || '');
    } catch (err) {
      console.error('Roadmap load failed:', err);
      setError(err?.message || 'Failed to load roadmap');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const api = async (path, options = {}) => {
    const resp = await fetch(`${API}${path}`, {
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const body = await resp.json();
    if (!body.ok) throw new Error(body.message || 'Request failed');
    return body;
  };

  const addItem = async (e) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      await api('/items', { method: 'POST', body: JSON.stringify({ title: newTitle, status: newStatus }) });
      setNewTitle('');
      setNewStatus('planned');
      setTab(newStatus);
      await load();
    } catch (err) {
      setError(err?.message || 'Failed to add item');
    } finally {
      setSaving(false);
    }
  };

  const updateItem = async (id, patch) => {
    setError('');
    try {
      await api(`/items/${id}`, { method: 'PUT', body: JSON.stringify(patch) });
      await load();
    } catch (err) {
      setError(err?.message || 'Failed to update item');
    }
  };

  const deleteItem = async (id) => {
    if (!confirm(`Delete this roadmap item?`)) return;
    setError('');
    try {
      await api(`/items/${id}`, { method: 'DELETE' });
      await load();
    } catch (err) {
      setError(err?.message || 'Failed to delete item');
    }
  };

  const saveSprint = async () => {
    setError('');
    setSaving(true);
    try {
      await api('/meta', { method: 'PUT', body: JSON.stringify({ current_sprint: sprint }) });
      await load();
    } catch (err) {
      setError(err?.message || 'Failed to save sprint');
    } finally {
      setSaving(false);
    }
  };

  const publish = async () => {
    setError('');
    setPublishStatus('Publishing...');
    try {
      const body = await api('/publish', { method: 'POST', body: JSON.stringify({}) });
      setPublishStatus(body.queued ? `Queued for Discord (queue #${body.queue_id}).` : `Discord unavailable: ${body.message || 'not queued'}`);
    } catch (err) {
      setPublishStatus(`Error: ${err?.message}`);
    }
  };

  const itemsFor = (status) => data.items.filter((i) => i.status === status);

  const tabs = Object.keys(STATUS_LABELS).map((s) => ({
    id: s,
    label: STATUS_LABELS[s],
    count: itemsFor(s).length,
  }));

  return (
    <>
      <PageHeader
        title="Roadmap"
        subtitle={`Public roadmap editor · revision ${data.revision}`}
        actions={(
          <button className="btn btn-primary btn-sm" onClick={publish} disabled={saving}>
            Publish to Discord
          </button>
        )}
      />

      {publishStatus && (
        <p className="dim" role="status" style={{ marginBottom: 'var(--sp-4)', fontSize: '13px' }}>
          {publishStatus}
        </p>
      )}

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={() => { setError(''); load(); }} />
        </div>
      )}

      {loading ? (
        <Loading label="Loading roadmap..." />
      ) : (
        <>
          <Section title="Current sprint">
            <div style={{ display: 'flex', gap: 'var(--sp-2)', alignItems: 'center', flexWrap: 'wrap' }}>
              <div className="form-group" style={{ ...fieldStyle, marginBottom: 0, flex: '1 1 220px' }}>
                <label htmlFor="roadmap-sprint" className="dim" style={{ fontSize: '12px', display: 'block', marginBottom: '6px' }}>
                  Sprint label
                </label>
                <input
                  id="roadmap-sprint"
                  value={sprint}
                  onChange={(e) => setSprint(e.target.value)}
                  placeholder="e.g. v0.26 Development"
                />
              </div>
              <button className="btn" onClick={saveSprint} disabled={saving} style={{ alignSelf: 'flex-end', height: '36px' }}>
                Save sprint
              </button>
            </div>
          </Section>

          <Section title="Add item">
            <form
              onSubmit={addItem}
              style={{ display: 'flex', gap: 'var(--sp-2)', alignItems: 'flex-end', flexWrap: 'wrap' }}
            >
              <div className="form-group" style={{ ...fieldStyle, marginBottom: 0, flex: '1 1 240px' }}>
                <label htmlFor="roadmap-title" className="dim" style={{ fontSize: '12px', display: 'block', marginBottom: '6px' }}>
                  Title
                </label>
                <input
                  id="roadmap-title"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Item title"
                  required
                />
              </div>
              <div className="form-group" style={{ marginBottom: 0, minWidth: '140px' }}>
                <label htmlFor="roadmap-status" className="dim" style={{ fontSize: '12px', display: 'block', marginBottom: '6px' }}>
                  Status
                </label>
                <select
                  id="roadmap-status"
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value)}
                >
                  {Object.keys(STATUS_LABELS).map((s) => (
                    <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                  ))}
                </select>
              </div>
              <button className="btn btn-primary" type="submit" disabled={saving} style={{ height: '36px' }}>
                Add item
              </button>
            </form>
          </Section>

          <Tabs tabs={tabs} value={tab} onChange={setTab} />

          <Section flush>
            {itemsFor(tab).length === 0 ? (
              <EmptyState title={`No ${STATUS_LABELS[tab].toLowerCase()} items`}>
                Add an item above or move one into this group.
              </EmptyState>
            ) : (
              <div>
                {itemsFor(tab).map((item) => (
                  <div
                    key={item.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      flexWrap: 'wrap',
                      gap: 'var(--sp-2)',
                      padding: '12px 18px',
                      borderBottom: '1px solid rgba(255, 255, 255, 0.045)',
                    }}
                  >
                    <span style={{ flex: '1 1 200px', minWidth: 0, fontSize: '13.5px' }}>{item.title}</span>
                    {item.sprint && <Badge tone="accent">{item.sprint}</Badge>}
                    <div className="form-group" style={{ marginBottom: 0, minWidth: '130px' }}>
                      <select
                        aria-label={`Status for ${item.title}`}
                        value={item.status}
                        onChange={(e) => updateItem(item.id, { status: e.target.value })}
                        style={{ minHeight: '30px', padding: '4px 8px', fontSize: '12.5px' }}
                      >
                        {Object.keys(STATUS_LABELS).map((s) => (
                          <option key={s} value={s}>{STATUS_LABELS[s]}</option>
                        ))}
                      </select>
                    </div>
                    <div style={{ display: 'flex', gap: '4px' }}>
                      <button
                        className="btn btn-sm"
                        aria-label={`Move ${item.title} up`}
                        title="Move up"
                        onClick={() => updateItem(item.id, { sort_order: (item.sort_order || 0) - 1 })}
                      >
                        &#9650;
                      </button>
                      <button
                        className="btn btn-sm"
                        aria-label={`Move ${item.title} down`}
                        title="Move down"
                        onClick={() => updateItem(item.id, { sort_order: (item.sort_order || 0) + 1 })}
                      >
                        &#9660;
                      </button>
                      <button className="btn btn-sm btn-danger" onClick={() => deleteItem(item.id)}>Delete</button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Section>
        </>
      )}
    </>
  );
}
