import { Fragment, useCallback, useEffect, useState } from 'react';
import {
  PageHeader,
  Section,
  Badge,
  Loading,
  ErrorState,
  EmptyState,
} from '../components/ui.jsx';

const STATUS_API = '/api/server/status';
const USAGE_API = '/api/server/usage';

const FALLBACK_LABELS = {
  STRIPE_SECRET_KEY: 'Stripe secret key',
  STRIPE_WEBHOOK_SECRET: 'Stripe webhook secret',
  AZURE_SPEECH_KEY: 'Azure speech key',
  AZURE_SPEECH_REGION: 'Azure speech region',
  ASSEMBLYAI_API_KEY: 'AssemblyAI key',
  RESEND_API_KEY: 'Resend key',
  FO_LLM_API_KEY: 'FO LLM API key',
  FO_LLM_BASE_URL: 'FreeLLMAPI URL',
};

const PROVIDER_TONES = {
  healthy: 'ok',
  rate_limited: 'warn',
  invalid: 'err',
  unknown: 'neutral',
};

const PROVIDER_LABELS = {
  healthy: 'healthy',
  rate_limited: 'rate limited',
  invalid: 'failing',
  unknown: 'unknown',
};

function isSecretKey(name) {
  return /(KEY|SECRET|TOKEN|PASSWORD)$/i.test(String(name || ''));
}

function keyLabel(key) {
  return key.label || FALLBACK_LABELS[key.name] || key.name;
}

function fmtTime(value) {
  if (value === null || value === undefined || value === '') return '-';
  if (typeof value === 'number') {
    const ms = value > 1e12 ? value : value * 1000;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? '-' : d.toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
  }
  const text = String(value);
  const d = new Date(text);
  if (!Number.isNaN(d.getTime()) && /T|Z/.test(text)) {
    return d.toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
  }
  return text.slice(0, 19).replace('T', ' ');
}

function fmtNumber(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '-';
  return n.toLocaleString();
}

async function readJson(resp) {
  try {
    return await resp.json();
  } catch {
    return {};
  }
}

function errorMessage(body, fallback) {
  return body?.detail || body?.error || fallback;
}

function usageDownText(usage) {
  const code = String(usage?.error || '');
  if (code === 'not_configured' || code === 'key_missing' || code === 'free_llm_not_configured') {
    return 'FreeLLMAPI key is not configured on the server.';
  }
  if (code === 'free_llm_auth_failed') {
    return 'FreeLLMAPI rejected the configured key.';
  }
  if (code === 'free_llm_unreachable' || code === 'upstream_unavailable') {
    return 'FreeLLMAPI is not reachable.';
  }
  if (code === 'free_llm_timeout' || code === 'upstream_timeout') {
    return 'FreeLLMAPI did not answer in time.';
  }
  return 'FreeLLMAPI is not reachable.';
}

