import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES, SITE } from '../config/seo.js';
import { shotWebp } from '../config/shots.js';
import CommunityMap from '../components/CommunityMap.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import HeroGallery from '../components/HeroGallery.jsx';
import Reveal from '../components/Reveal.jsx';
import { useCommunityLeaderboard } from '../hooks/useCommunity.js';
import { PRICE_LINE, PRICE_TERMS } from '../data/proOffer.js';
import './home.css';

// Modules by group. The full explorer with screenshots lives on /features.
const MODULE_GROUPS = [
  { group: 'Operations', names: ['VATSIM FIDS', 'Dispatch', 'Briefing', 'Ground Control', 'Announcer'] },
  { group: 'Watch', names: ['Flight Watch', 'Runway Awareness', 'Live Map'] },
  { group: 'Recording', names: ['Black Box', 'Logbook'] },
  { group: 'Analysis', names: ['Flight Analysis', 'OBS Tools'] },
  { group: 'Comms', names: ['CPDLC Datalink', 'Network / Comms'] },
  { group: 'Briefing', names: ['Kneeboard', 'Procedures'] },
];
const MODULE_TOTAL = MODULE_GROUPS.reduce((n, g) => n + g.names.length, 0);

// Real panels not shown in the hero gallery.
const PROOF_SHOTS = [
  { file: 'black-box.png', label: 'Black Box', desc: 'Records every flight and replays it with landing analysis.' },
  { file: 'live-map.png', label: 'Live map', desc: 'Ownship, VATSIM traffic and your route in one view.' },
  { file: 'dispatch.png', label: 'Dispatch', desc: 'SimBrief OFP, route, fuel and loadsheet before departure.' },
  { file: 'logbook.png', label: 'Logbook', desc: 'Every flight logged with stats, PDF and CSV export.' },
];

function useProFlag() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (alive) setOn(Boolean(data && data.enabled === true)); })
      .catch(() => { if (alive) setOn(false); });
    return () => { alive = false; };
  }, []);
  return on;
}

function HomeLeaderboard() {
  const { leaderboard, loading } = useCommunityLeaderboard('alltime');
  return (
    <div className="surface home-board">
      <div className="home-panel-head">
        <span className="home-panel-title">Most active pilots</span>
      </div>
      {loading ? (
        <div className="home-board-empty muted">Loading…</div>
      ) : leaderboard.length === 0 ? (
        <div className="home-board-empty muted">No public flights yet.</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr><th>#</th><th>Pilot</th><th>Flights</th><th>Hours</th></tr>
          </thead>
          <tbody>
            {leaderboard.slice(0, 5).map((row, i) => (
              <tr key={row.username || i}>
                <td className="mono">{i + 1}</td>
                <td>{row.username || 'pilot'}</td>
                <td className="mono">{row.flights}</td>
                <td className="mono">{row.hours.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="home-board-foot">
        <Link to="/leaderboard" className="text-link">Full leaderboard</Link>
      </div>
    </div>
  );
}

export default function Home() {
  const version = useLatestVersion();
  const proOn = useProFlag();

  return (
    <div className="home">
      <SEO title={PAGE_TITLES.home} description={SITE.description} path="/" />

      {/* Hero: promise left, real product panel right */}
      <section className="home-hero">
        <div className="container home-hero-grid">
          <div className="home-hero-copy">
            <h1>Run the whole flight, from dispatch to debrief.</h1>
            <p className="lead">
              A free desktop suite for Microsoft Flight Simulator 2020 and 2024, and X-Plane 12.
              Dispatch, briefing, Black Box replay, flight watch and your logbook in one app.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/demo" className="btn btn-secondary">Open the live demo</Link>
            </div>
            <div className="home-hero-meta">
              <span className="small faint">Version {version} · Free · Windows 10 and 11</span>
            </div>
          </div>
          <div className="home-hero-shot">
            <HeroGallery />
          </div>
        </div>
      </section>

      {/* Inside the app: heading spans, real panels as an index, links under */}
      <section className="section">
        <div className="container">
          <Reveal className="section-head home-proof-head">
            <h2>One app for every phase of the flight.</h2>
          </Reveal>
          <ol className="home-proof-list">
            {PROOF_SHOTS.map((s, i) => (
              <Reveal as="li" key={s.file} delay={i * 60}>
                <Link to="/screenshots" className="home-proof-row" aria-label={`${s.label}. Open all screenshots`}>
                  <span className="home-proof-thumb">
                    <img
                      src={shotWebp(s.file, 400)}
                      alt={`OPS ROOM ${s.label} panel`}
                      width="2880"
                      height="1800"
                      loading="lazy"
                      decoding="async"
                    />
                  </span>
                  <span className="home-proof-text">
                    <span className="home-proof-label">{s.label}</span>
                    <span className="home-proof-desc">{s.desc}</span>
                  </span>
                </Link>
              </Reveal>
            ))}
          </ol>
          <div className="home-proof-links">
            <Link to="/flight" className="text-link">One flight, start to finish</Link>
            <Link to="/features" className="text-link">Explore all {MODULE_TOTAL} modules</Link>
            <Link to="/screenshots" className="text-link">All 13 screenshots</Link>
          </div>
        </div>
      </section>

      {/* Free and Pro: the one 8-row table and the price. Everything Pro lives on its pages. */}
      <section className="section" id="free-pro">
        <div className="container">
          <Reveal className="section-head">
            <h2>The core stays free. Pro adds voice, packs and career.</h2>
          </Reveal>
          <FreeProTable />
          <div className="home-offer">
            <div className="home-offer-price">
              <p className="home-price-line">{PRICE_LINE}</p>
              <p className="home-price-strip">{PRICE_TERMS.join(' · ')}</p>
              <div className="home-offer-actions">
                {proOn && (
                  <Link to="/pro" className="btn btn-secondary btn-sm">See what Pro includes</Link>
                )}
                <Link to="/airline-packs" className="text-link">Hear the airline packs</Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Modules overview: six groups, the whole system in one screen */}
      <section className="section">
        <div className="container">
          <Reveal className="section-head">
            <h2>Sixteen modules that share one data source.</h2>
          </Reveal>
          <ul className="home-groups">
            {MODULE_GROUPS.map((g, i) => (
              <Reveal as="li" key={g.group} delay={i * 45}>
                <span className="home-group-name">{g.group}</span>
                <span className="home-group-list">{g.names.join(' · ')}</span>
              </Reveal>
            ))}
          </ul>
          <div className="home-more">
            <Link to="/features" className="btn btn-secondary">Explore all {MODULE_TOTAL} modules</Link>
            <Link to="/flight" className="btn btn-ghost">Read one flight</Link>
          </div>
        </div>
      </section>

      {/* Live network */}
      <section className="section">
        <div className="container">
          <Reveal className="section-head">
            <h2>See what other pilots are flying right now.</h2>
          </Reveal>
          <div className="home-live">
            <CommunityMap />
            <HomeLeaderboard />
          </div>
        </div>
      </section>
    </div>
  );
}
