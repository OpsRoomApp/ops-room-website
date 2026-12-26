import { useState, useCallback, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Badge,
  Stat,
  Loading,
  ErrorState,
  EmptyState,
} from '../components/ui.jsx';

const API = '/api/health';

function checkBadge(status) {
  return status === 'PASS'
    ? <Badge tone="ok">Pass</Badge>
    : <Badge tone="err">Fail</Badge>;
}

function detailText(detail) {
  if (detail && typeof detail === 'object') {
    return Object.entries(detail)
      .filter(([, v]) => v !== null && v !== undefined && String(v) !== '')
      .map(([k, v]) => `${k}=${v}`)
      .join(' / ');
  }
  return detail ? String(detail) : '';
}

export default function Health() {
  const [data, setData] = useState(null);
  const [diag, setDiag] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState('health');
  const [testStatus, setTestStatus] = useState('');

  const check = useCallback(() => {
    setLoading(true);
    setError('');
    Promise.all([
      fetch(API, { credentials: 'include' }).then((r) => (r.ok ? r.json() : Promise.reject(r))),
      tab === 'diag' ? fetch(`${API}/diagnostics`, { credentials: 'include' }).then((r) => (r.ok ? r.json() : Promise.reject(r))) : Promise.resolve(null),
    ])
      .then(([d, di]) => { setData(d); setDiag(di); setError(''); })
      .catch((err) => {
        console.error('Health check failed:', err);
        setError(err?.status ? `Health check failed (HTTP ${err.status})` : 'Health check failed — is the admin API running?');
      })
      .finally(() => setLoading(false));
  }, [tab]);

  useEffect(() => { check(); }, [check]);

  const runNotificationTest = async () => {
    setTestStatus('Testing…');
    try {
      const resp = await fetch(`${API}/test-notify`, { method: 'POST', credentials: 'include' });
      const body = await resp.json();
      setTestStatus(body.ok ? 'Test sent. Check your notification channel.' : (body.detail || 'Test failed'));
    } catch {
      setTestStatus('Network error during test');
    }
  };

  return (
    <div>
      <PageHeader
        title="Health"
        subtitle="Public site, updater manifests and release storage."
        actions={
          <button className="btn btn-sm" onClick={check} disabled={loading}>
            {loading ? 'Checking…' : 'Refresh'}
          </button>
        }
      />

      <Tabs
        tabs={[
          { id: 'health', label: 'Health' },
          { id: 'diag', label: 'Diagnostics' },
        ]}
        value={tab}
        onChange={setTab}
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={check} />
          <p className="dim" style={{ fontSize: 12, marginTop: 8 }}>
            Make sure the admin API is running: <code>cd admin-api &amp;&amp; uvicorn main:app --host 0.0.0.0 --port 8000</code>
          </p>
        </div>
      )}

      {loading && !data && !error && <Loading label="Checking system health…" />}

      {tab === 'health' && data && (
        <>
          <Section title="Overview" subtitle={`${data.passed}/${data.total} checks passed${data.failed > 0 ? ` · ${data.failed} failed` : ''}`}>
            <div className="grid-3">
              <Stat
                label="Overall"
                value={data.healthy ? <Badge tone="ok">Healthy</Badge> : <Badge tone="err">Degraded</Badge>}
                sub={data.healthy ? 'All checks pass' : 'At least one check fails'}
              />
              <Stat label="Passed" value={`${data.passed}/${data.total}`} sub="checks" />
              <Stat label="Failed" value={data.failed || 0} sub={data.failed > 0 ? 'needs attention' : 'none'} />
            </div>
          </Section>

          <Section title="Checks" flush>
            {data.checks.length === 0 ? (
              <EmptyState title="No checks reported" />
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Check</th><th>Status</th><th>Detail</th></tr>
                  </thead>
                  <tbody>
                    {data.checks.map((c, i) => (
                      <tr key={i}>
                        <td>{c.name}</td>
                        <td>{checkBadge(c.status)}</td>
                        <td className="mono-dim" style={{ wordBreak: 'break-word' }}>{detailText(c.detail)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          <Section
            title="Notification test"
            subtitle="Verify that alerting and webhook delivery is functional."
            actions={
              <button className="btn btn-sm" onClick={runNotificationTest}>Send test alert</button>
            }
          >
            <p className="dim" style={{ fontSize: 13, margin: 0 }} role="status">
              {testStatus || 'No test sent in this session.'}
            </p>
          </Section>
        </>
      )}

      {tab === 'diag' && loading && !diag && !error && <Loading label="Loading diagnostics…" />}

      {tab === 'diag' && diag && (
        <>
          <Section title="Manifests">
            <div className="grid-2">
              <div>
                <div className="section-label" style={{ marginTop: 0 }}>Production manifest</div>
                <pre className="manifest-preview">{JSON.stringify(diag.production_manifest, null, 2)}</pre>
              </div>
              <div>
                <div className="section-label" style={{ marginTop: 0 }}>
                  Live fetch ({diag.live_manifest_fetch?.status})
                </div>
                <pre className="manifest-preview">{JSON.stringify(diag.live_manifest_fetch?.data, null, 2)}</pre>
              </div>
            </div>
            <div className="section-label">Testing manifest</div>
            <pre className="manifest-preview">{JSON.stringify(diag.testing_manifest, null, 2)}</pre>
          </Section>

          <Section title="Releases directory" subtitle={diag.releases_directory?.path}>
            <div className="grid-3">
              <Stat label="ZIP files" value={diag.releases_directory?.zip_count ?? '-'} />
              <Stat label="Directory exists" value={diag.releases_directory?.exists ? <Badge tone="ok">Yes</Badge> : <Badge tone="err">No</Badge>} />
              <Stat label="Latest symlink" value={diag.latest_symlink_target || '(none)'} />
            </div>
            {diag.releases_directory?.zips?.length > 0 && (
              <>
                <div className="section-label">Files</div>
                <div className="manifest-preview" style={{ maxHeight: 180 }}>
                  {diag.releases_directory.zips.map((z) => (
                    <div key={z} style={{ wordBreak: 'break-all' }}>{z}</div>
                  ))}
                </div>
              </>
            )}
          </Section>
        </>
      )}
    </div>
  );
}