export default function Server() {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [usage, setUsage] = useState(null);
  const [usageLoading, setUsageLoading] = useState(true);

  const [editing, setEditing] = useState('');
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState('');
  const [saveNotice, setSaveNotice] = useState('');
  const [saveError, setSaveError] = useState('');

  const [restarting, setRestarting] = useState('');
  const [restartNotice, setRestartNotice] = useState('');
  const [restartError, setRestartError] = useState('');

  const loadStatus = useCallback(() => {
    setLoading(true);
    setError('');
    return fetch(STATUS_API, { credentials: 'include' })
      .then(async (resp) => {
        const body = await readJson(resp);
        if (!resp.ok || body.ok === false) {
          throw new Error(errorMessage(body, `HTTP ${resp.status}`));
        }
        setStatus(body);
      })
      .catch((err) => {
        setError(err?.message ? `Failed to load server status: ${err.message}` : 'Failed to load server status.');
      })
      .finally(() => setLoading(false));
  }, []);

  const loadUsage = useCallback(() => {
    setUsageLoading(true);
    return fetch(USAGE_API, { credentials: 'include' })
      .then(async (resp) => {
        const body = await readJson(resp);
        if (!resp.ok) {
          setUsage({ ok: false, available: false, error: body?.error || `http_${resp.status}`, detail: body?.detail || '' });
          return;
        }
        setUsage(body);
      })
      .catch(() => {
        setUsage({ ok: false, available: false, error: 'free_llm_unreachable', detail: '' });
      })
      .finally(() => setUsageLoading(false));
  }, []);

  const refreshAll = useCallback(() => {
    loadStatus();
    loadUsage();
  }, [loadStatus, loadUsage]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const startEdit = (key) => {
    setEditing(key.name);
    setDraft('');
    setSaveNotice('');
    setSaveError('');
  };

  const cancelEdit = () => {
    setEditing('');
    setDraft('');
    setSaveNotice('');
    setSaveError('');
  };

  const saveKey = async (key) => {
    const value = draft.trim();
    if (!value) {
      setSaveError('Enter a new value first.');
      return;
    }
    setSaving(key.name);
    setSaveNotice('');
    setSaveError('');
    try {
      const resp = await fetch(`${STATUS_API.replace('/status', '')}/keys/${encodeURIComponent(key.name)}`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setSaveError(errorMessage(body, `Could not save ${keyLabel(key)} (HTTP ${resp.status}).`));
        return;
      }
      setStatus((prev) => {
        if (!prev) return prev;
        const keys = (prev.keys || []).map((item) => (item.name === key.name ? body.key : item));
        return {
          ...prev,
          keys,
          restart_needed: body.restart_needed !== undefined ? body.restart_needed : prev.restart_needed,
        };
      });
      setEditing('');
      setDraft('');
      const needsRestart = body.restart_needed ?? body.key?.restart_needed;
      setSaveNotice(`Saved ${keyLabel(key)}.${body.backup ? ` Backup: ${body.backup}.` : ''}${needsRestart ? ' Restart needed to apply.' : ''}`);
    } catch {
      setSaveError('Network error while saving the key. Nothing was shown or logged.');
    } finally {
      setSaving('');
    }
  };

  const restartOne = async (container) => {
    setRestarting(container);
    setRestartNotice('');
    setRestartError('');
    try {
      const resp = await fetch(`/api/server/restart/${encodeURIComponent(container)}`, {
        method: 'POST',
        credentials: 'include',
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setRestartError(errorMessage(body, `Could not restart ${container} (HTTP ${resp.status}).`));
        return;
      }
      setStatus((prev) => (prev ? { ...prev, last_restart: body.last_restart || prev.last_restart } : prev));
      const results = Array.isArray(body.results) ? body.results : [];
      const failed = results.filter((r) => !r.ok);
      if (failed.length > 0) {
        setRestartError(failed.map((r) => `${r.container}: ${r.message || 'failed'}`).join(' · '));
      } else {
        setRestartNotice(`Restart requested for ${container}.`);
      }
      if (container !== 'opsroom-admin-api') {
        setTimeout(() => { loadStatus(); loadUsage(); }, 1200);
      }
    } catch {
      setRestartNotice('Restart requested. The admin API may reconnect shortly.');
    } finally {
      setRestarting('');
    }
  };

  const restartAll = async () => {
    if (!window.confirm('Restart every whitelisted OPS ROOM container? The admin panel may disconnect briefly.')) {
      return;
    }
    setRestarting('__all__');
    setRestartNotice('');
    setRestartError('');
    try {
      const resp = await fetch('/api/server/restart-all', { method: 'POST', credentials: 'include' });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setRestartError(errorMessage(body, `Could not restart all containers (HTTP ${resp.status}).`));
        return;
      }
      setStatus((prev) => (prev ? { ...prev, last_restart: body.last_restart || prev.last_restart } : prev));
      const results = Array.isArray(body.results) ? body.results : [];
      const failed = results.filter((r) => !r.ok);
      if (failed.length > 0) {
        setRestartError(failed.map((r) => `${r.container}: ${r.message || 'failed'}`).join(' · '));
      } else {
        setRestartNotice('Restart requested for all OPS ROOM containers.');
      }
    } catch {
      setRestartNotice('Restart requested. The admin API may reconnect shortly.');
    } finally {
      setRestarting('');
    }
  };

  const keys = status?.keys || [];
  const containers = (status?.containers || []).filter((c) => c.whitelisted !== false);
  const anyRestartNeeded = Boolean(status?.restart_needed) || keys.some((k) => k.restart_needed);
  const lastRestart = status?.last_restart || null;
  const hasRestart = Boolean(
    lastRestart && lastRestart.container && lastRestart.status !== 'none' && lastRestart.ok !== null && lastRestart.ok !== undefined
  );
  const providers = Array.isArray(usage?.providers) ? usage.providers : [];
  const byPlatform = Array.isArray(usage?.by_platform)
    ? usage.by_platform
    : Array.isArray(usage?.byPlatform)
      ? usage.byPlatform
      : [];
  const usageDown = usage && (!usage.ok || usage.available === false);

  return (
    <div>
      <PageHeader
        title="Server"
        subtitle="OPS ROOM environment keys, container restarts and FreeLLMAPI usage."
        actions={
          <button type="button" className="btn btn-sm" onClick={refreshAll} disabled={loading || usageLoading}>
            {loading || usageLoading ? 'Refreshing…' : 'Refresh'}
          </button>
        }
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={loadStatus} />
        </div>
      )}

      {loading && !status && !error && <Loading label="Loading server status…" />}

      {status && (
        <>
          {anyRestartNeeded && (
            <div className="server-restart-banner mb-1" role="status">
              <Badge tone="warn">Restart needed</Badge>
              <span>Environment changes are on disk. Restart the affected container to apply them.</span>
            </div>
          )}

          <div className="server-split">
            <Section
              title="Environment keys"
              subtitle="Masked values only. Edits write the server .env with a timestamped backup."
              actions={anyRestartNeeded ? <Badge tone="warn">Restart needed</Badge> : <Badge tone="ok">In sync</Badge>}
              flush
            >
              {saveNotice && !saveError && (
                <div className="server-inline-notice" role="status">{saveNotice}</div>
              )}
              {saveError && (
                <div className="server-inline-error" role="alert">{saveError}</div>
              )}
              {keys.length === 0 ? (
                <EmptyState title="No managed keys">The server did not report any managed environment keys.</EmptyState>
              ) : (
                <div className="table-wrap">
                  <table className="data-table server-keys-table">
                    <thead>
                      <tr>
                        <th>Key</th>
                        <th>Value</th>
                        <th>State</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {keys.map((key) => {
                        const isEditing = editing === key.name;
                        const secret = isSecretKey(key.name);
                        return (
                          <Fragment key={key.name}>
                            <tr>
                              <td>
                                <div className="server-key-label">{keyLabel(key)}</div>
                                <div className="server-key-env">{key.name}</div>
                              </td>
                              <td>
                                <span className="server-value-masked" title="Masked value, last 4 characters shown">
                                  {key.present ? (key.masked || `••••••••${key.last4 || ''}`) : 'not set'}
                                </span>
                              </td>
                              <td>
                                <div className="server-key-state">
                                  <Badge tone={key.present ? 'ok' : 'neutral'}>{key.present ? 'set' : 'not set'}</Badge>
                                  {key.restart_needed && <Badge tone="warn">restart needed</Badge>}
                                </div>
                              </td>
                              <td>
                                {!isEditing ? (
                                  <button type="button" className="btn btn-sm" onClick={() => startEdit(key)}>
                                    Edit
                                  </button>
                                ) : (
                                  <button type="button" className="btn btn-sm" onClick={cancelEdit}>
                                    Cancel
                                  </button>
                                )}
                              </td>
                            </tr>
                            {isEditing && (
                              <tr className="server-edit-row">
                                <td colSpan={4}>
                                  <div className="server-edit-box">
                                    <label htmlFor={`server-key-${key.name}`}>
                                      New value for {keyLabel(key)} ({key.name})
                                    </label>
                                    <div className="server-edit-controls">
                                      <input
                                        id={`server-key-${key.name}`}
                                        className="server-input"
                                        type={secret ? 'password' : 'text'}
                                        value={draft}
                                        onChange={(e) => setDraft(e.target.value)}
                                        placeholder={secret ? 'Enter new secret value' : 'Enter new value'}
                                        autoComplete="new-password"
                                        spellCheck={false}
                                        onKeyDown={(e) => {
                                          if (e.key === 'Enter') {
                                            e.preventDefault();
                                            saveKey(key);
                                          }
                                          if (e.key === 'Escape') cancelEdit();
                                        }}
                                      />
                                      <button
                                        type="button"
                                        className="btn btn-primary btn-sm"
                                        onClick={() => saveKey(key)}
                                        disabled={saving === key.name || !draft.trim()}
                                      >
                                        {saving === key.name ? 'Saving…' : 'Save'}
                                      </button>
                                    </div>
                                    <div className="server-edit-hint">
                                      The current value is never shown. Saving creates a backup and marks restart needed.
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>

            <Section
              title="FreeLLMAPI usage"
              subtitle="Read-only usage and provider health."
              actions={
                <button type="button" className="btn btn-sm" onClick={loadUsage} disabled={usageLoading}>
                  {usageLoading ? 'Loading…' : 'Refresh'}
                </button>
              }
            >
              {usageLoading && !usage ? (
                <Loading label="Loading usage…" />
              ) : usageDown ? (
                <div className="server-usage-down" role="status">
                  <Badge tone="warn">unavailable</Badge>
                  <div className="server-usage-down-title">{usageDownText(usage)}</div>
                  {usage?.detail ? <div className="server-usage-down-detail">{usage.detail}</div> : null}
                </div>
              ) : usage ? (
                <div className="server-usage">
                  <div className="grid-2 server-usage-stats">
                    <div className="stat">
                      <div className="stat-label">Requests</div>
                      <div className="stat-value">{fmtNumber(usage.requests)}</div>
                      <div className="stat-sub">{usage.month || 'current month'}</div>
                    </div>
                    <div className="stat">
                      <div className="stat-label">Tokens</div>
                      <div className="stat-value">{fmtNumber(usage.tokens)}</div>
                      <div className="stat-sub">{usage.resetsAt ? `resets ${fmtTime(usage.resetsAt)}` : 'monthly ledger'}</div>
                    </div>
                  </div>

                  <div className="section-label">Providers</div>
                  {providers.length === 0 ? (
                    <p className="dim server-usage-empty">No provider status reported yet.</p>
                  ) : (
                    <div className="server-provider-list">
                      {providers.map((p) => {
                        const statusKey = String(p.status || 'unknown').toLowerCase();
                        return (
                          <div className="server-provider" key={p.platform || p.name || statusKey}>
                            <div className="server-provider-head">
                              <span className="server-provider-name">{p.name || p.platform || 'provider'}</span>
                              <Badge tone={PROVIDER_TONES[statusKey] || 'neutral'}>
                                {PROVIDER_LABELS[statusKey] || statusKey}
                              </Badge>
                            </div>
                            <div className="server-provider-meta">
                              <span>{p.keys ?? 0} key{(p.keys ?? 0) === 1 ? '' : 's'}</span>
                              {p.requests_remaining_pct !== undefined && p.requests_remaining_pct !== null && (
                                <span>{p.requests_remaining_pct}% requests left</span>
                              )}
                              {p.resume_at && <span>resumes {fmtTime(p.resume_at)}</span>}
                            </div>
                            {p.last_error && <div className="server-provider-error">{p.last_error}</div>}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="section-label">Served by platform</div>
                  {byPlatform.length === 0 ? (
                    <p className="dim server-usage-empty">No requests recorded this month.</p>
                  ) : (
                    <div className="server-platform-list">
                      {byPlatform.map((row, index) => (
                        <div className="server-platform-row" key={`${row.platform || 'platform'}-${index}`}>
                          <span className="server-platform-name">{row.platform || row.name || 'unknown'}</span>
                          <span className="server-platform-numbers">
                            {fmtNumber(row.requests)} req · {fmtNumber(row.tokens)} tok
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <p className="dim">Usage is not available.</p>
              )}
            </Section>
          </div>

          <Section
            title="Restarts"
            subtitle="Whitelisted OPS ROOM containers only."
            actions={
              <button
                type="button"
                className="btn btn-sm btn-danger"
                onClick={restartAll}
                disabled={restarting !== '' || containers.length === 0}
              >
                {restarting === '__all__' ? 'Restarting all…' : 'Restart all'}
              </button>
            }
          >
            {restartNotice && <div className="server-inline-notice mb-1" role="status">{restartNotice}</div>}
            {restartError && <div className="server-inline-error mb-1" role="alert">{restartError}</div>}

            {containers.length === 0 ? (
              <EmptyState title="No containers configured" />
            ) : (
              <div className="server-restart-list">
                {containers.map((c) => (
                  <div className="server-restart-row" key={c.name}>
                    <span className="server-container-name">{c.name}</span>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => restartOne(c.name)}
                      disabled={restarting !== ''}
                    >
                      {restarting === c.name ? 'Restarting…' : 'Restart'}
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="server-last-restart">
              <span className="section-label" style={{ margin: 0 }}>Last restart</span>
              {hasRestart ? (
                <div className="server-last-restart-line">
                  <Badge tone={lastRestart.ok ? 'ok' : 'err'}>{lastRestart.ok ? 'ok' : 'failed'}</Badge>
                  <span className="server-container-name">{lastRestart.container || '-'}</span>
                  <span className="dim">{fmtTime(lastRestart.time)}</span>
                  {lastRestart.message && <span className="dim server-last-message">{lastRestart.message}</span>}
                </div>
              ) : (
                <span className="dim">No restart requested yet.</span>
              )}
            </div>
          </Section>
        </>
      )}
    </div>
  );
}

