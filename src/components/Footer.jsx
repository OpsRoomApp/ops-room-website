import { Link } from 'react-router-dom';
import { useVatsimStats } from '../hooks/useVatsimData.js';
import useLatestVersion from '../hooks/useLatestVersion.js';

function VatsimLive() {
  const stats = useVatsimStats();
  if (stats.error) return null;
  return (
    <span className="footer-live">
      <span className="dot" style={{ color: 'var(--green)' }} />
      VATSIM live: {stats.loading ? '...' : stats.pilots.toLocaleString()} pilots, {stats.loading ? '...' : stats.controllers.toLocaleString()} ATC
    </span>
  );
}

export default function Footer() {
  const year = new Date().getFullYear();
  const version = useLatestVersion();
  return (
    <footer className="site-footer">
      <div className="container">
        <div className="footer-grid">
          <div className="footer-brand-col">
            <div className="footer-brand">
              <img src="/opsroom-mark-64.png?v=2" alt="" width="28" height="28" />
              <span>OPS ROOM</span>
            </div>
            <p className="footer-about">
              A free EFB, talking first officer and cabin announcer for Microsoft Flight Simulator 2020 and 2024, and X-Plane 12.
            </p>
            <ul className="footer-sims" aria-label="Supported simulators">
              <li>MSFS 2020</li>
              <li>MSFS 2024</li>
              <li>X-Plane 12</li>
            </ul>
          </div>
          <div className="footer-col">
            <p className="footer-col-title">Product</p>
            <ul>
              <li><Link to="/features">Inside the app</Link></li>
              <li><Link to="/getting-started">Setup guide</Link></li>
              <li><Link to="/pro">Pro</Link></li>
              <li><Link to="/flight">Flight story</Link></li>
              <li><Link to="/airline-packs">Airline packs</Link></li>
              <li><Link to="/demo">Live demo</Link></li>
              <li><Link to="/download">Download</Link></li>
            </ul>
          </div>
          <div className="footer-col">
            <p className="footer-col-title">Resources</p>
            <ul>
              <li><Link to="/documentation">Documentation</Link></li>
              <li><Link to="/screenshots">Screenshots</Link></li>
              <li><Link to="/faq">FAQ</Link></li>
              <li><Link to="/changelog">Changelog</Link></li>
              <li><Link to="/privacy">Privacy</Link></li>
              <li><Link to="/press">Press</Link></li>
            </ul>
          </div>
          <div className="footer-col">
            <p className="footer-col-title">Community</p>
            <ul>
              <li><Link to="/discord">Discord</Link></li>
              <li><Link to="/leaderboard">Leaderboard</Link></li>
              <li><a href="https://github.com/OpsRoomApp" target="_blank" rel="noopener noreferrer">GitHub</a></li>
              <li><a href="mailto:support@opsroom.live">support@opsroom.live</a></li>
            </ul>
          </div>
        </div>
        <div className="footer-bottom">
          <span>Build v{version} · {year} · opsroom.live</span>
          <span className="footer-credit">made with &lt;3 by exzonom</span>
          <VatsimLive />
        </div>
      </div>
    </footer>
  );
}
