import { useState, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Toolbar,
  EmptyState,
  ErrorState,
  Loading,
  Badge,
  Stat,
} from '../components/ui.jsx';

const API = '/api/discord';
const HEADERS = { 'Content-Type': 'application/json' };

// Compact field style for inline toolbar/table inputs (App.css has .form-group
// for full forms but no standalone .input class).
const field = {
  height: 32,
  padding: '0 10px',
  background: 'rgba(0, 0, 0, 0.25)',
  border: '1px solid var(--border)',
  borderRadius: 'var(--r-sm)',
  color: 'var(--text)',
  fontSize: 13,
  fontFamily: 'var(--font-sans)',
  minWidth: 0,
};
const fieldSm = { ...field, height: 28, padding: '0 8px', fontSize: 12 };

const STATUS_TONE = { completed: 'ok', sent: 'ok', failed: 'err', processing: 'warn', pending: 'neutral', scheduled: 'neutral' };

// Dependency-free horizontal bar chart (divs only) for time-series data.
function SimpleBarChart({ data, labelKey, valueKey, accent = 'var(--acc)' }) {
  const max = Math.max(1, ...(data || []).map((d) => Number(d[valueKey]) || 0));
  if (!data || data.length === 0) return <EmptyState title="No data yet" />;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {data.map((d, i) => (
        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="mono-dim" style={{ width: 72, flexShrink: 0, fontSize: 11, textAlign: 'right' }}>{d[labelKey]}</span>
          <div style={{ flex: 1, background: 'var(--surface-2)', borderRadius: 4, height: 12, overflow: 'hidden' }}>
            <div style={{ width: `${((Number(d[valueKey]) || 0) / max) * 100}%`, background: accent, height: '100%', borderRadius: 4, minWidth: 2 }} />
          </div>
          <span className="dim" style={{ width: 38, flexShrink: 0, fontSize: 11, fontVariantNumeric: 'tabular-nums' }}>{d[valueKey]}</span>
        </div>
      ))}
    </div>
  );
}

