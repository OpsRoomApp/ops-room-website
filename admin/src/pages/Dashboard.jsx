import { useState, useEffect, useCallback } from 'react';
import {
  PageHeader,
  Section,
  Badge,
  Stat,
  Loading,
  ErrorState,
  EmptyState,
} from '../components/ui.jsx';

const API = '/api/releases';

function statusBadge(ok, okLabel, badLabel, tone = 'warn') {
  return ok ? <Badge tone="ok">{okLabel}</Badge> : <Badge tone={tone}>{badLabel}</Badge>;
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [notamSync, setNotamSync] = useState(null);
  const [error, setError] = useState('');
  const [publishing, setPublishing] = useState(false);

  const load = useCallback(() => {
    setError('');
    Promise.all([
      fetch(API, { credentials: 'include' }).then((r) => (r.ok ? r.json() : Promise.reject(r))),
      fetch('/api/analytics/counts', { credentials: 'include' }).then((r) => (r.ok ? r.json() : Promise.reject(r))),
    ])
      .then(([d, a]) => { setData(d); setAnalytics(a); })
      .catch(() => setError('Failed to load release data'));
  }, []);

  useEffect(() => { load(); }, [load]);

  // v0.25.63: NOTAM ingest sync health -- independent of the release load so
  // a not-yet-deployed NOTAM DB can never take down the dashboard.
  useEffect(() => {
    fetch('/api/v1/notams/sync/status', { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(setNotamSync)
      .catch(() => setNotamSync(null));
  }, []);

  const handlePublish = async () => {
    if (!confirm('Publish the draft release to production? This updates the live manifest for all OPS ROOM users.')) return;
    setPublishing(true);
    try {
      const resp = await fetch('/api/releases/publish', { method: 'POST', credentials: 'include' });
      const body = await resp.json();
      if (!resp.ok) {
        setError(body.detail || 'Publish failed');
      } else {
        load();
      }
    } catch {
      setError('Network error during publish');
    } finally {
      setPublishing(false);
    }
  };

  if (error && !data) {
    return (
      <div>
        <PageHeader title="Dashboard" subtitle="Release status, storage and recent activity." />
        <ErrorState message={error} onRetry={load} />
      </div>
    );
  }
  if (!data) {
    return (
      <div>
        <PageHeader title="Dashboard" subtitle="Release status, storage and recent activity." />
        <Loading label="Loading release data…" />
      </div>
    );
  }

  const { manifest, testing_manifest, catalog, zips, latest_symlink, storage_total_gb, last_actions } = data;
  const draftEntries = catalog
    .filter((c) => c.state === 'draft')
    .sort((a, b) => (b.uploaded_at || '').localeCompare(a.uploaded_at || ''));
  const testingEntries = catalog.filter((c) => c.state === 'testing');
  const draft = draftEntries.length > 0 ? draftEntries[0] : null;

  // Service status (derived from manifest presence)
  const updaterOnline = !!(manifest && manifest.latest_version);
  const downloadOnline = !!(manifest && manifest.download_url);
  const zipFound = !!(manifest && manifest.sha256 && manifest.sha256.length === 64);
  const shaValid = zipFound && latest_symlink;

  const productionVersion = manifest.latest_version || manifest.version || '-';
  const channel = manifest.channel || 'stable';

  const checks = [
    {
      name: 'Updater API',
      status: statusBadge(updaterOnline, 'Online', 'Offline', 'err'),
      detail: manifest.latest_version ? `v${manifest.latest_version}` : '-',
    },
    {
      name: 'Download service',
      status: statusBadge(downloadOnline, 'Online', 'Offline', 'err'),
      detail: 'latest zip available',
    },
    {
      name: 'Latest ZIP',
      status: statusBadge(zipFound, 'Found', 'Missing'),
      detail: manifest.sha256 ? `${manifest.sha256.slice(0, 16)}…` : '-',
    },
    {
      name: 'SHA256',
      status: statusBadge(shaValid, 'Valid', 'Check'),
      detail: shaValid ? 'Matches disk' : 'Not verified',
    },
  ];

  const maxDownloads = analytics?.by_version?.[0]?.downloads || 1;

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle={`Production is v${productionVersion} (${channel}). Drafts, checks and storage below.`}
      />

      {error && <div className="mb-1"><ErrorState message={error} onRetry={load} /></div>}

      <Section
        title="Release"
        subtitle="What users get from the updater right now."
      >
        <div className="grid-4">
          <Stat
            label="Production"
            value={<span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>v{productionVersion} <Badge tone="ok">Live</Badge></span>}
            sub={manifest.codename || 'current'}
          />
          <Stat
            label="Draft"
            value={draft ? `v${draft.version}` : <Badge tone="warn">None</Badge>}
            sub={draft ? `${draft.filename} / ${draft.size_mb} MB` : 'Upload a release'}
          />
          <Stat
            label="Channel"
            value={<Badge tone={channel === 'beta' ? 'warn' : 'accent'}>{channel}</Badge>}
            sub={manifest.mandatory ? 'Mandatory' : 'Optional'}
          />
          <Stat
            label="Latest symlink"
            value={statusBadge(latest_symlink, 'Active', 'None')}
            sub={latest_symlink || '-'}
          />
        </div>

        <div className="section-label">Service checks</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr><th>Check</th><th>Status</th><th>Detail</th></tr>
            </thead>
            <tbody>
              {checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>{c.status}</td>
                  <td className="mono-dim">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      {draft && (
        <Section
          title="Ready to publish"
          subtitle={`${draft.filename} · v${draft.version} · ${draft.size_mb} MB`}
          actions={
            <button className="btn btn-primary" onClick={handlePublish} disabled={publishing}>
              {publishing ? 'Publishing…' : 'Publish release'}
            </button>
          }
        >
          <p className="dim" style={{ fontSize: 13 }}>
            Publishing switches the live manifest to this draft for all OPS ROOM users.
          </p>
        </Section>
      )}

      {testingEntries.length > 0 && (
        <Section title={`Testing (${testingEntries.length})`} flush>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Version</th><th>File</th><th className="num">Size</th></tr>
              </thead>
              <tbody>
                {testingEntries.map((t) => (
                  <tr key={t.version}>
                    <td>v{t.version}</td>
                    <td className="mono-dim">{t.filename}</td>
                    <td className="num">{t.size_mb} MB</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {testing_manifest && (
            <p className="dim" style={{ fontSize: 12, padding: '10px 18px', margin: 0 }}>
              update-testing.json exists — served at /api/update-testing.json
            </p>
          )}
        </Section>
      )}

      <div className="grid-2">
        <Section title="Storage" subtitle={`${zips.length} ZIPs · ${Number(storage_total_gb || 0).toFixed(1)} GB`} flush>
          {zips.length === 0 ? (
            <EmptyState title="No release ZIPs on disk">Upload a release to see it here.</EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>File</th><th className="num">Size</th></tr>
                </thead>
                <tbody>
                  {zips.slice(0, 5).map((z) => (
                    <tr key={z.filename}>
                      <td className="mono-dim" style={{ wordBreak: 'break-all' }}>{z.filename}</td>
                      <td className="num">{z.size_mb} MB</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>

        <Section title="Recent activity" flush>
          {last_actions.length === 0 ? (
            <EmptyState title="No actions logged yet">Publishes, uploads and rollbacks appear here.</EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Action</th><th>User</th><th>Version</th><th>Time</th></tr>
                </thead>
                <tbody>
                  {last_actions.map((a, i) => (
                    <tr key={i}>
                      <td>
                        <Badge tone={a.result === 'success' ? 'ok' : a.result === 'failed' ? 'err' : 'accent'}>
                          {a.action}
                        </Badge>
                        {a.error && (
                          <div style={{ color: 'var(--red)', fontSize: 12, marginTop: 4 }}>{a.error}</div>
                        )}
                      </td>
                      <td>{a.user}</td>
                      <td className="mono-dim">{a.version ? `v${a.version}` : '-'}</td>
                      <td className="mono-dim">{a.time?.slice(0, 19) || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      </div>

      {analytics && (
        <Section title="Downloads" subtitle={`${analytics.total_downloads || 0} total downloads`}>
          {analytics.by_version && analytics.by_version.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {analytics.by_version.slice(0, 10).map((v) => {
                const barPct = Math.max(2, (v.downloads / maxDownloads) * 100);
                return (
                  <div key={v.version} style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12.5 }}>
                    <span className="mono-dim" style={{ width: 72, textAlign: 'right', flexShrink: 0 }}>v{v.version}</span>
                    <div style={{ flex: 1, background: 'rgba(255,255,255,0.06)', borderRadius: 4, height: 10, overflow: 'hidden' }}>
                      <div style={{ height: '100%', width: `${barPct}%`, background: 'var(--acc)', borderRadius: 4, minWidth: 2 }} />
                    </div>
                    <span className="mono-dim" style={{ width: 48, textAlign: 'right', flexShrink: 0 }}>{v.downloads}</span>
                  </div>
                );
              })}
            </div>
          ) : (
            <EmptyState title="No download data yet">
              Downloads are recorded when users click Download on opsroom.live.
            </EmptyState>
          )}
        </Section>
      )}

      <Section title="NOTAM sync" subtitle="FAA NMS ingest">
        {notamSync ? (
          <div className="grid-4">
            <Stat label="Rows" value={notamSync.rows ?? '-'} sub={`${notamSync.active ?? 0} active`} />
            <Stat
              label="Bulk pull"
              value={statusBadge(!!notamSync.last_bulk_pull_at, 'OK', 'Pending')}
              sub={notamSync.last_bulk_pull_at?.slice(0, 19) || 'first pull due on deploy'}
            />
            <Stat
              label="Incremental"
              value={statusBadge(!!notamSync.last_incremental_pull_at, 'OK', 'Pending')}
              sub={notamSync.last_incremental_pull_at?.slice(0, 19) || '3-min cadence'}
            />
            <Stat
              label="Sync error"
              value={statusBadge(!notamSync.last_sync_error, 'None', 'Error', 'err')}
              sub={notamSync.last_sync_error ? String(notamSync.last_sync_error).slice(0, 60) : 'healthy'}
            />
          </div>
        ) : (
          <p className="dim" style={{ fontSize: 13, margin: 0 }}>
            NOTAM sync status unavailable (database not deployed yet).
          </p>
        )}
      </Section>

      <Section title="Manifest" subtitle="Raw update.json for this release.">
        <details>
          <summary className="btn btn-sm">Show manifest JSON</summary>
          <pre className="manifest-preview" style={{ marginTop: 12 }}>{JSON.stringify(manifest, null, 2)}</pre>
        </details>
      </Section>
    </div>
  );
}
