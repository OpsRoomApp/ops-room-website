import { useState, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Stat,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const LICENSE_API = '/api/licenses';

const STATUS_TONE = { active: 'ok', expired: 'warn', revoked: 'err' };

function maskKey(key) {
  const text = String(key || '').toUpperCase();
  if (text.length < 4) return '****';
  const prefix = text.startsWith('OR-') ? 'OR-' : text.startsWith('OPS') ? 'OPS' : '';
  return `${prefix}****-****-****-${text.slice(-4)}`;
}

export default function Licensing() {
  const [licenses, setLicenses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [generating, setGenerating] = useState(false);
  const [genForm, setGenForm] = useState({ count: 1, tier: '', email: '', notes: '' });
  const [tab, setTab] = useState('all');
  const [revealed, setRevealed] = useState({});

  const load = () => {
    fetch(LICENSE_API, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => { setLicenses(data.licenses || []); })
      .catch(() => setError('Failed to load license data'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const handleGenerate = async () => {
    setGenerating(true);
    setError('');
    try {
      const resp = await fetch(`${LICENSE_API}/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(genForm),
      });
      const body = await resp.json();
      if (!resp.ok) {
        setError(body.detail || 'Generation failed');
      } else {
        setGenForm({ count: 1, tier: '', email: '', notes: '' });
        load();
      }
    } catch {
      setError('Network error');
    } finally {
      setGenerating(false);
    }
  };

  const handleRevoke = (key) => {
    if (!confirm(`Revoke license ${maskKey(key)}? This cannot be undone.`)) return;
    fetch(`${LICENSE_API}/${key}/revoke`, { method: 'POST', credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(() => load())
      .catch(() => setError('Failed to revoke'));
  };

  const handleExtend = (key) => {
    const months = prompt('Extend by how many months?', '12');
    if (!months) return;
    fetch(`${LICENSE_API}/${key}/extend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ months: parseInt(months) }),
    })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(() => load())
      .catch(() => setError('Failed to extend'));
  };

  const active = licenses.filter((l) => l.status === 'active');
  const revoked = licenses.filter((l) => l.status === 'revoked');
  const expired = licenses.filter((l) => l.status === 'expired');
  const visible = tab === 'all' ? licenses : licenses.filter((l) => l.status === tab);

  const tabs = [
    { id: 'all', label: 'All', count: licenses.length },
    { id: 'active', label: 'Active', count: active.length },
    { id: 'expired', label: 'Expired', count: expired.length },
    { id: 'revoked', label: 'Revoked', count: revoked.length },
  ];

  return (
    <>
      <PageHeader
        title="Licensing"
        subtitle="Licence keys issued from the store database. App licences (OR-…) are managed in the licence service."
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={() => { setError(''); load(); }} />
        </div>
      )}

      {loading ? (
        <Loading label="Loading licence data..." />
      ) : (
        <>
          <Section title="Overview">
            <div className="grid-3">
              <Stat label="Active" value={active.length} />
              <Stat label="Expired" value={expired.length} />
              <Stat label="Revoked" value={revoked.length} />
            </div>
          </Section>

          <Section
            title="Generate licence keys"
            subtitle="Create one or more keys and, optionally, attach a customer email and a note."
            actions={(
              <button className="btn btn-primary btn-sm" onClick={handleGenerate} disabled={generating}>
                {generating ? 'Generating...' : `Generate ${genForm.count}`}
              </button>
            )}
          >
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 'var(--sp-3)' }}>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="lic-count">Count</label>
                <input
                  id="lic-count"
                  type="number"
                  min="1"
                  max="100"
                  value={genForm.count}
                  onChange={(e) => setGenForm({ ...genForm, count: parseInt(e.target.value) || 1 })}
                />
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="lic-tier">Tier</label>
                <select
                  id="lic-tier"
                  value={genForm.tier}
                  onChange={(e) => setGenForm({ ...genForm, tier: e.target.value })}
                >
                  <option value="">(Any)</option>
                  <option value="pro">Pro</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </div>
              <div className="form-group" style={{ marginBottom: 0 }}>
                <label htmlFor="lic-email">Email (optional)</label>
                <input
                  id="lic-email"
                  value={genForm.email}
                  onChange={(e) => setGenForm({ ...genForm, email: e.target.value })}
                  placeholder="customer@email.com"
                />
              </div>
              <div className="form-group" style={{ marginBottom: 0, gridColumn: '1 / -1' }}>
                <label htmlFor="lic-notes">Notes</label>
                <input
                  id="lic-notes"
                  value={genForm.notes}
                  onChange={(e) => setGenForm({ ...genForm, notes: e.target.value })}
                  placeholder="Batch description..."
                />
              </div>
            </div>
          </Section>

          <Tabs tabs={tabs} value={tab} onChange={setTab} />

          <Section flush>
            {visible.length === 0 ? (
              <EmptyState title="No licences here">
                {licenses.length === 0
                  ? 'No licences have been generated yet. Use the form above to create keys.'
                  : 'No licences have this status.'}
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Key</th>
                      <th>Tier</th>
                      <th>Status</th>
                      <th>Email</th>
                      <th>Issued</th>
                      <th>Expires</th>
                      <th>Notes</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((l) => (
                      <tr key={l.key}>
                        <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                          {revealed[l.key] ? l.key : (l.key_masked || maskKey(l.key))}
                          <button
                            className="btn btn-sm"
                            style={{ marginLeft: '6px' }}
                            onClick={() => setRevealed((prev) => ({ ...prev, [l.key]: !prev[l.key] }))}
                          >
                            {revealed[l.key] ? 'Hide' : 'Show'}
                          </button>
                        </td>
                        <td>
                          <Badge tone="accent">{l.tier || 'standard'}</Badge>
                          {l.flagged && <Badge tone="err">flagged</Badge>}
                        </td>
                        <td><Badge tone={STATUS_TONE[l.status] || 'neutral'}>{l.status}</Badge></td>
                        <td className="dim">{l.email || '-'}</td>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{l.issued_at?.slice(0, 10) || '-'}</td>
                        <td
                          className="dim"
                          style={{
                            whiteSpace: 'nowrap',
                            color: l.expires_at && new Date(l.expires_at) < new Date() ? 'var(--red)' : undefined,
                          }}
                        >
                          {l.expires_at?.slice(0, 10) || 'Never'}
                        </td>
                        <td className="dim" style={{ maxWidth: '160px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={l.notes || ''}>
                          {l.notes || '-'}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            <button className="btn btn-sm" onClick={() => handleExtend(l.key)}>Extend</button>
                            {l.status === 'active' && (
                              <button className="btn btn-sm btn-danger" onClick={() => handleRevoke(l.key)}>Revoke</button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        </>
      )}
    </>
  );
}
