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
const FLM_API = '/api/server/freellmapi';
const VOICE_API = '/api/voice/admin/usage';

const FALLBACK_LABELS = {
  STRIPE_SECRET_KEY: 'Stripe secret key',
  STRIPE_WEBHOOK_SECRET: 'Stripe webhook secret',
  AZURE_SPEECH_KEY: 'Azure speech key',
  AZURE_SPEECH_REGION: 'Azure speech region',
  ASSEMBLYAI_API_KEY: 'AssemblyAI key',
  RESEND_API_KEY: 'Resend key',
  FO_LLM_API_KEY: 'FO LLM API key',
  FO_LLM_BASE_URL: 'FreeLLMAPI URL',
  AZURE_TENANT_ID: 'Azure Cost Management tenant ID',
  AZURE_CLIENT_ID: 'Azure Cost Management client ID',
  AZURE_CLIENT_SECRET: 'Azure Cost Management client secret',
  AZURE_SUBSCRIPTION_ID: 'Azure Cost Management subscription ID',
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

function fmtBytes(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '-';
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(2)} GB`;
  if (n >= 1024 ** 2) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  if (n >= 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${n} B`;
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

  const [flm, setFlm] = useState(null);
  const [flmLoading, setFlmLoading] = useState(true);
  const [flmNotice, setFlmNotice] = useState('');
  const [flmError, setFlmError] = useState('');
  const [flmBusy, setFlmBusy] = useState('');
  const [setupCode, setSetupCode] = useState('');
  const [setupBusy, setSetupBusy] = useState(false);
  const [providerEdit, setProviderEdit] = useState('');
  const [providerDraft, setProviderDraft] = useState('');
  const [unifiedReveal, setUnifiedReveal] = useState('');

  const [voice, setVoice] = useState(null);
  const [voiceLoading, setVoiceLoading] = useState(true);
  const [voiceError, setVoiceError] = useState('');

  const [voiceKey, setVoiceKey] = useState(null);
  const [voiceKeyLoading, setVoiceKeyLoading] = useState(true);
  const [voiceKeyEditing, setVoiceKeyEditing] = useState(false);
  const [voiceKeyDraft, setVoiceKeyDraft] = useState('');
  const [voiceKeyBusy, setVoiceKeyBusy] = useState(false);
  const [voiceKeyNotice, setVoiceKeyNotice] = useState('');
  const [voiceKeyError, setVoiceKeyError] = useState('');

  const [studentKey, setStudentKey] = useState(null);
  const [studentKeyEditing, setStudentKeyEditing] = useState(false);
  const [studentKeyDraft, setStudentKeyDraft] = useState('');
  const [studentKeyBusy, setStudentKeyBusy] = useState(false);
  const [studentKeyNotice, setStudentKeyNotice] = useState('');
  const [studentKeyError, setStudentKeyError] = useState('');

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

  const loadFlm = useCallback(() => {
    setFlmLoading(true);
    return fetch(`${FLM_API}/status`, { credentials: 'include', cache: 'no-store' })
      .then(async (resp) => {
        const body = await readJson(resp);
        if (resp.ok && body && body.ok !== false) {
          setFlm(body);
          setFlmError('');
          return;
        }
        setFlm(body && typeof body === 'object' ? body : { ok: false, available: false, error: `http_${resp.status}` });
        if (resp.status === 401 || resp.status === 403) {
          setFlmError(errorMessage(body, 'Admin login is required.'));
        }
      })
      .catch(() => {
        setFlm({ ok: false, available: false, error: 'free_llm_unreachable', detail: '' });
      })
      .finally(() => setFlmLoading(false));
  }, []);

  const loadVoice = useCallback(() => {
    setVoiceLoading(true);
    return fetch(VOICE_API, { credentials: 'include', cache: 'no-store' })
      .then(async (resp) => {
        const body = await readJson(resp);
        if (!resp.ok || body.ok === false) {
          setVoiceError(errorMessage(body, `HTTP ${resp.status}`));
          setVoice(null);
          return;
        }
        setVoice(body);
        setVoiceError('');
      })
      .catch(() => {
        setVoiceError('Voice usage is not reachable.');
        setVoice(null);
      })
      .finally(() => setVoiceLoading(false));
  }, []);

  const loadVoiceKey = useCallback(() => {
    setVoiceKeyLoading(true);
    return fetch('/api/server/voice-key', { credentials: 'include', cache: 'no-store' })
      .then(async (resp) => {
        const body = await readJson(resp);
        if (!resp.ok || body.ok === false) {
          setVoiceKeyError(errorMessage(body, `HTTP ${resp.status}`));
          setStudentKeyError(errorMessage(body, `HTTP ${resp.status}`));
          return;
        }
        setVoiceKey(body.key || body.keys?.elevenlabs || null);
        setStudentKey(body.keys?.azure_student || null);
        setVoiceKeyError('');
        setStudentKeyError('');
      })
      .catch(() => {
        setVoiceKeyError('Voice key status is not reachable.');
        setStudentKeyError('Voice key status is not reachable.');
      })
      .finally(() => setVoiceKeyLoading(false));
  }, []);

  const saveVoiceKey = async () => {
    const value = voiceKeyDraft.trim();
    if (!value) {
      setVoiceKeyError('Paste the ElevenLabs key first.');
      return;
    }
    setVoiceKeyBusy(true);
    setVoiceKeyNotice('');
    setVoiceKeyError('');
    try {
      const resp = await fetch('/api/server/voice-key', {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setVoiceKeyError(errorMessage(body, `Could not save the ElevenLabs key (HTTP ${resp.status}).`));
        return;
      }
      setVoiceKey(body.key || body.keys?.elevenlabs || null);
      if (body.keys?.azure_student) setStudentKey(body.keys.azure_student);
      setVoiceKeyEditing(false);
      setVoiceKeyDraft('');
      setVoiceKeyNotice('ElevenLabs key saved. The voice relay picks it up at once, without a restart.');
      loadVoice();
    } catch {
      setVoiceKeyError('Network error while saving the ElevenLabs key. The key was not logged.');
    } finally {
      setVoiceKeyBusy(false);
    }
  };

  const saveStudentKey = async () => {
    const value = studentKeyDraft.trim();
    if (!value) {
      setStudentKeyError('Paste the Azure Speech student key first.');
      return;
    }
    setStudentKeyBusy(true);
    setStudentKeyNotice('');
    setStudentKeyError('');
    try {
      const resp = await fetch('/api/server/voice-key', {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ slot: 'azure_student', value }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setStudentKeyError(errorMessage(body, `Could not save the Azure Speech student key (HTTP ${resp.status}).`));
        return;
      }
      setStudentKey(body.keys?.azure_student || body.key || null);
      if (body.keys?.elevenlabs) setVoiceKey(body.keys.elevenlabs);
      setStudentKeyEditing(false);
      setStudentKeyDraft('');
      setStudentKeyNotice('Azure Speech student key saved. The voice relay tries it first and picks it up at once, without a restart.');
      loadVoice();
    } catch {
      setStudentKeyError('Network error while saving the Azure Speech student key. The key was not logged.');
    } finally {
      setStudentKeyBusy(false);
    }
  };

  const refreshAll = useCallback(() => {
    loadStatus();
    loadUsage();
    loadFlm();
    loadVoice();
    loadVoiceKey();
  }, [loadStatus, loadUsage, loadFlm, loadVoice, loadVoiceKey]);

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

  const completeFlmSetup = async () => {
    setSetupBusy(true);
    setFlmNotice('');
    setFlmError('');
    try {
      const resp = await fetch(`${FLM_API}/setup`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ setup_code: setupCode.trim() }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setFlmError(errorMessage(body, `Setup failed (HTTP ${resp.status}).`));
        return;
      }
      setSetupCode('');
      setFlmNotice('FreeLLMAPI setup is complete. Provider keys can now be managed here.');
      loadFlm();
      loadUsage();
    } catch {
      setFlmError('Network error while completing FreeLLMAPI setup.');
    } finally {
      setSetupBusy(false);
    }
  };

  const startProviderKey = (platform) => {
    setProviderEdit(platform);
    setProviderDraft('');
    setFlmNotice('');
    setFlmError('');
  };

  const cancelProviderKey = () => {
    setProviderEdit('');
    setProviderDraft('');
  };

  const saveProviderKey = async (provider) => {
    const value = providerDraft.trim();
    if (!value) {
      setFlmError(`Enter a key for ${provider.name} first.`);
      return;
    }
    setFlmBusy(`key:${provider.platform}`);
    setFlmNotice('');
    setFlmError('');
    try {
      const resp = await fetch(`${FLM_API}/providers/${encodeURIComponent(provider.platform)}/key`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key: value }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setFlmError(errorMessage(body, `Could not save the ${provider.name} key (HTTP ${resp.status}).`));
        return;
      }
      setProviderEdit('');
      setProviderDraft('');
      setFlmNotice(`${body.mode === 'replace' ? 'Replaced' : 'Added'} ${provider.name} key (${body.key?.masked || 'masked'}).`);
      loadFlm();
      loadUsage();
    } catch {
      setFlmError('Network error while saving the provider key.');
    } finally {
      setFlmBusy('');
    }
  };

  const toggleProvider = async (provider) => {
    const enabled = !provider.enabled;
    setFlmBusy(`toggle:${provider.platform}`);
    setFlmNotice('');
    setFlmError('');
    try {
      const resp = await fetch(`${FLM_API}/providers/${encodeURIComponent(provider.platform)}/toggle`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled }),
      });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setFlmError(errorMessage(body, `Could not ${enabled ? 'enable' : 'disable'} ${provider.name} (HTTP ${resp.status}).`));
        return;
      }
      setFlmNotice(`${provider.name} is now ${enabled ? 'enabled' : 'disabled'}.`);
      loadFlm();
      loadUsage();
    } catch {
      setFlmError('Network error while changing the provider.');
    } finally {
      setFlmBusy('');
    }
  };

  const revealUnified = async () => {
    setFlmBusy('reveal');
    setFlmNotice('');
    setFlmError('');
    try {
      const resp = await fetch(`${FLM_API}/unified-key/reveal`, { method: 'POST', credentials: 'include' });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setFlmError(errorMessage(body, `Could not show the unified key (HTTP ${resp.status}).`));
        return;
      }
      setUnifiedReveal(body.api_key || '');
      setFlmNotice('Unified key shown. Copy it now; it is masked again on reload.');
    } catch {
      setFlmError('Network error while showing the unified key.');
    } finally {
      setFlmBusy('');
    }
  };

  const copyUnified = async () => {
    if (!unifiedReveal) return;
    try {
      await navigator.clipboard.writeText(unifiedReveal);
      setFlmNotice('Unified key copied to the clipboard.');
    } catch {
      setFlmError('Could not copy automatically. Select the key field and copy it manually.');
    }
  };

  const useUnifiedKey = async () => {
    setFlmBusy('use');
    setFlmNotice('');
    setFlmError('');
    try {
      const resp = await fetch(`${FLM_API}/use-unified-key`, { method: 'POST', credentials: 'include' });
      const body = await readJson(resp);
      if (!resp.ok || body.ok === false) {
        setFlmError(errorMessage(body, `Could not set FO_LLM_API_KEY (HTTP ${resp.status}).`));
        return;
      }
      setUnifiedReveal('');
      setFlmNotice('Wrote FO_LLM_API_KEY from the unified key and requested an admin-api restart.');
      setTimeout(() => { loadStatus(); loadUsage(); loadFlm(); }, 3500);
    } catch {
      setFlmNotice('Restart requested. The admin API may reconnect shortly.');
    } finally {
      setFlmBusy('');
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
  const flmProviders = Array.isArray(flm?.providers) ? flm.providers : [];
  const flmDown = flm && (!flm.ok || flm.available === false);
  const flmDownText = (() => {
    const code = String(flm?.error || '');
    if (code === 'free_llm_unreachable') return 'FreeLLMAPI is not reachable.';
    if (code === 'free_llm_timeout') return 'FreeLLMAPI did not answer in time.';
    if (code === 'free_llm_auth_failed') return 'FreeLLMAPI rejected the admin API session.';
    if (code === 'free_llm_setup_required') return 'FreeLLMAPI setup is not complete yet.';
    return 'FreeLLMAPI is not reachable.';
  })();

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
            title="FreeLLMAPI providers"
            subtitle="Add or replace provider keys, toggle providers, and copy the unified key. Provider keys stay on the server."
            actions={
              <button type="button" className="btn btn-sm" onClick={loadFlm} disabled={flmLoading}>
                {flmLoading ? 'Loading…' : 'Refresh'}
              </button>
            }
          >
            {flmNotice && <div className="server-inline-notice mb-1" role="status">{flmNotice}</div>}
            {flmError && <div className="server-inline-error mb-1" role="alert">{flmError}</div>}
            {flmLoading && !flm ? (
              <Loading label="Loading FreeLLMAPI providers…" />
            ) : flmDown ? (
              <div className="server-usage-down" role="status">
                <Badge tone="warn">unavailable</Badge>
                <div className="server-usage-down-title">{flmDownText}</div>
                {flm?.detail ? <div className="server-usage-down-detail">{flm.detail}</div> : null}
              </div>
            ) : flm?.setup_needed ? (
              <div className="flm-setup-box">
                <div className="flm-setup-title">FreeLLMAPI needs its first-run setup.</div>
                <p className="dim flm-setup-copy">
                  Complete it once here. The server creates a private dashboard session and saves it on the server, so you never need the SSH tunnel.
                </p>
                <label htmlFor="flm-setup-code">Setup code (optional)</label>
                <div className="server-edit-controls">
                  <input
                    id="flm-setup-code"
                    className="server-input"
                    type="text"
                    value={setupCode}
                    onChange={(e) => setSetupCode(e.target.value)}
                    placeholder="Leave blank to read the code from the container logs"
                    autoComplete="off"
                    spellCheck={false}
                  />
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={completeFlmSetup}
                    disabled={setupBusy}
                  >
                    {setupBusy ? 'Completing setup…' : 'Complete setup'}
                  </button>
                </div>
                <div className="server-edit-hint">
                  Leave the field blank and the server reads the one-time code from the FreeLLMAPI container logs.
                </div>
              </div>
            ) : flm ? (
              <div className="flm-panel">
                <div className="flm-unified">
                  <div className="flm-unified-info">
                    <div className="flm-unified-title">
                      Unified key
                      <Badge tone={flm.unified_key?.present ? 'ok' : 'neutral'}>
                        {flm.unified_key?.present ? 'available' : 'not set'}
                      </Badge>
                      {flm.unified_key?.in_env && <Badge tone="ok">in use by FO relay</Badge>}
                    </div>
                    <span className="server-value-masked" title="Masked value, last 4 characters shown">
                      {flm.unified_key?.present ? (flm.unified_key.masked || `••••••••${flm.unified_key.last4 || ''}`) : 'not set'}
                    </span>
                  </div>
                  <div className="flm-unified-actions">
                    {flm.unified_key?.present && !unifiedReveal && (
                      <button type="button" className="btn btn-sm" onClick={revealUnified} disabled={flmBusy === 'reveal'}>
                        {flmBusy === 'reveal' ? 'Showing…' : 'Show unified key'}
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={useUnifiedKey}
                      disabled={!flm.unified_key?.present || flmBusy === 'use'}
                    >
                      {flmBusy === 'use' ? 'Applying…' : 'Use as FO_LLM_API_KEY and restart admin-api'}
                    </button>
                  </div>
                  {unifiedReveal && (
                    <div className="flm-reveal">
                      <input
                        id="flm-unified-key-value"
                        className="server-input flm-reveal-input"
                        type="text"
                        readOnly
                        value={unifiedReveal}
                        onFocus={(e) => e.target.select()}
                      />
                      <button type="button" className="btn btn-sm" onClick={copyUnified}>Copy</button>
                      <button type="button" className="btn btn-sm" onClick={() => setUnifiedReveal('')}>Hide</button>
                      <div className="server-edit-hint flm-reveal-hint">
                        Shown once for copying. It is masked again on reload and is never written to logs.
                      </div>
                    </div>
                  )}
                </div>

                {flmProviders.length === 0 ? (
                  <p className="dim flm-empty">FreeLLMAPI did not report any providers.</p>
                ) : (
                  <div className="flm-provider-list">
                    {flmProviders.map((provider) => {
                      const isEditing = providerEdit === provider.platform;
                      const busyKey = flmBusy === `key:${provider.platform}`;
                      const busyToggle = flmBusy === `toggle:${provider.platform}`;
                      return (
                        <div className="flm-provider" key={provider.platform}>
                          <div className="flm-provider-head">
                            <div className="flm-provider-id">
                              <span className="flm-provider-name">{provider.name}</span>
                              <span className="server-key-env">{provider.platform}</span>
                              {provider.keyless && <Badge tone="neutral">keyless</Badge>}
                              {provider.enabled ? (
                                <Badge tone="ok">enabled</Badge>
                              ) : provider.configured ? (
                                <Badge tone="warn">disabled</Badge>
                              ) : (
                                <Badge tone="neutral">not set</Badge>
                              )}
                            </div>
                            <div className="flm-provider-actions">
                              {!provider.keyless && !isEditing && (
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => startProviderKey(provider.platform)}
                                  disabled={flmBusy !== ''}
                                >
                                  {provider.configured ? 'Replace key' : 'Add key'}
                                </button>
                              )}
                              {(provider.configured || provider.keyless) && !isEditing && (
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => toggleProvider(provider)}
                                  disabled={flmBusy !== ''}
                                >
                                  {busyToggle ? 'Saving…' : provider.enabled ? 'Disable' : 'Enable'}
                                </button>
                              )}
                            </div>
                          </div>

                          {provider.keys?.length > 0 && (
                            <div className="flm-key-list">
                              {provider.keys.map((row) => (
                                <div className="flm-key-row" key={row.id}>
                                  <span className="server-value-masked" title="Masked key, last 4 characters shown">
                                    {row.masked_key || '••••••••'}
                                  </span>
                                  <Badge tone={row.enabled ? 'ok' : 'neutral'}>{row.enabled ? 'enabled' : 'disabled'}</Badge>
                                  {row.keyless ? <span className="dim">no key needed</span> : <span className="dim">{row.status}</span>}
                                </div>
                              ))}
                            </div>
                          )}

                          {isEditing && (
                            <div className="flm-key-edit">
                              <label htmlFor={`flm-key-${provider.platform}`}>
                                {provider.configured ? `Replace ${provider.name} key` : `Add ${provider.name} key`}
                              </label>
                              <div className="server-edit-controls">
                                <input
                                  id={`flm-key-${provider.platform}`}
                                  className="server-input"
                                  type="password"
                                  value={providerDraft}
                                  onChange={(e) => setProviderDraft(e.target.value)}
                                  placeholder={`Enter ${provider.name} key`}
                                  autoComplete="new-password"
                                  spellCheck={false}
                                  onKeyDown={(e) => {
                                    if (e.key === 'Enter') {
                                      e.preventDefault();
                                      saveProviderKey(provider);
                                    }
                                    if (e.key === 'Escape') cancelProviderKey();
                                  }}
                                />
                                <button
                                  type="button"
                                  className="btn btn-primary btn-sm"
                                  onClick={() => saveProviderKey(provider)}
                                  disabled={busyKey || !providerDraft.trim()}
                                >
                                  {busyKey ? 'Saving…' : provider.configured ? 'Replace key' : 'Add key'}
                                </button>
                                <button type="button" className="btn btn-sm" onClick={cancelProviderKey} disabled={busyKey}>
                                  Cancel
                                </button>
                              </div>
                              <div className="server-edit-hint">
                                The key goes to FreeLLMAPI from the server. After saving, only the masked value is shown.
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            ) : (
              <p className="dim">FreeLLMAPI provider status is not available.</p>
            )}
          </Section>

          <Section
            title="Voice relay"
            subtitle="ElevenLabs and Azure Speech keys, cloud voice providers, models, persistent cache and per-licence fair use."
            actions={
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => { loadVoice(); loadVoiceKey(); }}
                disabled={voiceLoading || voiceKeyLoading}
              >
                {voiceLoading || voiceKeyLoading ? 'Loading…' : 'Refresh'}
              </button>
            }
          >
            <div className="server-edit-box mb-1">
              <div className="server-provider-head">
                <span className="server-key-label">ElevenLabs API key</span>
                <Badge tone={voiceKey?.present ? 'ok' : 'neutral'}>{voiceKey?.present ? 'set' : 'not set'}</Badge>
              </div>
              {voiceKeyNotice && <div className="server-inline-notice mb-1" role="status">{voiceKeyNotice}</div>}
              {voiceKeyError && <div className="server-inline-error mb-1" role="alert">{voiceKeyError}</div>}
              {voiceKeyLoading && !voiceKey ? (
                <span className="dim">Loading key status…</span>
              ) : !voiceKeyEditing ? (
                <div className="server-edit-controls">
                  <span className="server-value-masked" title="Masked value, last 4 characters shown">
                    {voiceKey?.present ? (voiceKey.masked || `••••••••${voiceKey.last4 || ''}`) : 'not set'}
                  </span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setVoiceKeyEditing(true);
                      setVoiceKeyDraft('');
                      setVoiceKeyNotice('');
                      setVoiceKeyError('');
                    }}
                  >
                    {voiceKey?.present ? 'Replace key' : 'Add key'}
                  </button>
                </div>
              ) : (
                <>
                  <label htmlFor="voice-elevenlabs-key">New ElevenLabs API key</label>
                  <div className="server-edit-controls">
                    <input
                      id="voice-elevenlabs-key"
                      className="server-input"
                      type="password"
                      value={voiceKeyDraft}
                      onChange={(e) => setVoiceKeyDraft(e.target.value)}
                      placeholder="Paste the ElevenLabs key"
                      autoComplete="new-password"
                      spellCheck={false}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          saveVoiceKey();
                        }
                        if (e.key === 'Escape') {
                          setVoiceKeyEditing(false);
                          setVoiceKeyDraft('');
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={saveVoiceKey}
                      disabled={voiceKeyBusy || !voiceKeyDraft.trim()}
                    >
                      {voiceKeyBusy ? 'Saving…' : 'Save key'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => { setVoiceKeyEditing(false); setVoiceKeyDraft(''); }}
                      disabled={voiceKeyBusy}
                    >
                      Cancel
                    </button>
                  </div>
                </>
              )}
              <div className="server-edit-hint">
                The full key is never shown or sent back. Saving sends it over HTTPS, writes the server voice env file and marks the relay to pick it up at once. No restart is needed.
              </div>
            </div>
            <div className="server-edit-box mb-1">
              <div className="server-provider-head">
                <span className="server-key-label">Azure Speech student key</span>
                <Badge tone={studentKey?.present ? 'ok' : 'neutral'}>{studentKey?.present ? 'set' : 'not set'}</Badge>
              </div>
              {studentKeyNotice && <div className="server-inline-notice mb-1" role="status">{studentKeyNotice}</div>}
              {studentKeyError && <div className="server-inline-error mb-1" role="alert">{studentKeyError}</div>}
              {voiceKeyLoading && !studentKey ? (
                <span className="dim">Loading key status…</span>
              ) : !studentKeyEditing ? (
                <div className="server-edit-controls">
                  <span className="server-value-masked" title="Masked value, last 4 characters shown">
                    {studentKey?.present ? (studentKey.masked || `••••••••${studentKey.last4 || ''}`) : 'not set'}
                  </span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setStudentKeyEditing(true);
                      setStudentKeyDraft('');
                      setStudentKeyNotice('');
                      setStudentKeyError('');
                    }}
                  >
                    {studentKey?.present ? 'Replace key' : 'Add key'}
                  </button>
                </div>
              ) : (
                <>
                  <label htmlFor="voice-azure-student-key">New Azure Speech student key</label>
                  <div className="server-edit-controls">
                    <input
                      id="voice-azure-student-key"
                      className="server-input"
                      type="password"
                      value={studentKeyDraft}
                      onChange={(e) => setStudentKeyDraft(e.target.value)}
                      placeholder="Paste the Azure Speech student key 1 (free tier F0, germanywestcentral)"
                      autoComplete="new-password"
                      spellCheck={false}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          saveStudentKey();
                        }
                        if (e.key === 'Escape') {
                          setStudentKeyEditing(false);
                          setStudentKeyDraft('');
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={saveStudentKey}
                      disabled={studentKeyBusy || !studentKeyDraft.trim()}
                    >
                      {studentKeyBusy ? 'Saving…' : 'Save key'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => { setStudentKeyEditing(false); setStudentKeyDraft(''); }}
                      disabled={studentKeyBusy}
                    >
                      Cancel
                    </button>
                  </div>
                </>
              )}
              <div className="server-edit-hint">
                Free tier F0 key for region germanywestcentral. Tried first for every Azure voice. On quota exhausted (429), auth failure or timeout the paid key answers in the same request. The paid key itself is not edited here. The full key is never shown or sent back; saving applies at once, no restart.
              </div>
            </div>
            {voiceLoading && !voice ? (
              <Loading label="Loading voice usage…" />
            ) : voiceError ? (
              <div className="server-usage-down" role="status">
                <Badge tone="warn">unavailable</Badge>
                <div className="server-usage-down-title">Voice usage is not available.</div>
                <div className="server-usage-down-detail">{voiceError}</div>
              </div>
            ) : voice ? (
              <>
                <div className="server-provider-meta mb-1">
                  <Badge tone={(voice.providers_configured || []).length ? 'ok' : 'neutral'}>
                    cloud: {(voice.providers_configured || []).join(', ') || 'none'}
                  </Badge>
                  <Badge tone={voice.local?.available ? 'ok' : 'neutral'}>
                    local: {voice.local?.available ? voice.local?.model || 'available' : 'not installed'}
                  </Badge>
                  <Badge tone="neutral">fair use {fmtNumber(voice.fair_use_daily_chars)} chars / licence / day</Badge>
                </div>
                <div className="server-provider-meta mb-1">
                  <span>ElevenLabs routine: {voice.elevenlabs_models?.routine || '-'}</span>
                  <span>hero: {voice.elevenlabs_models?.hero || '-'}</span>
                  <span>cache: {fmtNumber(voice.cache?.entries)} entries · {fmtBytes(voice.cache?.bytes)} · {fmtNumber(voice.cache?.pinned_entries)} pinned</span>
                  <span>test spend: {fmtNumber(voice.test?.cloud_chars)} cloud chars ({fmtNumber(voice.test?.azure_chars)} Azure, {fmtNumber(voice.test?.elevenlabs_chars)} ElevenLabs)</span>
                  {voice.azure_keys && (
                    <>
                      <span>
                        Azure student F0 ({voice.azure_keys.month}): {fmtNumber(voice.azure_keys.student?.chars_month)} / {fmtNumber(voice.azure_keys.student?.monthly_chars_cap)} chars used, {fmtNumber(voice.azure_keys.student?.failures_month)} failures{voice.azure_keys.student?.configured ? '' : ' (key not set)'}
                      </span>
                      <span>
                        Azure paid fallback ({voice.azure_keys.month}): {fmtNumber(voice.azure_keys.paid?.chars_month)} chars, {fmtNumber(voice.azure_keys.paid?.failures_month)} failures
                      </span>
                    </>
                  )}
                </div>
                <div className="section-label">Cloud voice usage today ({voice.day})</div>
                {(voice.licences || []).length === 0 ? (
                  <p className="dim server-usage-empty">No cloud voice usage recorded today.</p>
                ) : (
                  <div className="server-platform-list">
                    {(voice.licences || []).map((row) => (
                      <div className="server-platform-row" key={row.licence_id}>
                        <span className="server-platform-name">{row.label || row.licence_id}</span>
                        <span className="server-platform-numbers">
                          {fmtNumber(row.chars)} / {fmtNumber(row.cap)} chars · {fmtNumber(row.remaining)} left · {fmtNumber(row.requests)} req · {row.percent}%
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="server-edit-hint">
                  Fair use counts cloud characters per licence per UTC day. Cache hits and local voice lines do not count.
                </div>
              </>
            ) : (
              <p className="dim">Voice usage is not available.</p>
            )}
          </Section>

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

