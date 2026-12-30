import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import HearTheCrew from '../components/HearTheCrew.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import { PRICE_EUR, PRO_LEADS, FREE_PACKS_LINE } from '../data/proOffer.js';
import './home.css';

/*
 * Home page, round r6 (2026-12-30).
 * Order: what it is, the unique first officer section with real audio, the
 * nine core modules, free proof, then Pro so the gap is visible, then download.
 * Warm amber and cream on near black, flat surfaces, one spacing scale.
 */
const HERO_BULLETS = [
  'Charts, briefings and procedures in one place',
  'A talking first officer who runs checklists and makes the callouts',
  'Cabin and ground crew that answer you',
  'Live map, Flight Watch, career and logbook',
];

const FEATURES = [
  { name: 'First officer', line: 'Four voices who talk and answer PTT commands.' },
  { name: 'Checklists and callouts', line: 'Normal and non-normal checklists. Callouts from taxi to shutdown.' },
  { name: 'Cabin PA', line: 'Plays boarding, safety, taxi, takeoff and arrival PAs.' },
  { name: 'Ground and GSX', line: (<>GSX Pro boarding, fueling and pushback on MSFS. <span className="home-nowrap">X-Plane 12</span> uses its own turnaround.</>) },
  { name: 'Briefing', line: 'Route, weather, METAR, TAF and SimBrief OFP.' },
  { name: 'Charts', line: 'ChartFox and Navigraph charts in the PDF viewer.' },
  { name: 'Map and Flight Watch', line: 'VATSIM traffic, navaids and airspace, plus Flight Watch for phase and fuel.' },
  { name: 'Career and logbook', line: 'Seven ranks, Cadet to Check Captain. Every flight logged.' },
  { name: 'Flights and status', line: 'Dispatch plans route and fuel. Status Board shows the flight.' },
];

const CHEMISTRY_STAGES = [
  { name: 'Newcomer', hours: '0 hours', tone: 'Formal. Short, polite and by the book.' },
  { name: 'Regular', hours: '1 hour together', tone: 'Friendly. Warmer callouts and a little small talk.' },
  { name: 'Trusted', hours: '5 hours together', tone: 'Warm. More personal lines and the odd joke.' },
  { name: 'Partner', hours: '20 hours together', tone: 'Casual. Roasts, memories and a crew that knows you.' },
];

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

