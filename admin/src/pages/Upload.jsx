import { useState, useRef } from 'react';
import ReleaseNotesEditor from '../components/ReleaseNotesEditor.jsx';
import { PageHeader, Section, Badge, ErrorState } from '../components/ui.jsx';

const API = '/api/releases/upload';
const INSTALLER_API = '/api/releases/upload-installer';

export default function Upload() {
  const [file, setFile] = useState(null);
  const [channel, setChannel] = useState('stable');
  const [mandatory, setMandatory] = useState(false);
  const [notes, setNotes] = useState('');
  const [codename, setCodename] = useState('');
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef(null);

  // Installer (EXE) state
  const [instFile, setInstFile] = useState(null);
  const [instUploading, setInstUploading] = useState(false);
  const [instResult, setInstResult] = useState(null);
  const [instError, setInstError] = useState('');
  const [instDragOver, setInstDragOver] = useState(false);
  const instFileRef = useRef(null);

  const handleFile = (f) => {
    if (!f) return;
    const name = f.name || '';
    const re = /^OPS_ROOM_v\d+_\d+_\d+_Public_Windows_x64\.zip$/;
    if (!re.test(name)) {
      setError('Filename must match: OPS_ROOM_vX_XX_XX_Public_Windows_x64.zip');
      return;
    }
    setFile(f);
    setError('');
    setResult(null);
  };

  const handleInstFile = (f) => {
    if (!f) return;
    const name = f.name || '';
    const re = /^OPS_ROOM_Setup_\d+\.\d+\.\d+\.exe$/;
    if (!re.test(name)) {
      setInstError('Filename must match: OPS_ROOM_Setup_X.Y.Z.exe');
      return;
    }
    setInstFile(f);
    setInstError('');
    setInstResult(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) return;

    setUploading(true);
    setError('');
    setResult(null);

    const form = new FormData();
    form.append('file', file);
    form.append('channel', channel);
    form.append('mandatory', String(mandatory));
    form.append('notes', notes);
    form.append('codename', codename);

    try {
      const resp = await fetch(API, { method: 'POST', credentials: 'include', body: form });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setError(body.detail || `Upload failed (HTTP ${resp.status})`);
      } else {
        setResult(body);
        setFile(null);
        setNotes('');
        setCodename('');
        if (fileRef.current) fileRef.current.value = '';
      }
    } catch {
      setError('Network error during upload');
    } finally {
      setUploading(false);
    }
  };

  const handleInstSubmit = async (e) => {
    e.preventDefault();
    if (!instFile) return;

    setInstUploading(true);
    setInstError('');
    setInstResult(null);

    const form = new FormData();
    form.append('file', instFile);

    try {
      const resp = await fetch(INSTALLER_API, { method: 'POST', credentials: 'include', body: form });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setInstError(body.detail || `Upload failed (HTTP ${resp.status})`);
      } else {
        setInstResult(body);
        setInstFile(null);
        if (instFileRef.current) instFileRef.current.value = '';
      }
    } catch {
      setInstError('Network error during upload');
    } finally {
      setInstUploading(false);
    }
  };

  const selectedFile = (f) => (
    <p style={{ color: 'var(--acc)', margin: 0 }}>
      <strong>{f.name}</strong>
      <br />
      <span className="dim">{(f.size / (1024 * 1024)).toFixed(1)} MB</span>
    </p>
  );

  return (
    <>
      <PageHeader
        title="Upload"
        subtitle="Upload a release ZIP to stage it. Nothing reaches users until you publish it from the Dashboard."
      />

      <form onSubmit={handleSubmit}>
        <Section title="Release ZIP" subtitle="Filename: OPS_ROOM_vX_XX_XX_Public_Windows_x64.zip">
          <div
            className={`upload-zone ${dragOver ? 'dragover' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setDragOver(false); handleFile(e.dataTransfer.files[0]); }}
            onClick={() => fileRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileRef.current?.click(); } }}
          >
            {file ? selectedFile(file) : (
              <p>Drop a release ZIP here or click to select.<br />Filename: OPS_ROOM_vX_XX_XX_Public_Windows_x64.zip</p>
            )}
            <input
              ref={fileRef}
              type="file"
              accept=".zip"
              style={{ display: 'none' }}
              onChange={(e) => handleFile(e.target.files[0])}
            />
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: 'var(--sp-4)',
              marginTop: 'var(--sp-4)',
            }}
          >
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="upload-channel">Channel</label>
              <select id="upload-channel" value={channel} onChange={(e) => setChannel(e.target.value)}>
                <option value="stable">stable</option>
                <option value="beta">beta</option>
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="upload-mandatory">Mandatory update</label>
              <select
                id="upload-mandatory"
                value={String(mandatory)}
                onChange={(e) => setMandatory(e.target.value === 'true')}
              >
                <option value="false">No (optional)</option>
                <option value="true">Yes (mandatory)</option>
              </select>
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="upload-codename">Codename (optional)</label>
              <input
                id="upload-codename"
                value={codename}
                onChange={(e) => setCodename(e.target.value)}
                placeholder='e.g. "Polish Pass"'
              />
            </div>
          </div>

          <div className="form-group" style={{ marginTop: 'var(--sp-4)', marginBottom: 0 }}>
            <ReleaseNotesEditor value={notes} onChange={setNotes} />
            <p className="dim" style={{ fontSize: '12px', marginTop: 'var(--sp-2)' }}>
              The same notes feed the website changelog and the Discord bot, which posts new releases to
              #release-notes and #downloads. Pasted markdown is rendered safely.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--sp-3)', flexWrap: 'wrap', marginTop: 'var(--sp-4)' }}>
            <button className="btn btn-primary" type="submit" disabled={!file || uploading}>
              {uploading ? 'Uploading...' : 'Upload & stage'}
            </button>
            {!file && !uploading && <span className="dim" style={{ fontSize: '12px' }}>Select a ZIP to continue.</span>}
          </div>

          {error && <div className="mt-1"><ErrorState message={error} /></div>}
        </Section>
      </form>

      {result && (
        <Section
          title="Staged"
          actions={<Badge tone="ok">Upload complete</Badge>}
          subtitle={`Version ${result.version} is staged. Publish it from the Dashboard.`}
        >
          <pre className="manifest-preview" style={{ margin: 0 }}>{JSON.stringify(result, null, 2)}</pre>
        </Section>
      )}

      <form onSubmit={handleInstSubmit}>
        <Section
          title="Installer (optional)"
          subtitle="Store the matching OPS_ROOM_Setup_X.Y.Z.exe. Publishing advertises it in update.json so installer-managed installs update via the installer; loose-folder installs keep using the ZIP."
        >
          <div
            className={`upload-zone ${instDragOver ? 'dragover' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setInstDragOver(true); }}
            onDragLeave={() => setInstDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setInstDragOver(false); handleInstFile(e.dataTransfer.files[0]); }}
            onClick={() => instFileRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); instFileRef.current?.click(); } }}
          >
            {instFile ? selectedFile(instFile) : (
              <p>Drop the installer EXE here or click to select.<br />Filename: OPS_ROOM_Setup_X.Y.Z.exe</p>
            )}
            <input
              ref={instFileRef}
              type="file"
              accept=".exe"
              style={{ display: 'none' }}
              onChange={(e) => handleInstFile(e.target.files[0])}
            />
          </div>

          <div style={{ marginTop: 'var(--sp-4)' }}>
            <button className="btn" type="submit" disabled={!instFile || instUploading}>
              {instUploading ? 'Uploading...' : 'Upload installer'}
            </button>
          </div>

          {instError && <div className="mt-1"><ErrorState message={instError} /></div>}
          {instResult && (
            <div className="mt-1" role="status" style={{ display: 'flex', alignItems: 'center', gap: 'var(--sp-2)', flexWrap: 'wrap' }}>
              <Badge tone="ok">Stored</Badge>
              <span className="dim" style={{ fontSize: '13px' }}>
                {instResult.installer_filename} (v{instResult.version}, {instResult.installer_size_mb} MB)
                attached. Publish the version to advertise it in update.json.
              </span>
            </div>
          )}
        </Section>
      </form>
    </>
  );
}
