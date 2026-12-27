import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES, SITE } from '../config/seo.js';
import CommunityMap from '../components/CommunityMap.jsx';
import FlightsimBadge from '../components/FlightsimBadge.jsx';
import { useCommunityLeaderboard } from '../hooks/useCommunity.js';
import './home.css';

const MODULES = [
  { title: 'VATSIM FIDS', brief: 'Live airport departures and arrivals from VATSIM.' },
  { title: 'Dispatch', brief: 'Route selection, fuel planning and a signed OFP.' },
  { title: 'Briefing', brief: 'Charts, weather pack, route, METAR and TAF, signed.' },
  { title: 'Flight Watch', brief: 'Live telemetry, uplink state and route progress.' },
  { title: 'Black Box', brief: 'Continuous recorder with scrubbable replay.' },
  { title: 'Flight Analysis', brief: 'Landing grade, fuel vs plan, PIREP filing.' },
  { title: 'Ground Control', brief: 'GSX Pro coordination for boarding and pushback.' },
  { title: 'Runway Awareness', brief: 'Aural warnings for incursion and approach hazards.' },
  { title: 'CPDLC Datalink', brief: 'Controller-pilot data link over Hoppie.' },
  { title: 'Network / Comms', brief: 'ATC frequencies, swap and squawk state.' },
  { title: 'Live Map', brief: 'Ownship, traffic, navaids and route overlay.' },
  { title: 'Kneeboard', brief: 'ATIS letters, gate, altimeter, transponder.' },
  { title: 'Procedures', brief: 'Normal and non-normal checklists and SOPs.' },
  { title: 'Logbook', brief: 'Automatic flight logbook with PDF export.' },
  { title: 'Announcer', brief: 'Cabin-style voice announcements from sim events.' },
  { title: 'OBS Tools', brief: 'Streaming overlays and brand artwork.' },
];

const FREE_POINTS = [
  'All 16 modules, including VATSIM FIDS, dispatch, briefing, Black Box, flight watch, analysis, live map and logbook.',
  'Default cabin announcements with the local Phonon voices.',
  'GSX Pro control, runway awareness and Hoppie CPDLC.',
  'Flight logbook with PDF and CSV export, local to your PC.',
];

const PRO_POINTS = [
  'Realistic first officer and cabin voices, including cloud neural voices and cabin crew voice packs.',
  'Real airline announcement packs and extra airline backgrounds for the tablet.',
  'Pilot career with real schedules, pay and rank.',
  'Cloud pilot logbook and a shareable live page for your stream.',
];

const PROOF_SHOTS = [
  { file: 'briefing.png', label: 'Briefing', text: 'OFP, charts, weather and route in one signed pack.' },
  { file: 'cabin-sim.png', label: 'Cabin simulation', text: 'Board and serve the cabin, on the ground and in the air.' },
  { file: 'career.png', label: 'Career', text: 'Real schedules, pay and rank across your airline.' },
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
        <span className="small faint">All time</span>
      </div>
      {loading ? (
        <div className="home-board-empty muted">Loading...</div>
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
        <span className="small faint">Opt-in only</span>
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

      {/* Hero: headline left, one real product screenshot right */}
      <section className="home-hero">
        <div className="container home-hero-grid">
          <div className="home-hero-copy">
            <span className="eyebrow">For Microsoft Flight Simulator 2020 and 2024</span>
            <h1>Run the whole flight, from dispatch to debrief.</h1>
            <p className="lead">
              OPS ROOM is a free desktop suite for pilots on VATSIM. It covers dispatch,
              briefing, Black Box replay, flight watch and your logbook. Pro adds
              realistic first officer and cabin voices, real airline announcement packs,
              a pilot career and a cloud logbook.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/demo" className="btn btn-secondary">Open the live demo</Link>
            </div>
            <div className="home-hero-meta">
              <span className="small faint">Version {version} · Free · Windows 10 and 11</span>
              <FlightsimBadge compact />
            </div>
          </div>
          <figure className="home-hero-shot feature-shot">
            <img
              src="/screenshots/flight-deck.png"
              alt="OPS ROOM flight deck panel in Microsoft Flight Simulator"
              width="1440"
              height="900"
            />
          </figure>
        </div>
      </section>

      {/* Product proof: real panels */}
      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Inside the app</span>
            <h2>One app for every phase of the flight.</h2>
            <p>Every screen below is a real OPS ROOM panel from the current build.</p>
          </div>
          <div className="home-proof">
            {PROOF_SHOTS.map((s) => (
              <figure key={s.file} className="home-proof-item">
                <div className="feature-shot">
                  <img src={`/screenshots/${s.file}`} alt={`OPS ROOM ${s.label} panel`} loading="lazy" />
                </div>
                <figcaption>
                  <h3>{s.label}</h3>
                  <p>{s.text}</p>
                </figcaption>
              </figure>
            ))}
          </div>
          <div className="home-more">
            <Link to="/features" className="text-link">See all 16 modules</Link>
            <Link to="/screenshots" className="text-link">All screenshots</Link>
          </div>
        </div>
      </section>

      {/* Free vs Pro: short editorial split */}
      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Free and Pro</span>
            <h2>The core stays free. Pro adds voice, packs and career.</h2>
          </div>
          <div className="split home-plans">
            <div>
              <h3 className="home-plan-title">Free, forever</h3>
              <ul className="check-list home-free-list">
                {FREE_POINTS.map((p) => <li key={p}>{p}</li>)}
              </ul>
              <Link to="/download" className="text-link">Download free</Link>
            </div>
            <div>
              <h3 className="home-plan-title">OPS ROOM Pro</h3>
              <ul className="check-list home-pro-list">
                {PRO_POINTS.map((p) => <li key={p}>{p}</li>)}
              </ul>
              {proOn ? (
                <Link to="/pro" className="text-link">See what Pro includes</Link>
              ) : (
                <span className="small faint">Available as an optional one-time licence in the app.</span>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Modules overview */}
      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Modules</span>
            <h2>Sixteen modules that share one data source.</h2>
            <p>They run in one process on your PC and read the same live telemetry, flight plan and logbook.</p>
          </div>
          <ul className="home-modules">
            {MODULES.map((m) => (
              <li key={m.title}>
                <span className="home-module-title">{m.title}</span>
                <span className="home-module-brief">{m.brief}</span>
              </li>
            ))}
          </ul>
          <div className="home-more">
            <Link to="/features" className="btn btn-secondary">Explore all modules</Link>
            <Link to="/demo" className="btn btn-ghost">Try the live demo</Link>
          </div>
        </div>
      </section>

      {/* Live network */}
      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Live network</span>
            <h2>See what other OPS ROOM pilots are flying right now.</h2>
            <p>Every flight here is shared on purpose. Nothing leaves your sim without your consent.</p>
          </div>
          <div className="home-live">
            <CommunityMap />
            <HomeLeaderboard />
          </div>
        </div>
      </section>

      {/* Pro block: only when the flag is on */}
      {proOn && (
        <section className="section home-pro-band">
          <div className="container">
            <div className="home-pro-panel surface surface-pad">
              <div>
                <span className="eyebrow">OPS ROOM Pro</span>
                <h2>More voice, more airline, more career.</h2>
                <p className="muted">
                  Realistic first officer and cabin voices, real airline announcement packs,
                  a pilot career with schedules, pay and rank, and a cloud logbook. One-time
                  licence, 24.99 EUR. Up to 6 PCs.
                </p>
              </div>
              <Link to="/pro" className="btn btn-secondary">See OPS ROOM Pro</Link>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
