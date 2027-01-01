import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './download.css';

export default function Download() {
  const [manifest, setManifest] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    fetch('/api/update.json')
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => setManifest(data))
      .catch(() => setError('Could not fetch release information. The update server may be unreachable.'));
  }, []);

  const version = manifest?.latest_version || manifest?.version || '';
  const downloadUrl = manifest?.download_url || manifest?.url || '';
  const installerUrl = manifest?.installer_url || '';
  const sha256 = (installerUrl ? manifest?.installer_sha256 : '') || manifest?.sha256 || '';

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
        description="Download the latest version of OPS ROOM for Windows. Works with Microsoft Flight Simulator 2020 and 2024 and X-Plane 12."
        path="/download"
      />

      <section className="page dl-page">
        <div className="container">
          <div className="page-head">
            <h1>Download Ops Room.</h1>
            <p className="lead">Free for MSFS 2020, MSFS 2024 and X-Plane 12. No account needed.</p>
          </div>

          {error && (
            <div className="callout dl-error" role="alert">
              <span>{error}</span>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>
                Reload page
              </button>
            </div>
          )}

          <div className="dl-card">
            {manifest ? (
              <>
                <p className="dl-ver">OPS ROOM v{version}</p>
                <p className="dl-sub">Windows 10 or 11. Installer (.exe).</p>
                <div className="dl-actions">
                  <a className="btn btn-primary dl-main-btn" href={installerUrl || downloadUrl} rel="noopener noreferrer" onClick={handleDownload}>
                    Download installer
                  </a>
                  {installerUrl && downloadUrl && (
                    <a className="dl-alt" href={downloadUrl} rel="noopener noreferrer" onClick={handleDownload}>Portable ZIP</a>
                  )}
                </div>
                {sha256 && (
                  <dl className="dl-meta">
                    <div><dt>SHA-256</dt><dd className="mono" title={sha256}>{sha256.slice(0, 16)}…</dd></div>
                  </dl>
                )}
              </>
            ) : !error ? (
              <div className="dl-card dl-card--loading" aria-busy="true">
                <span className="dl-skel dl-skel-title" />
                <span className="dl-skel dl-skel-sub" />
                <span className="dl-skel dl-skel-btn" />
                <span className="sr-only">Loading release information…</span>
              </div>
            ) : null}
          </div>

          <figure className="dl-shot">
            <img
              src={shotWebp('status-board-099.png', 800)}
              srcSet={shotWebpSet('status-board-099.png')}
              sizes="(max-width: 1280px) calc(100vw - 40px), 1120px"
              alt="OPS ROOM Status Board with a Lufthansa A320 flight loaded"
              width={1600}
              height={1000}
              loading="lazy"
              decoding="async"
            />
          </figure>

          <div className="dl-links">
            <Link to="/getting-started" className="text-link">Setup guide</Link>
            <Link to="/changelog" className="text-link">Changelog</Link>
            <Link to="/support" className="text-link">Support</Link>
          </div>
        </div>
      </section>
    </>
  );
}
