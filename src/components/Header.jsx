import { useState, useEffect, useRef } from 'react';
import { NavLink, Link, useLocation } from 'react-router-dom';

/*
 * Round 17 header. A short primary nav, one More menu and one Download
 * button. The mobile drawer holds the same links and groups.
 */
const NAV_LINKS = [
  { to: '/#features', label: 'What it does', hash: true },
  { to: '/#first-officer', label: 'First officer', hash: true },
  { to: '/pro', label: 'Pro' },
];

const MORE_GROUPS = [
  {
    label: 'Explore',
    links: [
      { to: '/features', label: 'All modules' },
      { to: '/screenshots', label: 'Screenshots' },
      { to: '/airline-packs', label: 'Airline packs' },
      { to: '/flight', label: 'Flight story' },
      { to: '/demo', label: 'Live demo' },
      { to: '/getting-started', label: 'Setup' },
      { to: '/documentation', label: 'Documentation' },
      { to: '/changelog', label: 'Changelog' },
    ],
  },
  {
    label: 'Help',
    links: [
      { to: '/faq', label: 'FAQ' },
      { to: '/support', label: 'Support' },
      { to: '/discord', label: 'Discord' },
      { to: '/leaderboard', label: 'Leaderboard' },
      { to: '/press', label: 'Press' },
    ],
  },
];

const MOBILE_NAVBAR_BREAKPOINT = 1080;

function Chevron() {
  return (
    <svg viewBox="0 0 16 16" width="13" height="13" fill="none" aria-hidden="true" focusable="false">
      <path d="M4 6.25 8 10.25l4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function Header() {
  const [open, setOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const location = useLocation();
  const toggleRef = useRef(null);
  const moreRef = useRef(null);
  const moreBtnRef = useRef(null);

  useEffect(() => { setOpen(false); setMoreOpen(false); }, [location.pathname, location.hash]);

  useEffect(() => {
    if (!open && !moreOpen) return undefined;
    const onKey = (e) => {
      if (e.key !== 'Escape') return;
      if (moreOpen) {
        setMoreOpen(false);
        moreBtnRef.current?.focus();
      } else {
        setOpen(false);
        toggleRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, moreOpen]);

  useEffect(() => {
    if (!moreOpen && !open) return undefined;
    const onDown = (e) => {
      if (moreOpen && moreRef.current && !moreRef.current.contains(e.target)) setMoreOpen(false);
      if (open && !e.target.closest('.site-header')) setOpen(false);
    };
    document.addEventListener('pointerdown', onDown);
    return () => document.removeEventListener('pointerdown', onDown);
  }, [open, moreOpen]);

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
          {NAV_LINKS.map((l) => (l.hash ? (
            <Link key={l.to} to={l.to} className="site-link" onClick={() => setOpen(false)}>
              {l.label}
            </Link>
          ) : (
            <NavLink
              key={l.to}
              to={l.to}
              className={({ isActive }) => (isActive ? 'site-link active' : 'site-link')}
              onClick={() => setOpen(false)}
            >
              {l.label}
            </NavLink>
          )))}
          <Link to="/download" className="site-link site-link--mobile" onClick={() => setOpen(false)}>Download</Link>
          <div className="site-mobile-more">
            {MORE_GROUPS.map((g) => (
              <div key={g.label}>
                <span className="site-mlinks-label">{g.label}</span>
                {g.links.map((l) => (
                  <Link key={l.to} to={l.to} className="site-link" onClick={() => setOpen(false)}>{l.label}</Link>
                ))}
              </div>
            ))}
          </div>
        </nav>
        <div className="site-actions">
          <div className="site-more" ref={moreRef}>
            <button
              ref={moreBtnRef}
              type="button"
              className="site-link site-more-btn"
              aria-expanded={moreOpen}
              aria-controls="more-menu"
              onClick={() => setMoreOpen((v) => !v)}
            >
              More <Chevron />
            </button>
            {moreOpen && (
              <div id="more-menu" className="more-menu">
                {MORE_GROUPS.map((g) => (
                  <div key={g.label} className="more-col">
                    <span className="more-col-label">{g.label}</span>
                    {g.links.map((l) => (
                      <Link key={l.to} to={l.to} className="more-link" onClick={() => setMoreOpen(false)}>{l.label}</Link>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
          <Link to="/download" className="btn btn-primary btn-sm site-nav-download">Download</Link>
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
