import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import HearTheCrew from '../components/HearTheCrew.jsx';
import { PRICE_EUR, PRO_LEADS } from '../data/proOffer.js';
import './home.css';

/* Home page, landing round 2026-12-30.
   Five sections: hero, features, first officers with audio, Pro offer, free download and setup.
   One 12 column grid, one spacing scale, one type scale. Flat surfaces, real app screens only. */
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

export default function Home() {
  const version = useLatestVersion();

  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="OPS ROOM is a cockpit companion for MSFS 2020, 2024 and X-Plane 12. It talks, calls, runs checklists and handles the cabin and ground. Free download for Windows."
        path="/"
      />

      {/* Hero: one promise, one real app screen, two actions */}
      <section className="home-hero" aria-labelledby="home-title">
        <div className="container home-grid">
          <div className="home-hero-copy">
            <h1 id="home-title">Run your airline from the cockpit.</h1>
            <p className="lead">
              OPS ROOM is a cockpit companion for MSFS 2020, 2024 and{' '}
              <span className="home-nowrap">X-Plane 12</span>. It talks, calls, runs checklists and
              handles the cabin and ground alongside you.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <a href="#crew" className="btn btn-secondary">Hear the crew</a>
            </div>
            <p className="home-meta">
              Free app · Pro is coming soon · Windows 10 and 11 · Build&nbsp;v{version}
            </p>
          </div>
          <figure className="home-shot">
            <img
              src={shotWebp('crew-099-150.png', 800)}
              srcSet={shotWebpSet('crew-099-150.png')}
              sizes="(max-width: 900px) calc(100vw - 40px), 620px"
              alt="OPS ROOM Crew page in the app, with Iris, Miles, Sana and Rex and the crew features"
              width={1600}
              height={1000}
              fetchPriority="high"
              decoding="async"
            />
            <figcaption>Crew page in OPS ROOM 0.99.</figcaption>
          </figure>
        </div>
      </section>

      {/* Features: one plain row per module, no cards or icons */}
      <section className="section home-features" id="features" aria-labelledby="features-title">
        <div className="container home-grid">
          <div className="home-features-head">
            <h2 id="features-title">What OPS ROOM does.</h2>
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

      {/* First officers: four calm rows, one play button and one progress line each */}
      <section className="section home-crew" id="crew" aria-labelledby="crew-title">
        <div className="container home-grid">
          <div className="home-crew-head">
            <h2 id="crew-title">Meet your first officer.</h2>
            <p>Four voices, each with their own personality. Press play to hear one.</p>
          </div>
          <div className="home-crew-list">
            <HearTheCrew />
          </div>
        </div>
      </section>

      {/* Pro offer: plain price, five lines, availability */}
      <section className="section home-pro" id="pro" aria-labelledby="pro-title">
        <div className="container home-grid">
          <div className="home-pro-copy">
            <h2 id="pro-title">What Pro adds.</h2>
            <p className="home-price">
              <span className="home-price-cur">€</span>{PRICE_EUR}
            </p>
            <p className="home-price-line">Including VAT, once. Up to 6 PCs.</p>
            <p className="home-pro-state">
              Pro is coming soon. Checkout is not open yet, so nothing is charged today.
            </p>
          </div>
          <div className="home-pro-list">
            <ul>
              {PRO_LEADS.map((line) => <li key={line}>{line}</li>)}
            </ul>
            <p className="home-note">
              Free keeps every VATSIM module, local voices, 6 airline packs and the local logbook.
            </p>
          </div>
        </div>
      </section>

      {/* Free download, Modules and Setup */}
      <section className="section home-free" id="free" aria-labelledby="free-title">
        <div className="container home-grid">
          <div className="home-free-copy">
            <h2 id="free-title">Free to download. Not a trial.</h2>
            <p>
              Every VATSIM module, Flight Watch, Dispatch, Briefing, Logbook, Black Box and six
              airline packs are free. No account is needed.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <Link to="/features" className="text-link">See every module</Link>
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
