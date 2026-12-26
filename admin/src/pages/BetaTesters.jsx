import { useState } from 'react';
import {
  PageHeader,
  Section,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const API = '/api/discord';
const HEADERS = { 'Content-Type': 'application/json' };

export default function BetaTesters() {
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showBetaOnly, setShowBetaOnly] = useState(false);
  const [searched, setSearched] = useState(false);
  const [busyId, setBusyId] = useState('');

  const fetchApi = async (path, opts = {}) => {
    const resp = await fetch(`${API}${path}`, { headers: HEADERS, credentials: 'include', ...opts });
    if (!resp.ok) throw new Error(`${resp.status}: ${resp.statusText}`);
    return resp.json();
  };

  const doSearch = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchApi(`/beta-testers?search=${encodeURIComponent(search)}${showBetaOnly ? '&beta_only=true' : ''}`);
      setResults(data);
      setSearched(true);
    } catch (e) {
      setError(`Search failed: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleUpdate = async (discordId, action) => {
    setBusyId(discordId);
    setError('');
    try {
      await fetchApi(`/beta-testers/${discordId}`, {
        method: 'POST',
        body: JSON.stringify({ action }),
      });
      doSearch();
    } catch (e) {
      setError(`Action failed: ${e.message}`);
    } finally {
      setBusyId('');
    }
  };

  return (
    <>
      <PageHeader
        title="Beta testers"
        subtitle="Search Discord members and grant or remove the verified tester and public beta roles."
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} />
        </div>
      )}

      <Section title="Search">
        <form
          onSubmit={(e) => { e.preventDefault(); doSearch(); }}
          style={{ display: 'flex', gap: 'var(--sp-3)', alignItems: 'flex-end', flexWrap: 'wrap' }}
        >
          <div className="form-group" style={{ flex: '1 1 240px', marginBottom: 0 }}>
            <label htmlFor="beta-search">Discord username</label>
            <input
              id="beta-search"
              placeholder="Username or display name"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              height: '36px',
              fontSize: '13px',
              color: 'var(--text-dim)',
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            <input
              type="checkbox"
              checked={showBetaOnly}
              onChange={(e) => setShowBetaOnly(e.target.checked)}
            />
            Beta only
          </label>
          <button className="btn btn-primary" type="submit" disabled={loading} style={{ height: '36px' }}>
            {loading ? 'Searching...' : 'Search'}
          </button>
        </form>
      </Section>

      {loading ? (
        <Loading label="Searching Discord members..." />
      ) : (
        <Section title="Results" subtitle={searched ? `${results.length} matching member${results.length === 1 ? '' : 's'}` : undefined} flush>
          {!searched ? (
            <EmptyState title="Search to see members">
              Enter a Discord username above and run a search.
            </EmptyState>
          ) : results.length === 0 ? (
            <EmptyState title="No members found">
              Try another username or clear the beta only filter.
            </EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Status</th>
                    <th>Simulator</th>
                    <th>Network</th>
                    <th>Version</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {results.map((r) => {
                    const busy = busyId === r.discord_id;
                    return (
                      <tr key={r.discord_id}>
                        <td>
                          <div style={{ fontWeight: 500 }}>{r.display_name || r.username}</div>
                          <div className="mono-dim">{r.discord_id}</div>
                        </td>
                        <td>
                          <Badge tone={r.beta_status ? 'ok' : 'neutral'}>
                            {r.beta_status ? 'Verified tester' : 'Not a tester'}
                          </Badge>
                        </td>
                        <td className="dim">{r.simulator || '-'}</td>
                        <td className="dim">{r.network || '-'}</td>
                        <td className="dim">{r.opsroom_version || '-'}</td>
                        <td>
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            {r.beta_status ? (
                              <>
                                <button
                                  className="btn btn-sm btn-danger"
                                  disabled={busy}
                                  onClick={() => handleUpdate(r.discord_id, 'remove_verified')}
                                >
                                  Remove verified tester
                                </button>
                                <button
                                  className="btn btn-sm btn-danger"
                                  disabled={busy}
                                  onClick={() => handleUpdate(r.discord_id, 'remove_beta')}
                                >
                                  Remove public beta
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  className="btn btn-sm"
                                  disabled={busy}
                                  onClick={() => handleUpdate(r.discord_id, 'add_verified')}
                                >
                                  Add verified tester
                                </button>
                                <button
                                  className="btn btn-sm"
                                  disabled={busy}
                                  onClick={() => handleUpdate(r.discord_id, 'add_beta')}
                                >
                                  Add public beta
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      )}
    </>
  );
}
