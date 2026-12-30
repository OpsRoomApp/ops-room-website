import { useEffect, useRef, useState } from 'react';
import { PageHeader, Section, Badge, Loading, ErrorState } from '../components/ui.jsx';

const API = '/api/admin/voice';
const PROVIDERS = ['elevenlabs', 'azure', 'local'];
const STT_PROVIDERS = ['assemblyai', 'parakeet'];

function fmtTime(value) {
  if (!value) return 'never';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString();
}

export default function Voice() {
  const [config, setConfig] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [previewing, setPreviewing] = useState('');
  const [previewError, setPreviewError] = useState('');
  const [rowError, setRowError] = useState('');
  const audioRef = useRef(null);

  const load = () => {
    setLoading(true);
    fetch(API, { credentials: 'include', cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => {
        setConfig(data.config);
        setHistory(data.history || []);
        setError('');
      })
      .catch(() => setError('Failed to load voice settings.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); return () => { if (audioRef.current) { audioRef.current.pause(); URL.revokeObjectURL(audioRef.current.src); } }; }, []);

  const setRow = (index, patch) => {
    setConfig((c) => ({ ...c, rows: c.rows.map((r, i) => (i === index ? { ...r, ...patch } : r)) }));
  };
  const setVoice = (index, provider, value) => {
    setConfig((c) => ({ ...c, rows: c.rows.map((r, i) => (i === index ? { ...r, voices: { ...r.voices, [provider]: value } } : r)) }));
  };
  const setStt = (patch) => setConfig((c) => ({ ...c, stt: { ...c.stt, ...patch } }));

  const validate = () => {
    for (const row of config.rows) {
      const provider = row.tts_provider;
      if (!(row.voices || {})[provider]) {
        return { id: row.id, message: `${row.label}: no ${provider === 'elevenlabs' ? 'ElevenLabs' : provider === 'azure' ? 'Azure' : 'Local'} voice id for the selected provider.` };
      }
      const speed = Number(row.speed);
      if (!(speed >= 0.5 && speed <= 2.0)) return { id: row.id, message: `${row.label}: speed must be between 0.5 and 2.0.` };
      if (row.id === 'fo_sana' && speed > 1.2) return { id: row.id, message: 'Sana (first officer): speed must not be above 1.2.' };
    }
    return null;
  };

  const publish = async () => {
    setNotice(''); setError(''); setRowError('');
    const bad = validate();
    if (bad) { setRowError(bad.id); setError(bad.message); return; }
    setBusy('publish');
    try {
      const r = await fetch(`${API}/publish`, {
        method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rows: config.rows, stt: config.stt }),
      });
      const data = await r.json();
      if (!r.ok || !data.ok) throw new Error(data.detail || 'Publish failed');
      setConfig(data.config);
      setRowError('');
      setNotice(`Published version ${data.config.version}.`);
      load();
    } catch (e) {
      setRowError('');
      setError(e.message || 'Publish failed');
    } finally { setBusy(''); }
  };

  const rollback = async () => {
    if (!window.confirm('Restore the previous published voice config?')) return;
    setBusy('rollback'); setNotice(''); setError('');
    try {
      const r = await fetch(`${API}/rollback`, { method: 'POST', credentials: 'include' });
      const data = await r.json();
      if (!r.ok || !data.ok) throw new Error(data.detail || 'Rollback failed');
      setConfig(data.config);
      setNotice(`Restored previous config as version ${data.config.version}.`);
      load();
    } catch (e) {
      setError(e.message || 'Rollback failed');
    } finally { setBusy(''); }
  };

  const preview = async (row) => {
    setPreviewError(''); setPreviewing(row.id);
    try {
      const provider = row.tts_provider;
      const r = await fetch(`${API}/preview`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider, voice: (row.voices || {})[provider] || '', speed: row.speed }),
      });
      if (!r.ok) {
        let detail = 'Preview failed.';
        try { detail = (await r.json()).detail || detail; } catch { /* ignore */ }
        throw new Error(detail);
      }
      const blob = await r.blob();
      if (audioRef.current) { audioRef.current.pause(); URL.revokeObjectURL(audioRef.current.src); }
      const audio = new Audio(URL.createObjectURL(blob));
      audioRef.current = audio;
      await audio.play();
    } catch (e) {
      setPreviewError(e.message || 'Preview failed.');
    } finally { setPreviewing(''); }
  };

  if (loading) return <Loading label="Loading voice settings" />;
  if (!config) return <ErrorState message={error || 'Failed to load voice settings.'} onRetry={() => { setError(''); load(); }} />;

  const stt = config.stt || {};

  return (
    <>
      <PageHeader
        title="Voice"
        subtitle="TTS, STT and voices for every user."
        actions={(
          <div className="voice-publish">
            <span className="voice-all"><b>Applies to all users</b></span>
            <button type="button" className="btn btn-primary btn-sm" disabled={busy !== ''} onClick={publish}>
              {busy === 'publish' ? 'Publishing...' : 'Publish'}
            </button>
          </div>
        )}
      />

      {error && <div className="voice-alert voice-alert--err" role="alert">{error}</div>}
      {notice && <div className="voice-alert voice-alert--ok">{notice}</div>}
      {previewError && <div className="voice-alert voice-alert--err">{previewError}</div>}

      <div className="voice-status">
        <Badge tone="accent">Version {config.version}</Badge>
        <span>Last published <b>{fmtTime(config.published_at)}</b> by <b>{config.published_by || 'nobody yet'}</b></span>
        <button type="button" className="btn btn-sm voice-rollback" disabled={busy !== '' || history.length === 0} onClick={rollback}>
          {busy === 'rollback' ? 'Restoring...' : `Roll back to v${history[0]?.version ?? '-'}`}
        </button>
      </div>

      <Section title="Voices" subtitle="One row per speaker. Pick the provider and its voice id.">
        <div className="voice-table-wrap">
          <table className="voice-table">
            <thead>
              <tr>
                <th rowSpan="2">Speaker</th>
                <th rowSpan="2">TTS provider</th>
                {PROVIDERS.map((p) => <th key={p} colSpan="1">{p === 'elevenlabs' ? 'ElevenLabs voice id' : p === 'azure' ? 'Azure voice id' : 'Local voice id'}</th>)}
                <th rowSpan="2">Speed</th>
                <th rowSpan="2">Enabled</th>
                <th rowSpan="2">Preview</th>
              </tr>
            </thead>
            <tbody>
              {config.rows.map((row, i) => (
                <tr key={row.id} className={`${!row.enabled ? 'is-off' : ''}${rowError === row.id ? ' has-error' : ''}`}>
                  <td className="voice-name">{row.label}</td>
                  <td>
                    <select value={row.tts_provider} onChange={(e) => setRow(i, { tts_provider: e.target.value })}>
                      {PROVIDERS.map((p) => <option key={p} value={p}>{p === 'elevenlabs' ? 'ElevenLabs' : p === 'azure' ? 'Azure' : 'Local'}</option>)}
                    </select>
                  </td>
                  {PROVIDERS.map((p) => (
                    <td key={p}>
                      <input className="voice-input" type="text" value={(row.voices || {})[p] || ''} placeholder="voice id"
                        aria-label={`${row.label} ${p} voice id`}
                        onChange={(e) => setVoice(i, p, e.target.value)} />
                    </td>
                  ))}
                  <td>
                    <input className="voice-input voice-speed" type="number" min="0.5" max="2" step="0.05" value={row.speed}
                      aria-label={`${row.label} speed`} onChange={(e) => setRow(i, { speed: Number(e.target.value) })} />
                  </td>
                  <td className="voice-center">
                    <input type="checkbox" checked={!!row.enabled} aria-label={`${row.label} enabled`} onChange={(e) => setRow(i, { enabled: e.target.checked })} />
                  </td>
                  <td className="voice-center">
                    <button type="button" className="btn btn-sm" disabled={previewing === row.id} onClick={() => preview(row)}>
                      {previewing === row.id ? 'Rendering...' : 'Play'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="voice-note">Preview plays the current provider and voice id through the relay. Nothing changes for users until Publish. Provider keys stay on Server and are masked there.</p>
      </Section>

      <Section title="Speech to text" subtitle="Cloud transcription provider and caps for the speech relay.">
        <div className="voice-stt-grid">
          <label>Provider
            <select value={stt.provider || 'assemblyai'} onChange={(e) => setStt({ provider: e.target.value })}>
              {STT_PROVIDERS.map((p) => <option key={p} value={p}>{p === 'assemblyai' ? 'AssemblyAI relay' : 'Local Parakeet'}</option>)}
            </select>
          </label>
          <label>Relay URL
            <input type="text" value={stt.relay_url || ''} onChange={(e) => setStt({ relay_url: e.target.value })} />
          </label>
          <label>Monthly cap (minutes)
            <input type="number" min="1" value={stt.monthly_cap_minutes ?? 120} onChange={(e) => setStt({ monthly_cap_minutes: Number(e.target.value) })} />
          </label>
          <label>Per-minute cap (seconds)
            <input type="number" min="1" max="3600" value={stt.per_minute_cap_seconds ?? 60} onChange={(e) => setStt({ per_minute_cap_seconds: Number(e.target.value) })} />
          </label>
        </div>
        <div className="voice-cap-state">
          <span>Cap state</span>
          <Badge tone="neutral">Published: {(stt.provider || 'assemblyai') === 'parakeet' ? 'Local Parakeet' : 'AssemblyAI relay'}</Badge>
          <span>{stt.monthly_cap_minutes ?? 120} min / month · {stt.per_minute_cap_seconds ?? 60} s / minute</span>
        </div>
      </Section>
    </>
  );
}
