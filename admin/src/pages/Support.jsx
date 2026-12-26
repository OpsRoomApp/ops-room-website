import { useState, useEffect } from 'react';
import { PageHeader, Section, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/health/system';

function Meta({ label, children }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11.5, color: 'var(--text-faint)', marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 13, color: 'var(--text)', overflowWrap: 'anywhere' }}>{children}</div>
    </div>
  );
}

function CopyRow({ title, description, buttonLabel, onCopy }) {
  return (
    <div style={{
      display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between',
      gap: 'var(--sp-3)', padding: 'var(--sp-3) 0',
    }}>
      <div style={{ minWidth: 0, flex: '1 1 240px' }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)', marginBottom: 2 }}>{title}</div>
        <div style={{ fontSize: 12.5, color: 'var(--text-dim)', lineHeight: 1.5 }}>{description}</div>
      </div>
      <button className="btn btn-sm" onClick={onCopy}>{buttonLabel}</button>
    </div>
  );
}

export default function Support() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    setError('');
    fetch(API, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(setData)
      .catch(() => setError('Could not fetch system status.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const copyUpdaterDiag = () => {
    const text = [
      'OPS ROOM Updater Diagnostic',
      '-----------------------------',
      'Update URL: https://opsroom.live/api/update.json',
      'Fallback URL: https://github.com/OpsRoomApp/ops-room-releases/releases/latest',
      `Timestamp: ${new Date().toISOString()}`,
    ].join('\n');
    navigator.clipboard.writeText(text).catch(() => {});
    alert('Diagnostic text copied to clipboard.');
  };

  const copyDownloadHelp = () => {
    const text = [
      'OPS ROOM Download Troubleshooting',
      '----------------------------------',
      '1. Check: https://opsroom.live/downloads/latest',
      '2. Check: https://opsroom.live/api/update.json',
      '3. Ensure your firewall allows outbound HTTPS (port 443).',
      '4. If the server is unreachable, the updater falls back to GitHub.',
      `Timestamp: ${new Date().toISOString()}`,
    ].join('\n');
    navigator.clipboard.writeText(text).catch(() => {});
    alert('Troubleshooting text copied to clipboard.');
  };

  const services = Array.isArray(data?.services) ? data.services : [];

  return (
    <div>
      <PageHeader
        title="Support tools"
        subtitle="System status and copy-ready diagnostics to share with users."
        actions={
          <button className="btn btn-sm" onClick={load} disabled={loading}>
            {loading ? 'Checking…' : 'Refresh'}
          </button>
        }
      />

      {error && !data && <div className="mb-1"><ErrorState message={error} onRetry={load} /></div>}

      <Section
        title="System status"
        subtitle={data?.checked_at ? `Checked ${data.checked_at}` : undefined}
        actions={data ? (
          <Badge tone={data.all_online ? 'ok' : 'err'}>{data.all_online ? 'All online' : 'Degraded'}</Badge>
        ) : undefined}
        flush
      >
        {loading && !data && <div style={{ padding: 'var(--sp-4)' }}><Loading label="Checking services…" /></div>}
        {!loading && !data && (
          <EmptyState title="Status unavailable">
            Could not fetch system status. Use Refresh to try again.
          </EmptyState>
        )}
        {data && (
          services.length > 0 ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Service</th>
                    <th>Status</th>
                    <th className="num">Response</th>
                  </tr>
                </thead>
                <tbody>
                  {services.map((s) => (
                    <tr key={s.name}>
                      <td>{s.name}</td>
                      <td><Badge tone={s.online ? 'ok' : 'err'}>{s.online ? 'Online' : 'Offline'}</Badge></td>
                      <td className="num">{s.response_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No services reported">
              The system status endpoint did not return any services.
            </EmptyState>
          )
        )}
      </Section>

      <Section title="Diagnostics for users" subtitle="Copy the text, then paste it in a reply.">
        <CopyRow
          title="Updater diagnostic"
          description="For users who have trouble with in-app updates or checks against update.json."
          buttonLabel="Copy updater diagnostic"
          onCopy={copyUpdaterDiag}
        />
        <div style={{ borderTop: '1px solid var(--border)' }} />
        <CopyRow
          title="Download troubleshooting"
          description="Standard steps for users who cannot download OPS ROOM or reach the release server."
          buttonLabel="Copy download help"
          onCopy={copyDownloadHelp}
        />
      </Section>

      <Section title="Reference">
        <div className="grid-2">
          <Meta label="Multi-domain certificate">
            <code>certbot --nginx -d opsroom.live -d www.opsroom.live -d admin.opsroom.live</code>
          </Meta>
          <Meta label="Update API URL">
            <code>https://opsroom.live/api/update.json</code>
          </Meta>
        </div>
      </Section>
    </div>
  );
}
