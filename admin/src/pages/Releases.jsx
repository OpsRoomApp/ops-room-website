import { useState, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const API = '/api/releases';

const STATE_TONE = { draft: 'warn', testing: 'accent', published: 'ok', archived: 'err' };
const STATE_LABELS = { draft: 'Draft', testing: 'Testing', published: 'Published', archived: 'Archived' };

export default function Releases() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('all');
  const [stateMsg, setStateMsg] = useState('');

  const load = () => {
    fetch(API, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(setData)
      .catch(() => setError('Failed to load releases'));
  };

  useEffect(() => { load(); }, []);

  const handleState = async (version, newState) => {
    if (!confirm(`Set v${version} to ${newState.toUpperCase()}?`)) return;
    setStateMsg('');
    try {
      const resp = await fetch(`${API}/state/${version}`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state: newState }),
      });
      const body = await resp.json();
      if (!resp.ok) {
        setStateMsg(body.detail || 'Failed');
      } else {
        setStateMsg(`v${version} -> ${newState}`);
        load();
      }
    } catch {
      setStateMsg('Network error');
    }
  };

  const handleRollback = async (filename) => {
    const version = filename.replace('OPS_ROOM_v', '').split('_Public')[0].replace(/_/g, '.');
    if (!confirm(`Roll back production to v${version}?\\n\\nA backup of the current manifest will be saved.\\nThe ZIP file is never deleted.\\n\\nThis stops new installs from getting the current version, but does not revert existing installs.`)) return;
    try {
      const resp = await fetch(`${API}/rollback/${version}`, { method: 'POST', credentials: 'include' });
      if (!resp.ok) {
        const body = await resp.json();
        setError(body.detail || 'Rollback failed');
      } else {
        load();
      }
    } catch {
      setError('Network error during rollback');
    }
  };

  const handleArchive = async (version) => {
    if (!confirm(`Archive v${version}? The ZIP file remains on disk.`)) return;
    try {
      const resp = await fetch(`${API}/${version}`, { method: 'DELETE', credentials: 'include' });
      if (!resp.ok) {
        const body = await resp.json();
        setError(body.detail || 'Archive failed');
      } else {
        load();
      }
    } catch {
      setError('Network error');
    }
  };

  if (error && !data) {
    return (
      <>
        <PageHeader title="Releases" subtitle="Release catalog and stored ZIP files." />
        <ErrorState message={error} onRetry={() => { setError(''); load(); }} />
      </>
    );
  }
  if (!data) {
    return (
      <>
        <PageHeader title="Releases" subtitle="Release catalog and stored ZIP files." />
        <Loading label="Loading release data..." />
      </>
    );
  }

  const { catalog, zips } = data;
  const count = (state) => catalog.filter((c) => c.state === state).length;
  const filteredCatalog = tab === 'all' ? catalog : catalog.filter((c) => c.state === tab);
  const sortedCatalog = [...filteredCatalog].sort((a, b) => (b.uploaded_at || '').localeCompare(a.uploaded_at || ''));

  const tabs = [
    { id: 'all', label: 'All', count: catalog.length },
    { id: 'draft', label: 'Draft', count: count('draft') },
    { id: 'testing', label: 'Testing', count: count('testing') },
    { id: 'published', label: 'Published', count: count('published') },
    { id: 'archived', label: 'Archived', count: count('archived') },
    { id: 'zips', label: 'ZIP files', count: zips.length },
  ];

  return (
    <>
      <PageHeader
        title="Releases"
        subtitle="Review the release catalog, change states, roll back production or archive old versions."
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={() => { setError(''); load(); }} />
        </div>
      )}
      {stateMsg && (
        <div className="mb-1" role="status">
          <span className="badge badge-ok" style={{ marginRight: '8px' }}>Updated</span>
          <span className="dim">{stateMsg}</span>
        </div>
      )}

      <Tabs tabs={tabs} value={tab} onChange={setTab} />

      {tab !== 'zips' ? (
        <Section flush>
          {sortedCatalog.length === 0 ? (
            <EmptyState title="No releases in this state">
              Pick another state or upload a new release.
            </EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Channel</th>
                    <th>State</th>
                    <th>Filename</th>
                    <th className="num">Size</th>
                    <th>SHA256</th>
                    <th>Published</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedCatalog.map((r) => (
                    <tr key={r.version}>
                      <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 600, whiteSpace: 'nowrap' }}>v{r.version}</td>
                      <td>
                        <Badge tone={r.channel === 'beta' ? 'warn' : 'accent'}>{r.channel}</Badge>
                      </td>
                      <td>
                        <Badge tone={STATE_TONE[r.state] || 'warn'}>{STATE_LABELS[r.state] || r.state}</Badge>
                      </td>
                      <td className="mono-dim" style={{ maxWidth: '230px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={r.filename}>
                        {r.filename}
                      </td>
                      <td className="num" style={{ whiteSpace: 'nowrap' }}>{r.size_mb} MB</td>
                      <td className="mono-dim" title={r.sha256}>{r.sha256.slice(0, 12)}...</td>
                      <td className="dim" style={{ whiteSpace: 'nowrap' }}>
                        {r.published_at
                          ? new Date(r.published_at).toLocaleDateString()
                          : r.uploaded_at
                            ? new Date(r.uploaded_at).toLocaleDateString()
                            : '-'}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                          {r.state === 'draft' && (
                            <>
                              <button className="btn btn-sm" onClick={() => handleState(r.version, 'testing')}>Test</button>
                              <button className="btn btn-sm btn-primary" onClick={() => handleState(r.version, 'published')}>Publish</button>
                            </>
                          )}
                          {r.state === 'testing' && (
                            <>
                              <button className="btn btn-sm" onClick={() => handleState(r.version, 'draft')}>Back to draft</button>
                              <button className="btn btn-sm btn-primary" onClick={() => handleState(r.version, 'published')}>Publish</button>
                            </>
                          )}
                          {r.state === 'published' && (
                            <>
                              <button className="btn btn-sm" onClick={() => handleState(r.version, 'testing')}>Demote to test</button>
                              <button className="btn btn-sm" onClick={() => handleArchive(r.version)}>Archive</button>
                              <button className="btn btn-sm btn-danger" onClick={() => handleRollback(r.filename)}>Rollback</button>
                            </>
                          )}
                          {r.state === 'archived' && (
                            <>
                              <button className="btn btn-sm" onClick={() => handleState(r.version, 'draft')}>Restore draft</button>
                              <button className="btn btn-sm" onClick={() => handleRollback(r.filename)}>Rollback</button>
                            </>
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
      ) : (
        <Section flush>
          {zips.length === 0 ? (
            <EmptyState title="No release ZIP files found">
              Upload a release to add one.
            </EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Filename</th>
                    <th className="num">Size</th>
                    <th>Modified</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {zips.map((z) => (
                    <tr key={z.filename}>
                      <td className="mono-dim">{z.filename}</td>
                      <td className="num" style={{ whiteSpace: 'nowrap' }}>{z.size_mb} MB</td>
                      <td className="dim" style={{ whiteSpace: 'nowrap' }}>{new Date(z.modified).toLocaleDateString()}</td>
                      <td>
                        <button className="btn btn-sm btn-danger" onClick={() => handleRollback(z.filename)}>Rollback</button>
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
  );
}
