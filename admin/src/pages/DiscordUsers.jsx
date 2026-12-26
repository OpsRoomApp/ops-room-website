import { useState } from 'react';
import { PageHeader, Section, Toolbar, EmptyState, ErrorState, Loading, Badge } from '../components/ui.jsx';

const API = '/api/discord';
const HEADERS = { 'Content-Type': 'application/json' };

const field = {
  height: 32,
  padding: '0 10px',
  background: 'rgba(0, 0, 0, 0.25)',
  border: '1px solid var(--border)',
  borderRadius: 'var(--r-sm)',
  color: 'var(--text)',
  fontSize: 13,
  fontFamily: 'var(--font-sans)',
  minWidth: 0,
};

function Detail({ label, children }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div className="dim" style={{ fontSize: 11.5, marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13 }}>{children}</div>
    </div>
  );
}

export default function DiscordUsers() {
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [profile, setProfile] = useState(null);

  const fetchApi = async (path, opts = {}) => {
    const resp = await fetch(`${API}${path}`, { headers: HEADERS, credentials: 'include', ...opts });
    if (!resp.ok) throw new Error(`${resp.status}: ${resp.statusText}`);
    return resp.json();
  };

  const doSearch = async () => {
    setLoading(true);
    setError('');
    setProfile(null);
    try {
      const data = await fetchApi(`/users?search=${encodeURIComponent(search)}`);
      setResults(data);
    } catch (e) {
      setError(`Search failed: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  const viewProfile = async (discordId) => {
    setLoading(true);
    try {
      const [data, modData] = await Promise.all([
        fetchApi(`/users/${discordId}`),
        fetchApi(`/moderation-cases?user_id=${discordId}`).catch(() => null),
      ]);
      setProfile({ ...data, moderation_cases: modData?.cases || [] });
    } catch (e) {
      setError(`Profile load failed: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader title="Users" subtitle="Look up a Discord user and review their profile, tickets and moderation history." />

      <form
        className="toolbar"
        onSubmit={(e) => { e.preventDefault(); doSearch(); }}
      >
        <input
          style={{ ...field, flex: '1 1 220px', maxWidth: 420 }}
          placeholder="Search username or display name"
          aria-label="Search username or display name"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <button type="submit" className="btn btn-primary" disabled={loading}>
          {loading ? 'Searching…' : 'Search'}
        </button>
      </form>

      {error && <div className="mb-1"><ErrorState message={error} onRetry={doSearch} /></div>}

      <div className="grid-2">
        <Section title="Search results" subtitle={`${results.length} found`} flush>
          {loading && results.length === 0 ? (
            <Loading />
          ) : results.length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>User</th>
                    <th>Discord ID</th>
                    <th>Status</th>
                    <th>Setup</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {results.map((r) => (
                    <tr key={r.discord_id}>
                      <td>
                        <div style={{ fontWeight: 500 }}>{r.display_name || r.username}</div>
                        {r.beta_status && <Badge tone="ok">Beta</Badge>}
                      </td>
                      <td className="mono-dim">{r.discord_id}</td>
                      <td><Badge tone={r.is_active ? 'ok' : 'warn'}>{r.is_active ? 'Active' : 'Inactive'}</Badge></td>
                      <td className="dim" style={{ fontSize: 12 }}>
                        {r.simulator || 'No sim'} · {r.network || 'No network'} · v{r.opsroom_version || '-'}
                      </td>
                      <td>
                        <button type="button" className="btn btn-sm" onClick={() => viewProfile(r.discord_id)}>View</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No users to show">
              Enter a username or display name and press Search.
            </EmptyState>
          )}
        </Section>

        <Section title="Profile" subtitle={profile ? profile.username || profile.discord_id : 'No user selected'}>
          {profile ? (
            <div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 'var(--sp-3) var(--sp-4)', marginBottom: 'var(--sp-4)' }}>
                <Detail label="Discord ID"><span className="mono-dim">{profile.discord_id}</span></Detail>
                <Detail label="Username">{profile.username}</Detail>
                {profile.display_name && profile.display_name !== profile.username && (
                  <Detail label="Display name">{profile.display_name}</Detail>
                )}
                <Detail label="Simulator">{profile.simulator || '-'}</Detail>
                <Detail label="Network">{profile.network || '-'}</Detail>
                <Detail label="OPS ROOM version">{profile.opsroom_version || '-'}</Detail>
                <Detail label="Beta tester"><Badge tone={profile.beta_status ? 'ok' : 'neutral'}>{profile.beta_status ? 'Yes' : 'No'}</Badge></Detail>
                <Detail label="Flights logged">{profile.flights_logged}</Detail>
                <Detail label="First seen">{profile.first_joined?.slice(0, 19) || '-'}</Detail>
                <Detail label="Last seen">{profile.last_seen?.slice(0, 19) || '-'}</Detail>
                {profile.simbrief && <Detail label="SimBrief">{profile.simbrief.username || '-'}</Detail>}
              </div>

              {profile.recent_tickets?.length > 0 && (
                <div style={{ marginBottom: 'var(--sp-4)' }}>
                  <div className="section-label" style={{ marginTop: 0 }}>Recent tickets ({profile.recent_tickets.length})</div>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>#</th>
                          <th>Subject</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {profile.recent_tickets.map((t) => (
                          <tr key={t.id}>
                            <td className="mono-dim">#{t.id}</td>
                            <td>{t.subject}</td>
                            <td><Badge tone={t.status === 'open' ? 'ok' : 'neutral'}>{t.status}</Badge></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {profile.moderation_cases?.length > 0 && (
                <div>
                  <div className="section-label" style={{ marginTop: 0 }}>Moderation history ({profile.moderation_cases.length})</div>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Action</th>
                          <th>When</th>
                          <th>Status</th>
                          <th>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {profile.moderation_cases.map((c) => (
                          <tr key={c.id}>
                            <td style={{ color: 'var(--acc)' }}>{c.action_type}</td>
                            <td className="dim" style={{ whiteSpace: 'nowrap' }}>{c.created_at?.slice(0, 16)}</td>
                            <td><Badge tone={c.active ? 'warn' : 'neutral'}>{c.active ? 'Active' : 'Resolved'}</Badge></td>
                            <td className="dim">{c.reason || '-'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <EmptyState title="No user selected">Pick a user from the search results to view the profile.</EmptyState>
          )}
        </Section>
      </div>
    </div>
  );
}
