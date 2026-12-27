import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import './download.css';

const NOTES_MD = { h1: 'h2', h2: 'h3', h3: 'h4', h4: 'h5' };

/*
 * Published notes open with their own title (for example
 * "# OPS ROOM v0.25.1 Release Notes"). The page already shows the version
 * above the notes, so drop that first title. Two headings in a row add
 * nothing and push the real notes down.
 */
function stripReleaseTitle(md) {
  if (!md) return '';
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  let i = 0;
  while (i < lines.length && lines[i].trim() === '') i += 1;
  if (i < lines.length && /^#{1,2}\s+OPS ROOM\s+v?\d/i.test(lines[i].trim())) {
    i += 1;
    while (i < lines.length && lines[i].trim() === '') i += 1;
  }
  return lines.slice(i).join('\n');
}

export default function Download() {
  const [manifest, setManifest] = useState(null);
  const [rawNotes, setRawNotes] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([
      fetch('/api/update.json').then((r) => (r.ok ? r.json() : Promise.reject(r))),
      fetch('/api/public/releases').then((r) => (r.ok ? r.json() : Promise.reject(r))),
    ])
      .then(([manifestData, releasesData]) => {
        setManifest(manifestData);
        const releases = releasesData?.releases || [];
        const mv = manifestData?.latest_version || manifestData?.version || '';
        const rel = releases.find((r) => r.version === mv) || releases[0];
        if (rel?.notes) setRawNotes(rel.notes);
      })
      .catch(() => setError('Could not fetch release information. The update server may be unreachable.'));
  }, []);

  const version = manifest?.latest_version || manifest?.version || '';
  const downloadUrl = manifest?.download_url || manifest?.url || '';
  const installerUrl = manifest?.installer_url || '';
  const codename = manifest?.codename || '';
  const channel = manifest?.channel || 'stable';
  const sha256 = manifest?.sha256 || '';
  const notes = manifest?.notes || '';
  const noteMarkdown = stripReleaseTitle(rawNotes);
  const noteText = stripReleaseTitle(notes);

  const handleDownload = () => {
    if (downloadUrl) {
      fetch('/api/analytics/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version }),
      }).catch(() => {});
    }
  };

  return (
    <>
      <SEO
        title={PAGE_TITLES.download}
        description="Download the latest version of OPS ROOM for Windows. Single-click installer with automatic updates."
        path="/download"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Downloads</span>
            <h1>OPS ROOM for Windows.</h1>
            <p className="lead">
              Free stable release for Microsoft Flight Simulator 2020 and 2024. The installer is
              recommended. A portable ZIP is there for PCs without admin rights.
            </p>
          </div>

          {error && (
            <div className="callout dl-error" role="alert">
              <span>{error}</span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>
                Reload page
              </button>
            </div>
          )}

          <div className="dl-layout">
            <div className="dl-main">
              {manifest ? (
                <div className="surface surface-pad dl-card">
                  <div className="dl-card-top">
                    <div>
                      <p className="dl-ver">OPS ROOM v{version}</p>
                      <p className="muted small">
                        Windows 10 or 11 · Free
                        {codename ? ` · ${codename}` : ''}
                      </p>
                    </div>
                    <span className="pill"><span className="dot" style={{ color: 'var(--green)' }} />{channel}</span>
                  </div>

                  <div className="btn-row dl-actions">
                    <a
                      className="btn btn-primary dl-main-btn"
                      href={installerUrl || downloadUrl}
                      rel="noopener noreferrer"
                      onClick={handleDownload}
                    >
                      Download installer
                    </a>
                    {installerUrl && downloadUrl && (
                      <a className="btn btn-secondary" href={downloadUrl} rel="noopener noreferrer" onClick={handleDownload}>
                        Portable ZIP
                      </a>
                    )}
                    <Link className="btn btn-ghost" to="/changelog">Changelog</Link>
                  </div>

                  <dl className="dl-meta">
                    <div><dt>Version</dt><dd>v{version}</dd></div>
                    {installerUrl && <div><dt>Format</dt><dd>Installer (.exe)</dd></div>}
                    {sha256 && <div><dt>SHA-256</dt><dd className="mono">{sha256.slice(0, 16)}…</dd></div>}
                  </dl>
                </div>
              ) : !error ? (
                <div className="surface surface-pad dl-card dl-card--loading" aria-busy="true">
                  <div className="dl-skel-top">
                    <div>
                      <span className="dl-skel dl-skel-title" />
                      <span className="dl-skel dl-skel-sub" />
                    </div>
                    <span className="dl-skel dl-skel-pill" />
                  </div>
                  <div className="dl-skel-row">
                    <span className="dl-skel dl-skel-btn" />
                    <span className="dl-skel dl-skel-btn" />
                    <span className="dl-skel dl-skel-ghost" />
                  </div>
                  <div className="dl-skel-meta">
                    <span className="dl-skel dl-skel-item" />
                    <span className="dl-skel dl-skel-item" />
                    <span className="dl-skel dl-skel-item" />
                  </div>
                  <span className="sr-only">Loading release information…</span>
                </div>
              ) : null}

              {(noteMarkdown || noteText) && (
                <div className="dl-notes">
                  <h2>Release notes</h2>
                  {noteMarkdown ? (
                    <div className="prose">
                      <ReactMarkdown remarkPlugins={[remarkGfm]} components={NOTES_MD}>{noteMarkdown}</ReactMarkdown>
                    </div>
                  ) : (
                    <p className="prose" style={{ whiteSpace: 'pre-wrap' }}>{noteText}</p>
                  )}
                </div>
              )}
            </div>

            <aside className="dl-aside">
              <div className="callout">
                <strong>New here?</strong> Follow the <Link to="/getting-started">Install and Setup Guide</Link>.
                It walks through every screen from download to first flight.
              </div>

              <div className="dl-side">
                <h3>Before you install</h3>
                <ul className="check-list">
                  <li>Runs as a standard user. No admin rights are needed.</li>
                  <li>Installs into your user profile and updates itself on startup.</li>
                  <li>The installer checks the SHA-256 hash before install.</li>
                  <li>WebView2 is installed automatically if it is missing.</li>
                  <li>All your data stays on your PC.</li>
                </ul>
              </div>

              <div className="dl-side">
                <h3>Need help?</h3>
                <p className="muted small">
                  Installer problems, telemetry issues, or aircraft adapter questions:
                  see <Link to="/support">Support</Link>, the <Link to="/getting-started">Setup Guide</Link>,
                  or <Link to="/documentation">Documentation</Link>.
                </p>
              </div>
            </aside>
          </div>
        </div>
      </section>
    </>
  );
}