export default function DiscordAdmin() {
  const [tab, setTab] = useState('dashboard');
  const [status, setStatus] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [tickets, setTickets] = useState(null);
  const [ticketFilter, setTicketFilter] = useState('open');
  const [announcements, setAnnouncements] = useState([]);
  const [pendingActions, setPendingActions] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [annForm, setAnnForm] = useState({ title: '', content: '', channel_id: '', embed_color: '#3498db', image_url: '', scheduled_at: '' });
  const [annStatus, setAnnStatus] = useState('');
  const [assignValues, setAssignValues] = useState({});
  // C2 additions
  const [ticketAnalytics, setTicketAnalytics] = useState(null);
  const [modCases, setModCases] = useState(null);
  const [automodRules, setAutomodRules] = useState([]);
  const [appeals, setAppeals] = useState([]);
  const [allowlist, setAllowlist] = useState([]);
  const [modFilterUser, setModFilterUser] = useState('');
  const [appealResolution, setAppealResolution] = useState({});
  const [allowlistForm, setAllowlistForm] = useState({ provider: 'github', identifier: '', display: '' });
  const [automodSaving, setAutomodSaving] = useState('');
  const [allowlistStatus, setAllowlistStatus] = useState('');

  const fetchApi = async (path, opts = {}) => {
    const resp = await fetch(`${API}${path}`, { headers: HEADERS, credentials: 'include', ...opts });
    if (!resp.ok) throw new Error(`${resp.status}: ${resp.statusText}`);
    return resp.json();
  };

  const loadAll = () => {
    setLoading(true);
    setError('');
    Promise.all([
      fetchApi('/status'),
      fetchApi('/analytics'),
      fetchApi('/tickets?status=open'),
      fetchApi('/announcements'),
      fetchApi('/pending-actions'),
    ])
      .then(([s, a, t, ann, pa]) => { setStatus(s); setAnalytics(a); setTickets(t); setAnnouncements(ann); setPendingActions(pa); })
      .catch((e) => setError(`Connection error: ${e.message}`))
      .finally(() => setLoading(false));
  };

  const loadTickets = (filter) => {
    setTicketFilter(filter);
    fetchApi(`/tickets?status=${filter}`).then(setTickets).catch(() => {});
  };

  const loadC2 = () => {
    Promise.all([
      fetchApi('/analytics/tickets').catch(() => null),
      fetchApi('/moderation-cases').catch(() => null),
      fetchApi('/automod-config').catch(() => null),
      fetchApi('/appeals').catch(() => null),
      fetchApi('/staff-allowlist').catch(() => null),
    ]).then(([ta, mc, ar, ap, al]) => {
      setTicketAnalytics(ta); setModCases(mc); setAutomodRules(ar?.rules || []); setAppeals(ap?.appeals || []); setAllowlist(al?.entries || []);
    }).catch(() => {});
  };

  useEffect(() => { loadAll(); loadC2(); }, []);

  const handleAutomodSave = async (rule) => {
    setAutomodSaving(rule.rule_key);
    try {
      await fetchApi(`/automod-config/${rule.rule_key}`, { method: 'PUT', body: JSON.stringify(rule) });
      loadC2();
    } catch (e) { alert(`Automod save failed: ${e.message}`); }
    finally { setAutomodSaving(''); }
  };

  const handleAppealReview = async (appealId, decision) => {
    const resolution = (appealResolution[appealId] || '').trim();
    if (decision === 'approved' && !resolution) {
      alert('Please enter a resolution note before approving.');
      return;
    }
    try {
      await fetchApi(`/appeals/${appealId}/review`, { method: 'POST', body: JSON.stringify({ decision, resolution }) });
      loadC2();
    } catch (e) { alert(`Review failed: ${e.message}`); }
  };

  const handleAllowlistAdd = async (e) => {
    e.preventDefault();
    if (!allowlistForm.identifier.trim()) return;
    try {
      await fetchApi('/staff-allowlist', { method: 'POST', body: JSON.stringify(allowlistForm) });
      setAllowlistForm({ provider: 'github', identifier: '', display: '' });
      setAllowlistStatus('Added.');
      loadC2();
    } catch (e) { setAllowlistStatus(`Error: ${e.message}`); }
  };

  const handleAllowlistRemove = async (provider, identifier) => {
    if (!confirm(`Remove ${provider}: ${identifier} from the allowlist?`)) return;
    try {
      await fetchApi('/staff-allowlist', { method: 'DELETE', body: JSON.stringify({ provider, identifier }) });
      setAllowlistStatus('Removed.');
      loadC2();
    } catch (e) { setAllowlistStatus(`Error: ${e.message}`); }
  };

  const loadModCases = (userId) => {
    setModFilterUser(userId || '');
    const q = userId ? `?user_id=${userId}` : '';
    fetchApi(`/moderation-cases${q}`).then(setModCases).catch(() => {});
  };

  const handleAnnounce = async (e) => {
    e.preventDefault();
    setAnnStatus('Sending...');
    try {
      const data = await fetchApi('/announcement', { method: 'POST', body: JSON.stringify(annForm) });
      setAnnStatus(`Announcement #${data.id} scheduled.`);
      setAnnForm({ title: '', content: '', channel_id: '', embed_color: '#3498db', image_url: '', scheduled_at: '' });
      loadAll();
    } catch (e) {
      setAnnStatus(`Error: ${e.message}`);
    }
  };

  const handleAssign = async (ticketId, raw) => {
    const uid = parseInt(raw, 10);
    if (!uid) return;
    try {
      await fetchApi(`/tickets/${ticketId}/assign`, { method: 'POST', body: JSON.stringify({ assigned_to: uid }) });
      setAssignValues((v) => ({ ...v, [ticketId]: '' }));
      loadTickets(ticketFilter);
    } catch (e) {
      alert(`Assign failed: ${e.message}`);
    }
  };

  const handleClose = async (ticketId) => {
    try {
      await fetchApi(`/tickets/${ticketId}/close`, { method: 'POST' });
      loadTickets(ticketFilter);
    } catch (e) {
      alert(`Close failed: ${e.message}`);
    }
  };

  const handleReopen = async (ticketId) => {
    try {
      await fetchApi(`/tickets/${ticketId}/reopen`, { method: 'POST' });
      loadTickets(ticketFilter);
    } catch (e) {
      alert(`Reopen failed: ${e.message}`);
    }
  };

  const closeBug = async (bugId) => {
    try {
      await fetchApi(`/bugs/${bugId}/close`, { method: 'POST' });
      loadTickets(ticketFilter);
    } catch (e) {
      alert(e.message);
    }
  };

  const tabs = [
    { id: 'dashboard', label: 'Dashboard' },
    { id: 'tickets', label: 'Tickets', count: tickets?.tickets?.length ?? undefined },
    { id: 'announcements', label: 'Announcements' },
    { id: 'analytics', label: 'Analytics' },
    { id: 'moderation', label: 'Moderation' },
    { id: 'automod', label: 'AutoMod' },
    { id: 'appeals', label: 'Appeals', count: appeals.filter((a) => a.status === 'pending').length || undefined },
    { id: 'allowlist', label: 'Allowlist' },
  ];

  return (
    <div>
      <PageHeader title="Discord" subtitle="Bot status, support tickets, announcements, moderation and staff access." />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={loadAll} /></div>}

      <Tabs tabs={tabs} value={tab} onChange={setTab} />

      {loading && <Loading label="Connecting to Discord bot database…" />}

      {/* ------------------------------------------------------------ Dashboard */}
      {!loading && tab === 'dashboard' && status && (
        <>
          <Section title="Bot overview" flush={false}>
            <div className="grid-4">
              <Stat label="Bot status" value={<Badge tone="ok">Online</Badge>} sub={status.timestamp?.slice(0, 19)} />
              <Stat label="Registered users" value={status.users} />
              <Stat label="Open tickets" value={status.open_tickets} sub={`${status.closed_tickets} closed`} />
              <Stat label="Flights logged" value={status.flights_logged} />
            </div>
            <div className="grid-4" style={{ marginTop: 'var(--sp-5)' }}>
              <Stat label="Beta testers" value={status.beta_testers} />
              <Stat label="Bugs reported" value={status.bugs_reported} />
              <Stat label="Active NOTAMs" value={status.active_notams} />
              <Stat label="Announcements" value={status.announcements_sent} />
              <Stat label="SimBrief linked" value={status.simbrief_linked} />
            </div>
          </Section>
        </>
      )}

      {/* -------------------------------------------------------------- Tickets */}
      {tab === 'tickets' && (
        <>
          <Toolbar>
            {['open', 'closed', 'all'].map((f) => (
              <button
                key={f}
                type="button"
                className={`btn btn-sm${ticketFilter === f ? ' btn-primary' : ''}`}
                aria-pressed={ticketFilter === f}
                onClick={() => loadTickets(f)}
              >
                {f === 'all' ? 'All' : f === 'open' ? 'Open' : 'Closed'}
              </button>
            ))}
          </Toolbar>

          <Section title="Support tickets" subtitle={`${tickets?.tickets?.length || 0} shown`} flush>
            {tickets?.tickets?.length ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>User</th>
                      <th>Ticket</th>
                      <th>Priority</th>
                      <th>Status</th>
                      <th>Created</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tickets.tickets.map((t) => (
                      <tr key={`t-${t.id}`}>
                        <td className="mono-dim">#{t.id}</td>
                        <td>{t.username}</td>
                        <td>
                          <div style={{ fontWeight: 500 }}>{t.subject}</div>
                          {t.description && <div className="dim" style={{ fontSize: 12, marginTop: 2, maxWidth: '48ch' }}>{t.description.slice(0, 200)}</div>}
                          <div className="dim" style={{ fontSize: 11, marginTop: 4, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                            {t.category && <span>{t.category}</span>}
                            {t.channel_id && <span>Channel {t.channel_id}</span>}
                            {t.assigned_to && <span>Assigned {t.assigned_to}</span>}
                          </div>
                        </td>
                        <td><Badge tone={t.priority === 'Critical' ? 'err' : t.priority === 'High' ? 'warn' : 'neutral'}>{t.priority || 'Normal'}</Badge></td>
                        <td><Badge tone={t.status === 'open' ? 'ok' : 'neutral'}>{t.status}</Badge></td>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{t.created_at?.slice(0, 19)}</td>
                        <td>
                          {t.status === 'open' ? (
                            <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                              <input
                                style={{ ...fieldSm, width: 112 }}
                                placeholder="User ID"
                                aria-label={`Assign ticket ${t.id} to Discord user ID`}
                                value={assignValues[t.id] || ''}
                                onChange={(e) => setAssignValues((v) => ({ ...v, [t.id]: e.target.value }))}
                                onKeyDown={(e) => { if (e.key === 'Enter') handleAssign(t.id, assignValues[t.id] || ''); }}
                              />
                              <button type="button" className="btn btn-sm" onClick={() => handleAssign(t.id, assignValues[t.id] || '')}>Assign</button>
                              <button type="button" className="btn btn-sm btn-danger" onClick={() => handleClose(t.id)}>Close</button>
                            </div>
                          ) : (
                            <button type="button" className="btn btn-sm" onClick={() => handleReopen(t.id)}>Reopen</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="No tickets here" >Switch the filter to see closed or all tickets.</EmptyState>
            )}
          </Section>

          <Section title="Bug reports" subtitle={`${tickets?.bugs?.length || 0} shown`} flush>
            {tickets?.bugs?.length ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>User</th>
                      <th>Report</th>
                      <th>Version</th>
                      <th>Status</th>
                      <th>Created</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tickets.bugs.map((b) => (
                      <tr key={`b-${b.id}`}>
                        <td className="mono-dim">#{b.id}</td>
                        <td>{b.username}</td>
                        <td>
                          <div style={{ fontWeight: 500 }}>{b.subject}</div>
                          {b.description && <div className="dim" style={{ fontSize: 12, marginTop: 2, maxWidth: '48ch' }}>{b.description.slice(0, 200)}</div>}
                          {b.module && <div className="dim" style={{ fontSize: 11, marginTop: 4 }}>{b.module}</div>}
                        </td>
                        <td className="dim">v{b.version}</td>
                        <td><Badge tone={b.status === 'open' ? 'ok' : 'neutral'}>{b.status}</Badge></td>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{b.created_at?.slice(0, 19)}</td>
                        <td>
                          {b.status === 'open' && (
                            <button type="button" className="btn btn-sm btn-danger" onClick={() => closeBug(b.id)}>Close</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="No bug reports" />
            )}
          </Section>
        </>
      )}

      {/* -------------------------------------------------------- Announcements */}
      {tab === 'announcements' && (
        <>
          <Section title="Queue status">
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 'var(--sp-4)' }}>
              {['pending', 'scheduled', 'processing', 'completed', 'failed'].map((s) => (
                <Stat key={s} label={s} value={pendingActions?.counts?.[s] ?? 0} />
              ))}
            </div>
          </Section>

          <Section title="Pending actions" flush>
            {(pendingActions?.actions || []).length ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Action</th>
                      <th>Status</th>
                      <th className="num">Attempts</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(pendingActions.actions || []).slice(0, 20).map((a) => (
                      <tr key={a.id}>
                        <td className="mono-dim">#{a.id}</td>
                        <td style={{ color: 'var(--acc)' }}>{a.action_type}</td>
                        <td><Badge tone={STATUS_TONE[a.status] || 'neutral'}>{a.status}</Badge></td>
                        <td className="num dim">{a.attempts}</td>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{a.created_at?.slice(0, 19)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="Queue is empty" />
            )}
          </Section>

          <Section title="Create announcement">
            <form onSubmit={handleAnnounce}>
              <div className="grid-2">
                <div className="form-group">
                  <label htmlFor="ann-title">Title</label>
                  <input id="ann-title" placeholder="Title" value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} required />
                </div>
                <div className="form-group">
                  <label htmlFor="ann-channel">Discord channel ID</label>
                  <input id="ann-channel" placeholder="Discord channel ID" value={annForm.channel_id} onChange={(e) => setAnnForm({ ...annForm, channel_id: e.target.value })} required />
                </div>
              </div>
              <div className="form-group">
                <label htmlFor="ann-content">Content (Markdown supported)</label>
                <textarea id="ann-content" placeholder="Content (Markdown supported)" rows={4} value={annForm.content} onChange={(e) => setAnnForm({ ...annForm, content: e.target.value })} required />
              </div>
              <div className="grid-3">
                <div className="form-group">
                  <label htmlFor="ann-color">Embed color (hex)</label>
                  <input id="ann-color" placeholder="#3498db" value={annForm.embed_color} onChange={(e) => setAnnForm({ ...annForm, embed_color: e.target.value })} />
                </div>
                <div className="form-group">
                  <label htmlFor="ann-image">Image URL (optional)</label>
                  <input id="ann-image" placeholder="https://…" value={annForm.image_url} onChange={(e) => setAnnForm({ ...annForm, image_url: e.target.value })} />
                </div>
                <div className="form-group">
                  <label htmlFor="ann-schedule">Schedule (ISO timestamp, optional)</label>
                  <input id="ann-schedule" placeholder="2026-01-01T18:00:00Z" value={annForm.scheduled_at} onChange={(e) => setAnnForm({ ...annForm, scheduled_at: e.target.value })} />
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--sp-3)', flexWrap: 'wrap' }}>
                <button type="submit" className="btn btn-primary" disabled={annStatus === 'Sending...'}>
                  {annStatus === 'Sending...' ? 'Scheduling…' : 'Schedule announcement'}
                </button>
                {annStatus && annStatus !== 'Sending...' && <span className="dim" role="status">{annStatus}</span>}
              </div>
            </form>
          </Section>

          <Section title="Previous announcements" subtitle={`${announcements.length} total`} flush>
            {announcements.length ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Title</th>
                      <th>Status</th>
                      <th>Channel</th>
                      <th>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {announcements.map((a) => {
                      const st = a.queue_status || a.status;
                      return (
                        <tr key={a.id}>
                          <td className="mono-dim">#{a.id}</td>
                          <td style={{ color: 'var(--acc)' }}>{a.title}</td>
                          <td>
                            <Badge tone={st === 'completed' || a.status === 'sent' ? 'ok' : st === 'failed' ? 'err' : 'warn'}>{st}</Badge>
                            {a.queue_status && a.queue_status !== a.status && a.status !== 'completed' && (
                              <span className="dim" style={{ fontSize: 11, marginLeft: 6 }}>record: {a.status}</span>
                            )}
                          </td>
                          <td className="mono-dim">{a.channel_id}</td>
                          <td style={{ maxWidth: '52ch' }}>
                            {a.content && <div className="dim" style={{ fontSize: 12 }}>{a.content.slice(0, 150)}</div>}
                            <div className="dim" style={{ fontSize: 11, marginTop: 4, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                              {a.scheduled_at && <span>Scheduled {a.scheduled_at.slice(0, 19)}</span>}
                              {a.announced_at && <span>Sent {a.announced_at.slice(0, 19)}</span>}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="No announcements yet" />
            )}
          </Section>
        </>
      )}

      {/* ------------------------------------------------------------ Analytics */}
      {tab === 'analytics' && (analytics ? (
        <>
          <div className="grid-2">
            <Section title="Command usage" subtitle={`${analytics.total_events} total events`} flush>
              {analytics.command_usage?.length ? (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Command</th>
                        <th className="num">Count</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analytics.command_usage.map((cmd, i) => (
                        <tr key={i}>
                          <td className="mono-dim">{cmd.command}</td>
                          <td className="num">{cmd.count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title="No command usage yet" />
              )}
            </Section>

            <Section title="Active users (7d)" flush>
              {analytics.active_users?.length ? (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>User</th>
                        <th className="num">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analytics.active_users.map((u, i) => (
                        <tr key={i}>
                          <td>{u.username}</td>
                          <td className="num dim">{u.actions}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title="No active users" />
              )}
            </Section>
          </div>

          <div className="grid-2">
            <Section title="Bot activity (30d)">
              <SimpleBarChart data={analytics.command_timeline} labelKey="day" valueKey="count" />
            </Section>

            <Section title="Ticket volume (14d)">
              <SimpleBarChart data={ticketAnalytics?.volume_by_day} labelKey="day" valueKey="count" accent="var(--amber)" />
              <div style={{ display: 'flex', gap: 'var(--sp-4)', marginTop: 'var(--sp-4)', flexWrap: 'wrap' }}>
                <div className="dim" style={{ fontSize: 12 }}>Avg claim: <b style={{ color: 'var(--text)' }}>{ticketAnalytics?.avg_time_to_claim_minutes ?? '-'} min</b></div>
                <div className="dim" style={{ fontSize: 12 }}>Avg close: <b style={{ color: 'var(--text)' }}>{ticketAnalytics?.avg_time_to_close_minutes ?? '-'} min</b></div>
                <div className="dim" style={{ fontSize: 12 }}>Closed with reason: <b style={{ color: 'var(--text)' }}>{ticketAnalytics?.closed_with_reason ?? 0}</b></div>
              </div>
            </Section>
          </div>

          <Section title="Ticket volume by priority">
            <SimpleBarChart
              data={Object.entries(ticketAnalytics?.volume_by_priority || {}).map(([p, c]) => ({ priority: p, count: c }))}
              labelKey="priority"
              valueKey="count"
              accent="var(--green)"
            />
          </Section>
        </>
      ) : (
        <EmptyState title="No analytics yet" />
      ))}

      {/* ----------------------------------------------------------- Moderation */}
      {tab === 'moderation' && (
        <Section
          title="Moderation case history"
          subtitle={`${modCases?.total ?? 0} cases`}
          flush
        >
          <div className="toolbar" style={{ padding: 'var(--sp-3) var(--sp-4)', marginBottom: 0 }}>
            <input
              style={{ ...field, width: 220 }}
              placeholder="Filter by Discord user ID"
              aria-label="Filter by Discord user ID"
              value={modFilterUser}
              onChange={(e) => setModFilterUser(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') loadModCases(modFilterUser.trim()); }}
            />
            <button type="button" className="btn btn-sm" onClick={() => loadModCases(modFilterUser.trim())}>Apply</button>
            {modFilterUser && <button type="button" className="btn btn-sm" onClick={() => loadModCases('')}>Clear</button>}
          </div>

          {(modCases?.cases || []).length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Action</th>
                    <th>User</th>
                    <th>Moderator</th>
                    <th>Status</th>
                    <th>Reason</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {modCases.cases.map((c) => (
                    <tr key={c.id}>
                      <td className="mono-dim">#{c.id}</td>
                      <td style={{ color: 'var(--acc)' }}>{c.action_type}</td>
                      <td className="mono-dim">{c.user_id}</td>
                      <td className="mono-dim">{c.moderator_id}</td>
                      <td><Badge tone={c.active ? 'warn' : 'neutral'}>{c.active ? 'Active' : 'Resolved'}</Badge></td>
                      <td style={{ maxWidth: '40ch' }}>
                        <span className="dim">{c.reason || '(no reason)'}</span>
                        {c.expires_at && <div className="dim" style={{ fontSize: 11, marginTop: 2 }}>Expires {c.expires_at.slice(0, 16)}</div>}
                      </td>
                      <td className="dim" style={{ whiteSpace: 'nowrap' }}>{c.created_at?.slice(0, 19)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No moderation cases recorded" />
          )}
        </Section>
      )}

      {/* -------------------------------------------------------------- AutoMod */}
      {tab === 'automod' && (
        <Section
          title="AutoMod rules"
          subtitle="Stored in the bot database (automod_config) and read live by the bot. Enabled rules: warn logs a case to the mod log, timeout applies a 15-minute timeout, delete removes the message."
          flush
        >
          {(automodRules || []).length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Rule</th>
                    <th>Enabled</th>
                    <th>Action</th>
                    <th>Threshold</th>
                  </tr>
                </thead>
                <tbody>
                  {automodRules.map((rule) => (
                    <tr key={rule.rule_key}>
                      <td className="mono-dim" style={{ color: 'var(--acc)' }}>{rule.rule_key}</td>
                      <td>
                        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5, cursor: 'pointer' }}>
                          <input
                            type="checkbox"
                            checked={!!rule.enabled}
                            onChange={(e) => handleAutomodSave({ ...rule, enabled: e.target.checked })}
                            disabled={automodSaving === rule.rule_key}
                          />
                          {rule.enabled ? 'On' : 'Off'}
                        </label>
                      </td>
                      <td>
                        <select
                          style={{ ...fieldSm, width: 110 }}
                          aria-label={`${rule.rule_key} action`}
                          value={rule.action || 'warn'}
                          onChange={(e) => handleAutomodSave({ ...rule, action: e.target.value })}
                          disabled={automodSaving === rule.rule_key}
                        >
                          <option value="warn">warn</option>
                          <option value="timeout">timeout</option>
                          <option value="delete">delete</option>
                          <option value="log">log</option>
                        </select>
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <input
                            style={{ ...fieldSm, width: 76 }}
                            type="number"
                            step="0.1"
                            aria-label={`${rule.rule_key} threshold`}
                            value={rule.threshold ?? ''}
                            onChange={(e) => handleAutomodSave({ ...rule, threshold: e.target.value === '' ? null : Number(e.target.value) })}
                            disabled={automodSaving === rule.rule_key}
                          />
                          {automodSaving === rule.rule_key && <span className="dim" style={{ fontSize: 11 }}>Saving…</span>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No rules found">
              Rules are created when the bot first triggers an automod check. Defaults: spam (5/5s), excessive_mentions (8), excessive_caps (0.7).
            </EmptyState>
          )}
        </Section>
      )}

      {/* -------------------------------------------------------------- Appeals */}
      {tab === 'appeals' && (
        <Section
          title="Appeal review queue"
          subtitle={`${appeals.length} total. Approving an appeal enqueues a moderation_reverse action that the bot dispatcher picks up to unban or clear the timeout on Discord.`}
          flush
        >
          {(appeals || []).length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>User</th>
                    <th>Action</th>
                    <th>Status</th>
                    <th>Statement</th>
                    <th>Decision</th>
                    <th>Submitted</th>
                  </tr>
                </thead>
                <tbody>
                  {appeals.map((a) => (
                    <tr key={a.id}>
                      <td className="mono-dim">#{a.id}</td>
                      <td>{a.username || a.user_id || 'unknown'}</td>
                      <td>{a.action_type ? <Badge tone="neutral">{a.action_type}</Badge> : <span className="dim">-</span>}</td>
                      <td><Badge tone={a.status === 'pending' ? 'warn' : a.status === 'approved' ? 'ok' : 'err'}>{a.status}</Badge></td>
                      <td style={{ maxWidth: '44ch' }}><span className="dim">{a.statement}</span></td>
                      <td>
                        {a.status === 'pending' ? (
                          <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                            <input
                              style={{ ...fieldSm, width: 190 }}
                              placeholder="Resolution note (required to approve)"
                              aria-label={`Resolution note for appeal ${a.id}`}
                              value={appealResolution[a.id] || ''}
                              onChange={(e) => setAppealResolution({ ...appealResolution, [a.id]: e.target.value })}
                            />
                            <button type="button" className="btn btn-sm" onClick={() => handleAppealReview(a.id, 'approved')}>Approve</button>
                            <button type="button" className="btn btn-sm btn-danger" onClick={() => handleAppealReview(a.id, 'denied')}>Deny</button>
                          </div>
                        ) : (
                          <span className="dim" style={{ fontSize: 12 }}>
                            Reviewed {a.reviewed_at?.slice(0, 19)}{a.resolution ? ` - ${a.resolution}` : ''}
                          </span>
                        )}
                      </td>
                      <td className="dim" style={{ whiteSpace: 'nowrap' }}>{a.created_at?.slice(0, 19)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No appeals submitted" />
          )}
        </Section>
      )}

      {/* ------------------------------------------------------------ Allowlist */}
      {tab === 'allowlist' && (
        <>
          <Section title="Staff allowlist" subtitle="Source of truth checked by auth at login time (GitHub usernames and Discord user IDs). Env vars seed it on first boot.">
            <form onSubmit={handleAllowlistAdd} className="toolbar" style={{ marginBottom: 0 }}>
              <select
                style={{ ...field, width: 110 }}
                aria-label="Provider"
                value={allowlistForm.provider}
                onChange={(e) => setAllowlistForm({ ...allowlistForm, provider: e.target.value })}
              >
                <option value="github">github</option>
                <option value="discord">discord</option>
              </select>
              <input
                style={{ ...field, width: 220 }}
                placeholder={allowlistForm.provider === 'github' ? 'GitHub username' : 'Discord user ID'}
                aria-label={allowlistForm.provider === 'github' ? 'GitHub username' : 'Discord user ID'}
                value={allowlistForm.identifier}
                onChange={(e) => setAllowlistForm({ ...allowlistForm, identifier: e.target.value })}
                required
              />
              <input
                style={{ ...field, width: 190 }}
                placeholder="Display name (optional)"
                aria-label="Display name (optional)"
                value={allowlistForm.display}
                onChange={(e) => setAllowlistForm({ ...allowlistForm, display: e.target.value })}
              />
              <button className="btn btn-sm btn-primary" type="submit">Add</button>
              {allowlistStatus && <span className="dim" role="status" style={{ fontSize: 12 }}>{allowlistStatus}</span>}
            </form>
          </Section>

          <Section title="Current entries" subtitle={`${allowlist.length} total`} flush>
            {(allowlist || []).length ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Provider</th>
                      <th>Identifier</th>
                      <th>Display name</th>
                      <th>Added</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {allowlist.map((e) => (
                      <tr key={`${e.provider}-${e.identifier}`}>
                        <td><Badge tone={e.provider === 'github' ? 'accent' : 'warn'}>{e.provider}</Badge></td>
                        <td className="mono-dim">{e.identifier}</td>
                        <td className="dim">{e.display || '-'}</td>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{e.added_at?.slice(0, 19)}</td>
                        <td>
                          <button type="button" className="btn btn-sm btn-danger" onClick={() => handleAllowlistRemove(e.provider, e.identifier)}>Remove</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="Allowlist is empty">
                Env vars (APPROVED_GITHUB_USERS / APPROVED_DISCORD_USERS) seed it on first boot.
              </EmptyState>
            )}
          </Section>
        </>
      )}
    </div>
  );
}
