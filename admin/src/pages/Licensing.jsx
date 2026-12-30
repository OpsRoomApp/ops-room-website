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
  Toolbar,
} from '../components/ui.jsx';

const LICENSE_API = '/api/licenses';
const STT_USAGE_API = '/api/stt/admin/usage';
const STT_SYNC_API = '/api/stt/admin/sync';

const STATUS_TONE = { active: 'ok', expired: 'warn', revoked: 'err' };
const MONTHS_MIN = 1;
const MONTHS_MAX = 120;
const ALERT_KINDS = ['many_devices', 'many_ips', 'seat_churn', 'verify_storm', 'tamper', 'auto_revoked'];
const ALERT_TONE = { tamper: 'err', auto_revoked: 'err', verify_storm: 'err' };
const REPORT_TONE = { tamper: 'err', integrity: 'err', debugger: 'err', hook: 'err', clock: 'warn', crash: 'warn' };

function alertEntries(row) {
  const breakdown = row.alerts_breakdown && typeof row.alerts_breakdown === 'object' ? row.alerts_breakdown : {};
  const keys = Array.from(new Set([...Object.keys(breakdown), ...ALERT_KINDS.filter((k) => breakdown[k])]));
  return keys.filter((k) => breakdown[k]).map((k) => ({ kind: k, count: Number(breakdown[k]) || 0 }));
}

function fmtStamp(value) {
  if (!value) return '-';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value).slice(0, 19).replace('T', ' ') : d.toISOString().slice(0, 16).replace('T', ' ');
}

function maskKey(key) {
  const text = String(key || '').toUpperCase();
  if (text.length < 4) return '****';
  const prefix = text.startsWith('OR-') ? 'OR-' : text.startsWith('OPS') ? 'OPS' : '';
  return `${prefix}****-****-****-${text.slice(-4)}`;
}

async function errorDetail(resp, fallback) {
  try {
    const body = await resp.json();
    if (body && typeof body.detail === 'string') return body.detail;
  } catch {
    // Not JSON; use the fallback text.
  }
  return fallback;
}

