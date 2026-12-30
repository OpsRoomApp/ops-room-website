import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

const NAV_GROUPS = [
  {
    label: 'Overview',
    links: [
      { to: '/', label: 'Dashboard', end: true },
      { to: '/analytics', label: 'Analytics' },
    ],
  },
  {
    label: 'Releases',
    links: [
      { to: '/upload', label: 'Upload' },
      { to: '/releases', label: 'Releases' },
      { to: '/health', label: 'Health' },
      { to: '/server', label: 'Server' },
      { to: '/voice', label: 'Voice' },
    ],
  },
  {
    label: 'Discord',
    links: [
      { to: '/discord', label: 'Discord' },
      { to: '/discord-users', label: 'Users' },
      { to: '/beta-testers', label: 'Beta Testers' },
      { to: '/discord-audit', label: 'Discord Audit' },
    ],
  },
  {
    label: 'Pro',
    links: [
      { to: '/pricing', label: 'Pricing' },
      { to: '/licensing', label: 'Licensing' },
      { to: '/orders', label: 'Orders' },
      { to: '/billing', label: 'Billing' },
      { to: '/roadmap', label: 'Roadmap' },
    ],
  },
  {
    label: 'Support',
    links: [
      { to: '/support-requests', label: 'Support Requests' },
      { to: '/bug-reports', label: 'Bug Reports' },
      { to: '/feedback', label: 'Feedback' },
      { to: '/support', label: 'Support' },
    ],
  },
  {
    label: 'Audit',
    links: [{ to: '/audit', label: 'Audit Log' }],
  },
];

export default function Layout() {
  const [user, setUser] = useState(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    fetch('/api/auth/session', { credentials: 'include' })
      .then((r) => r.json())
      .then((data) => {
        if (!data.authenticated) {
          navigate('/login');
        } else {
          setUser(data);
        }
      })
      .catch(() => navigate('/login'));
  }, [navigate]);

  // Close the mobile drawer on route change.
  useEffect(() => { setMenuOpen(false); }, [location.pathname]);

  // Close the drawer with Escape.
  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') setMenuOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menuOpen]);

  const handleLogout = async () => {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
    navigate('/login');
  };

  if (!user) return null;

  return (
    <div className="admin-layout">
      <aside className={`admin-sidebar${menuOpen ? ' open' : ''}`} id="admin-sidebar">
        <div className="admin-brand-row">
          <img className="admin-brand-mark" src="/opsroom-mark-64.png?v=2" alt="" width="24" height="24" />
          <span className="admin-brand">OPS ROOM</span>
          <span className="admin-brand-tag">ADMIN</span>
        </div>
        <nav className="admin-nav" aria-label="Admin sections">
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="admin-nav-group">
              <div className="admin-group-label">{group.label}</div>
              {group.links.map((link) => (
                <NavLink key={link.to} to={link.to} end={link.end}>
                  {link.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="admin-sidebar-foot">OPS ROOM operations</div>
      </aside>

      <div
        className={`admin-scrim${menuOpen ? ' open' : ''}`}
        onClick={() => setMenuOpen(false)}
        aria-hidden="true"
      />

      <div className="admin-shell">
        <header className="admin-topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              type="button"
              className="nav-toggle"
              onClick={() => setMenuOpen((v) => !v)}
              aria-label="Open navigation"
              aria-controls="admin-sidebar"
              aria-expanded={menuOpen}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <path d="M4 7h16M4 12h16M4 17h16" />
              </svg>
            </button>
            <span className="admin-topbar-title">Operations panel</span>
          </div>
          <div className="admin-user">
            {user.avatar && <img src={user.avatar} alt="" />}
            <span>{user.username}</span>
            <button type="button" onClick={handleLogout}>Logout</button>
          </div>
        </header>
        <main className="admin-main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
