import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES, SITE } from '../config/seo.js';
import CommunityMap from '../components/CommunityMap.jsx';
import FlightsimBadge from '../components/FlightsimBadge.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HeroGallery from '../components/HeroGallery.jsx';
import Reveal from '../components/Reveal.jsx';
import { useCommunityLeaderboard } from '../hooks/useCommunity.js';
import { PACK_COUNT } from '../data/packs.js';
import {
  EVERY_AIRLINE_LINE,
  LOGBOOK_LINE,
  PRICE_LINE,
  PRICE_TERMS,
} from '../data/proOffer.js';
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

// Real panels not shown in the hero gallery. Notes match the Screenshots page.
const PROOF_SHOTS = [
  { file: 'black-box.png', label: 'Black Box', note: 'Flight recorder controls and recorded flight graphs for replay and export.' },
  { file: 'live-map.png', label: 'Live map', note: 'VATSIM traffic, your route and ground taxi guidance on one map.' },
  { file: 'dispatch.png', label: 'Dispatch', note: 'SimBrief route search and suggested flights for your aircraft.' },
  { file: 'logbook.png', label: 'Logbook', note: 'Flights, landing rate, career totals and current flight progress.' },
];

function Chevron() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true" focusable="false">
      <path d="M6 3.5 10.5 8 6 12.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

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

      {/* Hero: promise left, real product panel right */}
      <section className="home-hero">
        <div className="container home-hero-grid">
          <div className="home-hero-copy">
            <span className="eyebrow">For Microsoft Flight Simulator 2020 and 2024</span>
            <h1>Run the whole flight, from dispatch to debrief.</h1>
            <p className="lead">
              OPS ROOM is a free desktop suite for pilots on VATSIM. It covers dispatch,
              briefing, Black Box replay, flight watch and your logbook. Pro adds
              realistic first officer and cabin voices, {PACK_COUNT} airline announcement packs,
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
          <div className="home-hero-shot">
            <HeroGallery />
          </div>
        </div>
      </section>

      {/* Inside the app: real panels as an index, one idea per row */}
      <Reveal as="section" className="section">
        <div className="container home-proof-grid">
          <div className="home-proof-head">
            <span className="eyebrow">Inside the app</span>
            <h2>One app for every phase of the flight.</h2>
            <p>Every screen here is a real OPS ROOM panel from the current build.</p>
            <div className="home-proof-links">
              <Link to="/features" className="text-link">See all 16 modules</Link>
              <Link to="/screenshots" className="text-link">All 13 screenshots</Link>
            </div>
          </div>
          <ol className="home-proof-list">
            {PROOF_SHOTS.map((s, i) => (
              <li key={s.file}>
                <Link to="/screenshots" className="home-proof-row" aria-label={`${s.label}. Open all screenshots`}>
                  <span className="home-proof-thumb">
                    <img
                      src={`/screenshots/${s.file}`}
                      alt={`OPS ROOM ${s.label} panel`}
                      width="2880"
                      height="1800"
                      loading="lazy"
                      decoding="async"
                    />
                  </span>
                  <span className="home-proof-text">
                    <span className="home-proof-label">
                      <span className="home-proof-num" aria-hidden="true">{String(i + 1).padStart(2, '0')}</span>
                      {s.label}
                    </span>
                    <span className="home-proof-note">{s.note}</span>
                  </span>
                  <span className="home-proof-go"><Chevron /></span>
                </Link>
              </li>
            ))}
          </ol>
        </div>
      </Reveal>

      {/* Hear it: the Pro hook you can hear, next to its copy */}
      <Reveal as="section" className="section">
        <div className="container home-hear-grid">
          <div className="home-hear-copy">
            <span className="eyebrow">Hear it</span>
            <h2>Every airline, its own crew.</h2>
            <p className="home-hear-lead">{EVERY_AIRLINE_LINE}</p>
            <p className="home-hear-note">Real announcements from the airline packs. Press play.</p>
          </div>
          <div className="home-hear-player">
            <AnnouncementPlayer />
          </div>
        </div>
      </Reveal>

      {/* Free and Pro: 8-row table, then the price once and the logbook line */}
      <Reveal as="section" className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Free and Pro</span>
            <h2>The core stays free. Pro adds voice, packs and career.</h2>
            <p>
              Free keeps every VATSIM module, dispatch, briefing, Black Box and the EFB home.
              Pro adds the airline packs, cloud voices, career and cloud logbook.
            </p>
          </div>
          <FreeProTable />
          <div className="home-offer">
            <div className="home-offer-price">
              <p className="home-price-line">{PRICE_LINE}</p>
              <p className="home-price-strip">{PRICE_TERMS.join(' · ')}</p>
              {proOn ? (
                <Link to="/pro" className="btn btn-secondary btn-sm home-offer-link">See what Pro includes</Link>
              ) : (
                <span className="small faint">Available as an optional one-time licence in the app.</span>
              )}
            </div>
            <p className="home-logbook-line">{LOGBOOK_LINE}</p>
          </div>
        </div>
      </Reveal>

      {/* Modules overview */}
      <Reveal as="section" className="section">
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
      </Reveal>

      {/* Live network */}
      <Reveal as="section" className="section">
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
      </Reveal>

      {/* Pro block: only when the flag is on */}
      {proOn && (
        <Reveal as="section" className="section home-pro-band">
          <div className="container">
            <div className="home-pro-panel surface surface-pad">
              <div>
                <span className="eyebrow">OPS ROOM Pro</span>
                <h2>More voice, more airline, more career.</h2>
                <p className="muted">
                  Realistic first officer and cabin voices, {PACK_COUNT} airline announcement packs,
                  a pilot career with schedules, pay and rank, and a cloud logbook.
                </p>
              </div>
              <Link to="/pro" className="btn btn-secondary">See OPS ROOM Pro</Link>
            </div>
          </div>
        </Reveal>
      )}
    </div>
  );
}
