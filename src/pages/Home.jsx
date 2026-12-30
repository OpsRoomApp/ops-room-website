import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import HearTheCrew from '../components/HearTheCrew.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import HomeCabinDeck from '../components/HomeCabinDeck.jsx';
import { PRICE_EUR, FREE_PACKS, PRO_PACK_COUNT } from '../data/proOffer.js';
import { PACK_COUNT } from '../data/packs.js';
import './home.css';

/* OPS ROOM home page, round r7 (2026-12-30).
   One static brand: near-black navy panels, ice-blue text, one cool blue
   accent. No gold or amber, no airline colour switching. The page order is
   hero with the live app panel, nine core rows, first officer, cabin and
   ground crew, airline packs, modules, career, Pro, closing download. */

const HERO_BULLETS = [
  'Charts, briefings and procedures in one place',
  'A talking first officer who runs checklists and makes the callouts',
  'Cabin and ground crew that answer you',
  'Live map, Flight Watch, career and logbook',
];

const CORE_ROWS = [
  { name: 'First officer', line: 'Four voices who talk and answer PTT commands.' },
  { name: 'Checklists and callouts', line: 'Normal and non-normal checklists. Callouts from taxi to shutdown.' },
  { name: 'Cabin PA', line: 'Plays boarding, safety, taxi, takeoff and arrival PAs.' },
  { name: 'Ground and GSX', line: 'GSX Pro boarding, fueling and pushback on MSFS. X-Plane 12 uses its own turnaround.' },
  { name: 'Briefing', line: 'Route, weather, METAR, TAF and SimBrief OFP.' },
  { name: 'Charts', line: 'ChartFox and Navigraph charts in the PDF viewer.' },
  { name: 'Map and Flight Watch', line: 'VATSIM traffic, navaids and airspace, plus Flight Watch for phase and fuel.' },
  { name: 'Career and logbook', line: 'Seven ranks, Cadet to Check Captain. Every flight logged.' },
  { name: 'Flights and status', line: 'Dispatch plans route and fuel. Status Board shows the flight.' },
];

const MODULES = [
  { name: 'Status Board', line: 'Active flight, weather and services at a glance.' },
  { name: 'VATSIM FIDS', line: 'Live departures, arrivals and ATIS for any airport.' },
  { name: 'Dispatch', line: 'Plan the route, fuel and load before you fly.' },
  { name: 'Briefing', line: 'OFP, weather, NOTAMs and charts in one view.' },
  { name: 'Flight Watch', line: 'Watch phase, fuel and progress during the flight.' },
  { name: 'Performance', line: 'Takeoff, landing and fuel numbers for your aircraft.' },
  { name: 'Runway Awareness', line: 'Runway and taxiway callouts in the cockpit.' },
  { name: 'Network', line: 'VATSIM pilots, controllers and radio traffic.' },
  { name: 'Map', line: 'Live traffic, navaids, airspace and airport surfaces.' },
  { name: 'Datalink', line: 'CPDLC and ACARS messages in one place.' },
  { name: 'Ground Control', line: 'Services, gates and pushback from one panel.' },
  { name: 'Announcer', line: 'Cabin and PA announcements with real voices.' },
  { name: 'Procedures', line: 'Normal and non-normal checklists at your side.' },
  { name: 'Logbook', line: 'Every flight logged with landings and totals.' },
  { name: 'Black Box', line: 'Record, replay and export the flight data.' },
  { name: 'Career', line: 'Ranks, contracts, pay and a flying career.' },
  { name: 'Cabin', line: 'Top-down cabin view with crew and passengers.', pro: true },
  { name: 'Crew', line: 'First officers with voices, callouts and chemistry.', pro: true },
];

const CAREER_STEPS = [
  { name: 'Profile', line: 'Name, date of birth, home airport and airline. Up to eight profiles.' },
  { name: 'Rank', line: 'Cadet to Check Captain. Hours, sectors, landing quality and pay move you up.' },
  { name: 'Dispatch', line: 'Real routes for your airline, real-world schedules or your own route.' },
  { name: 'SimBrief', line: 'Open SimBrief with the flight filled in. Matching plans show the Career flight label.' },
  { name: 'Logbook', line: 'Every sector, landing and hour kept and charted.' },
];

const PRO_FEATURES = [
  { name: 'Voices', line: 'Iris, Miles, Sana and Rex. Natural speech on every call.' },
  { name: 'Airline packs', line: 'Airline callouts, cabin and ground announcements.' },
  { name: 'Cabin simulation', line: 'Cabin crew and passengers, service and a PA score.' },
  { name: 'Career', line: 'Up to 8 airline profiles, ranks, contracts and pay.' },
  { name: 'Logbook', line: 'Every flight kept and charted, with cloud sync.' },
];