export default function Licensing() {
  const [licenses, setLicenses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [generating, setGenerating] = useState(false);
  const [genForm, setGenForm] = useState({ count: 1, tier: '', email: '', notes: '' });
  const [generated, setGenerated] = useState([]);
  const [copied, setCopied] = useState('');
  const [tab, setTab] = useState('all');
  const [search, setSearch] = useState('');
  const [revealed, setRevealed] = useState({});
  const [reports, setReports] = useState([]);
  const [reportsError, setReportsError] = useState('');
  const [stt, setStt] = useState(null);
  const [sttLoading, setSttLoading] = useState(true);
  const [sttError, setSttError] = useState('');
  const [syncing, setSyncing] = useState(false);
  const [sttNotice, setSttNotice] = useState('');

  const load = () => {
    fetch(LICENSE_API, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => { setLicenses(data.licenses || []); })
      .catch(() => setError('Failed to load licence data'))
      .finally(() => setLoading(false));
  };

  const loadReports = () => {
    setReportsError('');
    fetch(`${LICENSE_API}/telemetry?limit=50`, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => { setReports(Array.isArray(data.rows) ? data.rows : []); })
      .catch(() => { setReports([]); setReportsError('Failed to load client reports'); });
  };

  const loadStt = () => {
    setSttError('');
    setSttLoading(true);
    return fetch(STT_USAGE_API, { credentials: 'include', cache: 'no-store' })
      .then(async (r) => {
        const body = await r.json().catch(() => ({}));
        if (!r.ok || body.ok === false) throw new Error(body.detail || `HTTP ${r.status}`);
        setStt(body);
      })
      .catch((err) => {
        setStt(null);
        setSttError(err?.message ? `Failed to load cloud STT usage: ${err.message}` : 'Failed to load cloud STT usage');
      })
      .finally(() => setSttLoading(false));
  };

  const handleSync = async () => {
    setSyncing(true);
    setSttNotice('');
    setSttError('');
    try {
      const resp = await fetch(STT_SYNC_API, { method: 'POST', credentials: 'include' });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok || body.ok === false) {
        setSttError(body.detail || `Sync failed (HTTP ${resp.status}).`);
      } else {
        setSttNotice(`Checked ${body.checked ?? 0} licences: ${body.active ?? 0} active, ${body.revoked ?? 0} revoked, ${body.errors ?? 0} errors.`);
        await loadStt();
      }
    } catch {
      setSttError('Network error while syncing relay tokens.');
    } finally {
      setSyncing(false);
    }
  };

  useEffect(() => { load(); loadReports(); loadStt(); }, []);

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
      if (!resp.ok) {
        setError(await errorDetail(resp, 'Generation failed'));
      } else {
        const body = await resp.json();
        setGenerated(Array.isArray(body.licenses) ? body.licenses : []);
        setGenForm({ count: 1, tier: '', email: '', notes: '' });
        load();
      }
    } catch {
      setError('Network error');
    } finally {
      setGenerating(false);
    }
  };

  // The API only returns masked keys. Show / Copy asks for one full key on demand.
  const revealKey = async (ref) => {
    const resp = await fetch(`${LICENSE_API}/reveal`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ ref }),
    });
    if (!resp.ok) throw new Error('reveal failed');
    const body = await resp.json();
    return body.key || '';
  };

  const handleToggleReveal = async (ref) => {
    if (revealed[ref]) {
      setRevealed((prev) => ({ ...prev, [ref]: '' }));
      return;
    }
    setError('');
    try {
      const key = await revealKey(ref);
      setRevealed((prev) => ({ ...prev, [ref]: key }));
    } catch {
      setError('Could not reveal the licence key.');
    }
  };

  const handleRevoke = async (ref) => {
    if (!confirm(`Revoke licence ${maskKey(revealed[ref] || ref)}? This cannot be undone.`)) return;
    setError('');
    try {
      const resp = await fetch(`${LICENSE_API}/revoke`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ ref }),
      });
      if (!resp.ok) {
        setError(await errorDetail(resp, 'Failed to revoke the licence'));
        return;
      }
      load();
    } catch {
      setError('Network error');
    }
  };

  const handleExtend = async (ref) => {
    const months = prompt(`Extend licence ${maskKey(revealed[ref] || ref)} by how many months? (${MONTHS_MIN} to ${MONTHS_MAX})`, '12');
    if (months === null) return;
    const count = Number(months);
    if (!Number.isInteger(count) || count < MONTHS_MIN || count > MONTHS_MAX) {
      setError(`Months must be a whole number between ${MONTHS_MIN} and ${MONTHS_MAX}.`);
      return;
    }
    setError('');
    try {
      const resp = await fetch(`${LICENSE_API}/extend`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ ref, months: count }),
      });
      if (!resp.ok) {
        setError(await errorDetail(resp, 'Failed to extend the licence'));
        return;
      }
      load();
    } catch {
      setError('Network error');
    }
  };

  const handleCopy = async (key) => {
    try {
      await navigator.clipboard.writeText(key);
      setCopied(key);
      setTimeout(() => setCopied((v) => (v === key ? '' : v)), 2000);
    } catch {
      setCopied('');
    }
  };

  const active = licenses.filter((l) => l.status === 'active');
  const revoked = licenses.filter((l) => l.status === 'revoked');
  const expired = licenses.filter((l) => l.status === 'expired');
  const query = search.trim().toLowerCase();
  const visible = licenses.filter((l) => {
    if (tab !== 'all' && l.status !== tab) return false;
    if (!query) return true;
    return [l.ref, l.key_masked, l.tier, l.email, l.notes, l.tag]
      .filter(Boolean)
      .some((v) => String(v).toLowerCase().includes(query));
  });

  const tabs = [
    { id: 'all', label: 'All', count: licenses.length },
    { id: 'active', label: 'Active', count: active.length },
    { id: 'expired', label: 'Expired', count: expired.length },
    { id: 'revoked', label: 'Revoked', count: revoked.length },
    { id: 'reports', label: 'Client reports', count: reports.length },
  ];

  return (
    <>
      <PageHeader
        title="Licensing"
        subtitle="App licence keys and store keys. Keys stay masked until you press Show."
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
            title="Cloud STT (speech relay) this month"
            subtitle="Monthly cloud speech-to-text minutes and relay token state per licence. Pro licences get one relay token; it is revoked when the licence is revoked."
            actions={(
              <div style={{ display: 'flex', gap: '6px' }}>
                <button type="button" className="btn btn-sm" onClick={loadStt} disabled={sttLoading}>
                  {sttLoading ? 'Refreshing...' : 'Refresh'}
                </button>
                <button type="button" className="btn btn-sm btn-primary" onClick={handleSync} disabled={syncing}>
                  {syncing ? 'Syncing...' : 'Sync tokens'}
                </button>
              </div>
            )}
          >
            {sttError && <ErrorState message={sttError} onRetry={loadStt} />}
            {sttNotice && <div className="notice" role="status" style={{ marginBottom: 'var(--sp-3)' }}>{sttNotice}</div>}
            {sttLoading && !stt && !sttError && <Loading label="Loading cloud STT usage..." />}
            {stt && (
              <>
                <div className="grid-3" style={{ marginBottom: 'var(--sp-4)' }}>
                  <Stat
                    label="Cloud STT minutes used"
                    value={stt.totals?.used_minutes ?? 0}
                    sub={`of ${stt.totals?.cap_minutes ?? 0} minutes of cap across ${stt.totals?.licences ?? 0} licences`}
                  />
                  <Stat
                    label="Pro licences"
                    value={stt.totals?.pro_active ?? 0}
                    sub={`${stt.totals?.with_token ?? 0} with a relay token`}
                  />
                  <Stat
                    label="Month"
                    value={stt.month || '-'}
                    sub={stt.relay_store ? 'Relay store readable' : 'Relay store not readable'}
                  />
                </div>
                {(stt.licences || []).length === 0 ? (
                  <EmptyState title="No licences in the licence store">
                    Cloud STT usage per licence appears here once licences exist.
                  </EmptyState>
                ) : (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Licence</th>
                          <th>Plan</th>
                          <th>State</th>
                          <th>Relay token</th>
                          <th className="num">Used minutes</th>
                          <th className="num">Remaining minutes</th>
                          <th className="num">Cap minutes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(stt.licences || []).map((row) => (
                          <tr key={row.licence_id || row.key_masked}>
                            <td>
                              {row.label || row.key_masked || '-'}
                              {row.key_masked && row.key_masked !== row.label && (
                                <div className="dim" style={{ fontSize: 11.5 }}>{row.key_masked}</div>
                              )}
                            </td>
                            <td>
                              <Badge tone={(row.plan || '').toLowerCase() === 'pro' ? 'accent' : 'neutral'}>{row.plan || 'standard'}</Badge>
                            </td>
                            <td><Badge tone={STATUS_TONE[row.status] || 'neutral'}>{row.status || '-'}</Badge></td>
                            <td>
                              <Badge tone={row.relay_token === 'active' ? 'ok' : row.relay_token === 'revoked' ? 'err' : 'neutral'}>
                                {row.relay_token || 'none'}
                              </Badge>
                            </td>
                            <td className="num">{row.used_minutes ?? 0}</td>
                            <td className="num">{row.remaining_minutes ?? 0}</td>
                            <td className="num">{row.monthly_minutes ?? 0}</td>
                          </tr>
                        ))}
                        <tr className="billing-total-row">
                          <td colSpan={4}>Total</td>
                          <td className="num">{stt.totals?.used_minutes ?? 0}</td>
                          <td className="num">-</td>
                          <td className="num">{stt.totals?.cap_minutes ?? 0}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </Section>

          <Section
            title="Generate licence keys"
            subtitle="Create one or more store keys and, optionally, attach a customer email and a note."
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

            {generated.length > 0 && (
              <div className="notice" role="status" style={{ marginTop: 'var(--sp-4)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                  <strong>{generated.length === 1 ? 'Key generated. Copy it now; it stays masked in the list.' : `${generated.length} keys generated. Copy them now; they stay masked in the list.`}</strong>
                  <button type="button" className="btn btn-sm" onClick={() => setGenerated([])}>Close</button>
                </div>
                {generated.map((g) => (
                  <div key={g.key} style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', marginTop: '4px' }}>
                    <span className="mono-dim" style={{ whiteSpace: 'nowrap' }}>{g.key}</span>
                    <button type="button" className="btn btn-sm" onClick={() => handleCopy(g.key)}>
                      {copied === g.key ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Section>

          <Toolbar>
            <Tabs tabs={tabs} value={tab} onChange={setTab} />
            {tab !== 'reports' && (
              <input
                type="search"
                aria-label="Search licences"
                placeholder="Search key, notes, email or tier..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ minWidth: '240px', flex: '1 1 240px', maxWidth: '360px' }}
              />
            )}
          </Toolbar>

          {tab === 'reports' ? (
            <Section flush>
              {reportsError && (
                <div style={{ padding: 'var(--sp-3)' }}>
                  <ErrorState message={reportsError} onRetry={loadReports} />
                </div>
              )}
              {reports.length === 0 ? (
                <EmptyState title="No tamper or crash reports">
                  Apps that report tampering, crashes or clock changes appear here. Nothing has been reported.
                </EmptyState>
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Key</th>
                        <th>Kind</th>
                        <th>Code</th>
                        <th>App version</th>
                        <th>Count</th>
                        <th>Last seen</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reports.map((r, i) => (
                        <tr key={`${r.ref}-${r.kind}-${r.code}-${r.app_version}-${i}`}>
                          <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>{r.key_masked || maskKey(r.ref)}</td>
                          <td><Badge tone={REPORT_TONE[r.kind] || 'neutral'}>{r.kind || '-'}</Badge></td>
                          <td className="dim">{r.code || '-'}</td>
                          <td className="dim" style={{ whiteSpace: 'nowrap' }}>{r.app_version || '-'}</td>
                          <td className="dim">{r.count}</td>
                          <td className="dim" style={{ whiteSpace: 'nowrap' }}>{fmtStamp(r.last_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>
          ) : (
            <Section flush>
              {visible.length === 0 ? (
              <EmptyState title="No licences here">
                {licenses.length === 0
                  ? 'No licences have been generated yet. Use the form above to create keys.'
                  : 'No licences match this filter.'}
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
                      <tr key={l.ref}>
                        <td className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                          {revealed[l.ref] || l.key_masked || maskKey(l.ref)}
                          <button
                            className="btn btn-sm"
                            style={{ marginLeft: '6px' }}
                            onClick={() => handleToggleReveal(l.ref)}
                          >
                            {revealed[l.ref] ? 'Hide' : 'Show'}
                          </button>
                        </td>
                        <td>
                          <Badge tone="accent">{l.tier || 'standard'}</Badge>
                          {l.flagged && <Badge tone="err">flagged</Badge>}
                          {alertEntries(l).map((a) => (
                            <span key={a.kind} title={`${a.kind}: ${a.count} in the last 7 days`}>
                              <Badge tone={ALERT_TONE[a.kind] || 'warn'}>{a.kind} {a.count}</Badge>
                            </span>
                          ))}
                        </td>
                        <td>
                          <Badge tone={STATUS_TONE[l.status] || 'neutral'}>{l.status}</Badge>
                          {l.status === 'revoked' && (
                            <div className="dim" title="Revoke reason" style={{ fontSize: 11.5, marginTop: '2px' }}>
                              {l.revoke_reason || 'admin'}
                            </div>
                          )}
                        </td>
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
                            {l.status !== 'revoked' && (
                              <button className="btn btn-sm" onClick={() => handleExtend(l.ref)}>Extend</button>
                            )}
                            {l.status === 'active' && (
                              <button className="btn btn-sm btn-danger" onClick={() => handleRevoke(l.ref)}>Revoke</button>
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
          )}
        </>
      )}
    </>
  );
}
