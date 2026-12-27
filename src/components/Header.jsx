import { useState, useEffect, useRef } from 'react';
import { NavLink, Link, useLocation } from 'react-router-dom';

const NAV_LINKS = [
  { to: '/', label: 'Home', end: true },
  { to: '/features', label: 'Modules' },
  { to: '/demo', label: 'Live Demo' },
  { to: '/download', label: 'Downloads' },
  { to: '/getting-started', label: 'Setup Guide' },
  { to: '/documentation', label: 'Docs' },
  { to: '/support', label: 'Support' },
  { to: '/discord', label: 'Discord' },
];

const MOBILE_NAVBAR_BREAKPOINT = 1080;

export default function Header() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const toggleRef = useRef(null);

  useEffect(() => { setOpen(false); }, [location.pathname]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setOpen(false);
        if (toggleRef.current) toggleRef.current.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    const closeIfDesktop = () => {
      if (window.innerWidth > MOBILE_NAVBAR_BREAKPOINT) setOpen(false);
    };
    window.addEventListener('resize', closeIfDesktop);
    return () => window.removeEventListener('resize', closeIfDesktop);
  }, []);

  return (
    <header className="site-header">
      <div className="site-nav container">
        <Link to="/" className="site-brand" aria-label="OPS ROOM home">
          <img src="/opsroom-mark-64.png?v=2" alt="" width="28" height="28" />
          <span className="site-brand-name">OPS ROOM</span>
        </Link>
        <nav id="primary-nav" className={`site-links ${open ? 'open' : ''}`} aria-label="Primary">
          {NAV_LINKS.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              className={({ isActive }) => (isActive ? 'site-link active' : 'site-link')}
            >
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="site-actions">
          <Link to="/download" className="btn btn-primary btn-sm site-nav-download">Download free</Link>
          <button
            ref={toggleRef}
            type="button"
            className={`menu-toggle ${open ? 'is-open' : ''}`}
            aria-label={open ? 'Close menu' : 'Open menu'}
            aria-expanded={open}
            aria-controls="primary-nav"
            onClick={() => setOpen(!open)}
          >
            <span /><span /><span />
          </button>
        </div>
      </div>
    </header>
  );
}