export default function Home() {
  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="Ops Room is your EFB, first officer, cabin and ground crew in MSFS 2020, 2024 and X-Plane 12. It stays with you from the first checklist to the last logbook entry."
        path="/"
      />

      <section className="home-hero" aria-labelledby="home-title">
        <div className="container home-hero-grid">
          <div className="home-hero-copy">
            <p className="home-kicker">Cockpit operations suite for flight simulators</p>
            <h1 id="home-title">From cold and dark to shutdown, on one tablet.</h1>
            <p className="lead">
              Ops Room is your EFB, first officer, cabin and ground crew in MSFS 2020, 2024 and X-Plane 12. It stays with you from the first checklist to the last logbook entry.
            </p>
            <ul className="home-hero-points">
              {HERO_BULLETS.map((line) => <li key={line}>{line}</li>)}
            </ul>
            <div className="btn-row home-hero-actions">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <a href="#pro" className="btn btn-secondary">See Pro</a>
            </div>
            <p className="home-hero-note">Free download for Windows 10 and 11. No account needed.</p>
          </div>
          <HomeLivePanel />
        </div>
      </section>

      <section className="section home-does" id="features" aria-labelledby="features-title">
        <div className="container">
          <div className="home-section-head">
            <div>
              <h2 id="features-title">What OPS ROOM does.</h2>
            </div>
            <Link to="/features" className="text-link">See every module</Link>
          </div>
          <ul className="home-does-list">
            {CORE_ROWS.map((row, index) => (
              <li key={row.name} className="home-does-row">
                <span className="home-does-num" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
                <h3>{row.name}</h3>
                <p>{row.line}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="section home-fo" id="first-officer" aria-labelledby="fo-title">
        <div className="container">
          <div className="home-section-head">
            <div>
              <p className="home-kicker">Your first officer</p>
              <h2 id="fo-title">Talk to them about anything, or let them run the flight with you.</h2>
              <p className="home-section-lead">Both are part of the crew. No other flight sim addon gives you a first officer who answers on the radio and remembers the hours you fly together.</p>
            </div>
          </div>

          <div className="home-highlights">
            <article className="home-highlight">
              <h3>Talk about anything</h3>
              <p>Ask about the flight or anything else. Your first officer answers on push to talk, in their own voice, with their own personality.</p>
            </article>
            <article className="home-highlight">
              <h3>Runs checklists and callouts</h3>
              <p>Reads normal and non-normal checklists, makes the callouts from taxi to shutdown and sets gear, flaps, heading, speed, altitude, autopilot and lights.</p>
            </article>
          </div>

          <div className="home-crew-head">
            <div>
              <h3>Meet the four.</h3>
              <p>Real clips from the app. Play an intro or a short radio call for each first officer.</p>
            </div>
            <span className="home-crew-count">4 first officers · 8 clips</span>
          </div>
          <HearTheCrew />
        </div>
      </section>

      <section className="section home-cabin" id="cabin" aria-labelledby="cabin-title">
        <div className="container home-cabin-grid">
          <div className="home-cabin-visual">
            <HomeCabinDeck />
          </div>
          <div className="home-cabin-copy">
            <div className="home-pro-heading">
              <h2 id="cabin-title">Cabin and ground crew.</h2>
              <span className="home-pro-badge">Pro</span>
            </div>
            <p className="home-section-lead">Cabin crew, passengers, announcements and service move with your flight. Ground crew handles the turn on the apron.</p>
            <ul className="home-cabin-facts">
              <li>Cabin crew greet, walk the aisle and run the service.</li>
              <li>Passengers board, find their seats and leave.</li>
              <li>PA announcements, seatbelt sign and cabin score follow the flight.</li>
              <li>Ground services, fuel, catering and water run from Ground Control.</li>
            </ul>
            <div className="home-cabin-examples" aria-label="Two separate cabin controls">
              <div className="home-pa-pill">
                <span className="home-pa-icon" aria-hidden="true">
                  <svg viewBox="0 0 20 20" width="16" height="16" fill="none"><path d="M4 8v4h3l4 3V5L7 8H4Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" /><path d="M14 7.5c1 .8 1 4.2 0 5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
                </span>
                <span><b>Cabin announcement</b><small>Plays a PA in the flight</small></span>
              </div>
              <div className="home-open-cabin">
                <span><b>Open cabin</b><small>Opens the cabin deck</small></span>
                <span className="home-open-arrow" aria-hidden="true">&#8250;</span>
              </div>
            </div>
            <p className="home-cabin-note">Two separate controls in the app: one plays an announcement, the other opens the live cabin view.</p>
          </div>
        </div>
      </section>

      <section className="section home-packs" id="airline-packs" aria-labelledby="packs-title">
        <div className="container home-packs-grid">
          <div className="home-packs-copy">
            <h2 id="packs-title">Airline packs.</h2>
            <p className="home-packs-number"><strong>{PACK_COUNT}</strong> packs in the library. <strong>{FREE_PACKS.length}</strong> are free. <strong>{PRO_PACK_COUNT}</strong> come with Pro.</p>
            <p className="home-section-lead">Real airline announcements and backgrounds. Press a row to hear a clip from the airline packs.</p>
            <div className="home-pack-chips" aria-label="Free airline packs">
              {FREE_PACKS.map((code) => <span key={code} className="home-pack-chip">{code}</span>)}
            </div>
          </div>
          <div className="home-packs-player">
            <AnnouncementPlayer />
          </div>
        </div>
      </section>

      <section className="section home-modules" id="modules" aria-labelledby="modules-title">
        <div className="container">
          <div className="home-section-head">
            <div>
              <p className="home-kicker">Modules</p>
              <h2 id="modules-title">Every part of the flight in one place.</h2>
              <p className="home-section-lead">Open a module from the home grid or the rail. All of them share one flight.</p>
            </div>
          </div>
          <div className="home-module-grid">
            {MODULES.map((mod) => (
              <article key={mod.name} className="home-module">
                <div className="home-module-head">
                  <h3>{mod.name}</h3>
                  {mod.pro ? <span className="home-pro-tag">Pro</span> : null}
                </div>
                <p>{mod.line}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section home-career" id="career" aria-labelledby="career-title">
        <div className="container home-career-grid">
          <div className="home-career-copy">
            <div className="home-pro-heading">
              <h2 id="career-title">Career and logbook.</h2>
              <span className="home-pro-badge">Pro</span>
            </div>
            <p className="home-section-lead">Build a pilot, pick an airline and rank, dispatch a route that the airline really flies, then load it in SimBrief. Every sector goes into your logbook.</p>
            <p className="home-career-line">Cabin and crew are Pro too. The free app keeps the EFB, charts, Status Board, map, VATSIM FIDS and first officer basics.</p>
          </div>
          <div className="home-career-panel">
            <ol className="home-career-steps">
              {CAREER_STEPS.map((step, index) => (
                <li key={step.name}>
                  <span className="home-career-num" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
                  <div>
                    <b>{step.name}</b>
                    <p>{step.line}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      <section className="section home-pro" id="pro" aria-labelledby="pro-title">
        <div className="container home-pro-grid">
          <div className="home-pro-copy">
            <p className="home-kicker">Ops Room Pro</p>
            <h2 id="pro-title">The complete cockpit.</h2>
            <p className="home-section-lead">The voices, airline packs, cabin simulation, career and cloud logbook for the flights you fly most.</p>
            <div className="home-pro-price-block">
              <p className="home-pro-price"><span className="home-pro-cur">€</span>{PRICE_EUR} <em>paid once</em></p>
              <p className="home-pro-tax">Including VAT. Not a subscription.</p>
            </div>
            <div className="home-pro-actions">
              <button type="button" className="btn btn-primary" disabled aria-disabled="true">Coming soon</button>
              <Link to="/pro" className="text-link">See the Pro page</Link>
            </div>
            <p className="home-pro-state">Checkout is not open yet. Nothing is charged today.</p>
          </div>
          <div className="home-pro-features">
            <ul>
              {PRO_FEATURES.map((feature) => (
                <li key={feature.name}>
                  <b>{feature.name}</b>
                  <p>{feature.line}</p>
                </li>
              ))}
            </ul>
            <p className="home-pro-foot">Use on up to 6 PCs.</p>
          </div>
        </div>
      </section>

      <section className="section home-cta" aria-labelledby="cta-title">
        <div className="container home-cta-inner">
          <div>
            <h2 id="cta-title">Start with the free app.</h2>
            <p>Download for Windows, install and load a SimBrief flight. MSFS 2020, MSFS 2024 and X-Plane 12 are supported.</p>
          </div>
          <div className="btn-row">
            <Link to="/download" className="btn btn-primary">Download for Windows</Link>
            <Link to="/getting-started" className="text-link">Setup guide</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