export default function Home() {
  const version = useLatestVersion();

  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="Ops Room is your EFB, first officer, cabin and ground crew in MSFS 2020, 2024 and X-Plane 12. It stays with you from the first checklist to the last logbook entry."
        path="/"
      />

      <section className="home-hero" aria-labelledby="home-title">
        <div className="container home-grid">
          <div className="home-hero-copy">
            <h1 id="home-title">From cold and dark to shutdown, on one tablet.</h1>
            <p className="lead">
              Ops Room is your EFB, first officer, cabin and ground crew in MSFS 2020, 2024 and X-Plane 12. It stays with you from the first checklist to the last logbook entry.
            </p>
            <ul className="home-hero-points">
              {HERO_BULLETS.map((line) => <li key={line}>{line}</li>)}
            </ul>
            <div className="btn-row home-hero-actions">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/pro" className="btn btn-secondary">See what Pro adds</Link>
            </div>
            <p className="home-meta">Free app for Windows 10 and 11. Pro is coming soon. Current app build v{version}.</p>
          </div>
          <figure className="home-shot">
            <img
              src={shotWebp('status-board-099.png', 800)}
              srcSet={shotWebpSet('status-board-099.png')}
              sizes="(max-width: 900px) calc(100vw - 40px), 600px"
              alt="OPS ROOM Status Board in the app, showing the active flight, route, flight details and advisories"
              width={1600}
              height={1000}
              fetchPriority="high"
              decoding="async"
            />
            <figcaption>Status Board in OPS ROOM with a SimBrief flight loaded.</figcaption>
          </figure>
        </div>
      </section>

      <section className="section home-fo" id="first-officer" aria-labelledby="fo-title">
        <div className="container home-grid">
          <div className="home-fo-head">
            <h2 id="fo-title">Talk to your first officer. Chemistry grows as you fly.</h2>
            <p>
              A long cruise on your own is quiet. Your first officer answers you on the radio, runs
              the callouts and remembers the hours you fly together. No other flight sim addon
              does this.
            </p>
          </div>

          <div className="home-fo-copy">
            <h3>Press to talk, and they answer.</h3>
            <p>
              Ask for gear, flaps, heading, speed, altitude, autopilot and lights. They run normal
              and non-normal checklists and call out from taxi to shutdown. Core callouts never
              depend on chemistry.
            </p>
            <p>
              Chemistry grows with real flight time together, completed flights, landings, landing
              quality and time in the same airline profile. The tone moves from formal to casual.
              Personal lines, roasts and memories of past flights open as it grows.
            </p>
          </div>

          <div className="home-chem" aria-label="Chemistry levels">
            <div className="home-chem-head">
              <span>Level</span>
              <span>Hours together</span>
              <span>How they talk</span>
            </div>
            {CHEMISTRY_STAGES.map((stage) => (
              <div className="home-chem-row" key={stage.name}>
                <strong>{stage.name}</strong>
                <span>{stage.hours}</span>
                <span>{stage.tone}</span>
              </div>
            ))}
          </div>

          <div className="home-fo-audio">
            <div className="home-fo-audio-head">
              <h3>Hear all four.</h3>
              <p>Real clips from the app. Each first officer has an introduction and a short radio call.</p>
            </div>
            <HearTheCrew />
          </div>
        </div>
      </section>

      <section className="section home-features" id="features" aria-labelledby="features-title">
        <div className="container home-grid">
          <div className="home-features-head">
            <h2 id="features-title">What OPS ROOM does.</h2>
            <p>Nine parts of the flight, from the first checklist to the last logbook entry.</p>
            <Link to="/features" className="text-link">See every module</Link>
          </div>
          <ul className="home-features-list">
            {FEATURES.map((f) => (
              <li key={f.name} className="home-feature">
                <h3 className="home-feature-name">{f.name}</h3>
                <p className="home-feature-line">{f.line}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="section home-core" id="free" aria-labelledby="core-title">
        <div className="container home-grid">
          <div className="home-core-copy">
            <h2 id="core-title">The core app is free. Not a trial.</h2>
            <p>
              Every VATSIM module stays free forever: FIDS, Network and Comms, Live Map, Datalink,
              Ground Control and Runway Awareness. Status Board, Dispatch, Briefing, Flight Watch,
              Performance, Procedures and Logbook are in the free download too.
            </p>
            <p>
              Local announcer voices, six airline packs and the local logbook work without an
              account. Install it, load a flight and fly.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/getting-started" className="text-link">Setup guide</Link>
            </div>
          </div>
          <figure className="home-core-shot">
            <img
              src={shotWebp('crew-099-150.png', 800)}
              srcSet={shotWebpSet('crew-099-150.png')}
              sizes="(max-width: 900px) calc(100vw - 40px), 560px"
              alt="OPS ROOM Crew page in the app with Iris, Miles, Sana and Rex"
              width={1600}
              height={1000}
              loading="lazy"
              decoding="async"
            />
            <figcaption>First officer crew in OPS ROOM 0.99.</figcaption>
          </figure>
        </div>
      </section>

      <section className="section home-pro" id="pro" aria-labelledby="pro-title">
        <div className="container home-grid">
          <div className="home-pro-copy">
            <h2 id="pro-title">The complete cockpit.</h2>
            <p className="home-pro-lead">
              Free gives you a working EFB, a first officer, the cabin announcer and the whole
              VATSIM side. Pro adds the voices, the airline packs, the cabin crew and passengers,
              and the full career and logbook.
            </p>
            <div className="home-price-block">
              <p className="home-price"><span className="home-price-cur">€</span>{PRICE_EUR}</p>
              <p className="home-price-line">Including VAT. Paid once, not a subscription.</p>
              <p className="home-price-small">Up to 6 PCs.</p>
            </div>
            <p className="home-pro-state">
              <span className="home-soon">Coming soon</span>
              Checkout is not open yet. Nothing is charged today.
            </p>
            <div className="btn-row">
              <a href={NOTIFY_HREF} className="btn btn-secondary">Email me when Pro opens</a>
              <Link to="/pro" className="text-link">See everything in Pro</Link>
            </div>
          </div>
          <div className="home-pro-list">
            <ul>
              {PRO_LEADS.map((line) => <li key={line}>{line}</li>)}
            </ul>
            <p className="home-note">{FREE_PACKS_LINE}</p>
          </div>
          <div className="home-compare">
            <FreeProTable ariaLabel="Free and Pro features on the home page" />
          </div>
        </div>
      </section>

      <section className="section home-download" id="download" aria-labelledby="download-title">
        <div className="container home-grid">
          <div className="home-download-copy">
            <h2 id="download-title">Start with the free app.</h2>
            <p>
              Download for Windows, install, and load a SimBrief flight. MSFS 2020, 2024 and
              X-Plane 12 are supported. No account is needed.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/pro" className="text-link">See what Pro adds</Link>
            </div>
          </div>
          <div className="home-setup">
            <div className="home-setup-col">
              <h3>MSFS 2020 and 2024</h3>
              <p>
                Install FSUIPC 7 or 8 before your first flight. SimConnect works as a fallback.
                GSX Pro, the EFB app and the in-sim panel are MSFS only.
              </p>
              <Link to="/getting-started" className="text-link">MSFS setup guide</Link>
            </div>
            <div className="home-setup-col">
              <h3>X-Plane 12</h3>
              <p>
                Uses the X-Plane local API and needs no FSUIPC. Telemetry, Flight Watch, Black Box,
                logbook and radio tuning all work.
              </p>
              <Link to="/getting-started" className="text-link">X-Plane 12 setup</Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
