import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES, SITE } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import Reveal from '../components/Reveal.jsx';
import StatusBoardMini from '../components/StatusBoardMini.jsx';
import HearTheCrew from '../components/HearTheCrew.jsx';
import TryFirstOfficer from '../components/TryFirstOfficer.jsx';
import CareerLadder from '../components/CareerLadder.jsx';
import {
  PRICE_EUR,
  PRICE_SMALL,
  PRO_COMING_SOON,
  PRO_COMING_SOON_NOTE,
  PRO_ITEMS,
  FREE_ITEMS,
  PRO_PACK_COUNT,
  SIMS,
  XPLANE_LINE,
} from '../data/proOffer.js';
import './home.css';

/* Real 0.98.0 app screens, captured from the installed build. */
const HERO_SHOT = {
  file: 'status-board-098.png',
  alt: 'OPS ROOM Status Board with a Lufthansa flight DLH7AM from Frankfurt to Munich',
  label: 'Status Board',
};

/* The wow: what the app feels like in use. */
const WOW = [
  {
    id: 'crew',
    tag: 'Pro',
    file: 'crew-098.png',
    alt: 'OPS ROOM Crew page with the four first officer characters',
    title: 'A first officer with a face and a voice.',
    body: 'Iris, Rex, Sana and Miles are four flight officers with their own look, voice and personality. They answer your commands, run the callouts and remember the hours you fly together.',
    link: { to: '/pro', label: 'Meet the crew in Pro' },
  },
  {
    id: 'cabin',
    tag: 'Pro',
    file: 'announcer-098.png',
    alt: 'OPS ROOM Announcer with the cabin overview, cabin crew and cabin service sections',
    title: 'The cabin runs while you fly.',
    body: 'Cabin service timeline, PA quality and score, special passengers and airline SOPs, driven by the same sim events as the announcer.',
    link: { to: '/pro', label: 'See cabin service' },
  },
  {
    id: 'career',
    tag: 'Pro',
    file: 'career-ranks-098.png',
    alt: 'OPS ROOM Career rank ladder with pay and requirements',
    title: 'From Second Officer to Captain.',
    body: 'Hours, sectors, landing quality, pay and reputation move you up the rank ladder. Pro opens the command ranks and up to 8 career profiles.',
    link: { to: '/pro', label: 'See the career ranks' },
  },
  {
    id: 'raas',
    tag: 'Free',
    file: 'raas-098.png',
    alt: 'OPS ROOM Runway Awareness annunciator during an approach',
    title: 'Eyes out. Ears on the runway.',
    body: 'Runway Awareness calls hold short, on runway and approaching. The Live Map shows VATSIM traffic, your route and the airport surface on one screen.',
    link: { to: '/features', label: 'See Live Map and RAAS' },
  },
  {
    id: 'addons',
    tag: 'Free',
    file: 'flight-watch-098.png',
    alt: 'OPS ROOM Flight Watch showing live aircraft telemetry',
    title: 'Built for the study-level airliners.',
    body: 'Aircraft adapters for Fenix A320, PMDG 737 and 777, iniBuilds, FlyByWire, Aerosoft and FSLabs. Flight Watch reads live telemetry, and your first officer can set the FCU, lights, gear and doors.',
    link: { to: '/features', label: 'See the aircraft support' },
  },
];

const FAQ = [
  {
    q: 'Is OPS ROOM free?',
    a: 'Yes. The free app includes all 16 modules, the local announcer voices, 6 airline packs and local logbook. No account is needed. VATSIM features stay free forever.',
  },
  {
    q: 'What does Pro add?',
    a: 'The first officer crew, cabin service and special passengers, command ranks and extra career profiles, fleet hangar and wear, live taxi guidance, diversion report, one-press GSX automation, cloud logbook and streamer kit, 140 more airline packs, cloud voices and long Black Box exports.',
  },
  {
    q: 'What does Pro cost?',
    a: `€${PRICE_EUR} including VAT, paid once. It is not a subscription and covers up to 6 PCs. Pro is coming soon: checkout and activation are not open yet.`,
  },
  {
    q: 'Which simulators work?',
    a: 'Microsoft Flight Simulator 2020 and 2024, and X-Plane 12. MSFS uses FSUIPC 7 or 8, with SimConnect as a fallback. X-Plane 12 uses its local API and needs no FSUIPC. The EFB app, the in-sim toolbar panel, GSX Pro and Ground Control are MSFS only.',
  },
  {
    q: 'Do I need VATSIM or an account?',
    a: 'No. VATSIM is optional and there is no OPS ROOM account for the free app. Core telemetry, Black Box recording, logbook and analysis work offline.',
  },
];

function Shot({ file, alt, width, height, sizes, priority = false }) {
  return (
    <img
      src={shotWebp(file, 800)}
      srcSet={shotWebpSet(file)}
      sizes={sizes}
      alt={alt}
      width={width}
      height={height}
      loading={priority ? 'eager' : 'lazy'}
      fetchPriority={priority ? 'high' : undefined}
      decoding="async"
    />
  );
}

export default function Home() {
  const version = useLatestVersion();

  return (
    <div className="home">
      <SEO title={PAGE_TITLES.home} description={SITE.description} path="/" />

      {/* 1. Hero: what OPS ROOM is, one real screen, Pro above the fold */}
      <section className="home-hero">
        <div className="container">
          <div className="home-hero-grid">
            <div className="home-hero-copy">
              <p className="hero-eyebrow">Flight operations suite for Windows</p>
              <h1>Run the whole flight, from dispatch to debrief.</h1>
              <p className="lead">
                A free desktop suite for Microsoft Flight Simulator 2024 and 2020, and X-Plane 12.
                Dispatch, briefing, Flight Watch, Black Box and your logbook in one app. Pro adds
                the crew, the cabin and your career.
              </p>
              <ul className="sim-row" aria-label="Supported simulators">
                {SIMS.map((sim) => (
                  <li key={sim} className="sim-chip">
                    <span className="sim-chip-dot" aria-hidden="true" />
                    {sim}
                  </li>
                ))}
              </ul>
              <div className="btn-row">
                <Link to="/download" className="btn btn-primary">Download free</Link>
                <Link to="/pro" className="btn btn-secondary">See what Pro adds</Link>
              </div>
              <p className="home-hero-meta small faint">
                Free · Windows 10 and 11 · No account needed · Build v{version}
              </p>
            </div>

            <figure className="home-hero-shot">
              <Shot
                file={HERO_SHOT.file}
                alt={HERO_SHOT.alt}
                width="1600"
                height="1000"
                sizes="(max-width: 640px) calc(100vw - 40px), (max-width: 980px) calc(100vw - 80px), 620px"
                priority
              />
              <figcaption>{HERO_SHOT.label}. Real OPS ROOM 0.98 screen.</figcaption>
            </figure>
          </div>

          <StatusBoardMini />

          <div className="home-probar" role="region" aria-label="OPS ROOM Pro">
            <div className="home-probar-main">
              <span className="home-probar-name">OPS ROOM Pro</span>
              <span className="home-probar-line">
                First officer crew, cabin service, career ranks, taxi guidance and {PRO_PACK_COUNT} airline packs.
              </span>
            </div>
            <div className="home-probar-side">
              <span className="home-probar-price">€{PRICE_EUR} once · up to 6 PCs</span>
              <span className="home-probar-state">Coming soon</span>
              <Link to="/pro" className="text-link home-probar-link">See Pro</Link>
            </div>
          </div>
        </div>
      </section>

      <HearTheCrew />

      <TryFirstOfficer />

      {/* 2. The wow: real screens, one after another */}
      <section className="section home-wow" aria-labelledby="wow-title">
        <div className="container">
          <Reveal className="home-sec-head">
            <h2 id="wow-title">More than a dashboard. It feels like a crew.</h2>
          </Reveal>
          <div className="home-wow-list">
            {WOW.map((item, i) => (
              <Reveal as="article" key={item.id} className={`home-wow-row${i % 2 ? ' is-flip' : ''}`}>
                <figure className="home-wow-shot">
                  <Shot
                    file={item.file}
                    alt={item.alt}
                    width="1600"
                    height="1000"
                    sizes="(max-width: 900px) calc(100vw - 40px), 600px"
                  />
                </figure>
                <div className="home-wow-copy">
                  <span className={`home-tag${item.tag === 'Pro' ? ' home-tag--pro' : ''}`}>{item.tag}</span>
                  <h3>{item.title}</h3>
                  <p>{item.body}</p>
                  <Link to={item.link.to} className="text-link">{item.link.label}</Link>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <CareerLadder />

      {/* 3. Free vs Pro */}
      <section className="section home-freepro" id="free-pro" aria-labelledby="freepro-title">
        <div className="container">
          <Reveal className="home-free-band">
            <div className="home-free-head">
              <h2>Free, forever.</h2>
              <Link to="/download" className="btn btn-primary">Download free</Link>
            </div>
            <ul className="home-free-list">
              {FREE_ITEMS.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </Reveal>

          <div className="home-pro-head">
            <h2 id="freepro-title">Pro adds the crew, the cabin and the career.</h2>
          </div>
          <div className="home-pro-grid">
            {PRO_ITEMS.map((item, i) => (
              <Reveal as="article" key={item.id} className="home-pro-card" delay={(i % 2) * 60}>
                <figure className="home-pro-shot">
                  <Shot
                    file={item.shot}
                    alt={item.alt}
                    width="1600"
                    height="1000"
                    sizes="(max-width: 700px) calc(100vw - 40px), (max-width: 1100px) calc(50vw - 40px), 520px"
                  />
                </figure>
                <div className="home-pro-body">
                  <h3>{item.title}</h3>
                  <p>{item.line}</p>
                  <ul className="home-pro-points">
                    {item.points.map((pt) => <li key={pt}>{pt}</li>)}
                  </ul>
                </div>
              </Reveal>
            ))}
          </div>
          <p className="home-pro-more">
            <Link to="/pro" className="text-link">Full Pro list and activation steps</Link>
          </p>
        </div>
      </section>

      {/* 4. Price */}
      <section className="section home-price" id="price" aria-labelledby="price-title">
        <div className="container home-price-grid">
          <Reveal className="home-price-copy">
            <h2 id="price-title">One price. One payment.</h2>
            <p className="home-price-big">
              <span className="home-price-cur">€</span>{PRICE_EUR}
            </p>
            <p className="home-price-small">{PRICE_SMALL}</p>
            <p className="home-price-vat">Price includes VAT.</p>
            <div className="home-price-state">
              <span className="pill pill--warn"><span className="dot" aria-hidden="true" /> Coming soon</span>
              <span>{PRO_COMING_SOON} {PRO_COMING_SOON_NOTE}</span>
            </div>
            <div className="btn-row home-price-actions">
              <Link to="/pro" className="btn btn-secondary">Full Pro details</Link>
              <Link to="/download" className="btn btn-ghost">Get the free app</Link>
            </div>
          </Reveal>
          <Reveal className="home-price-list" delay={80}>
            <h3>Every Pro item</h3>
            <ul>
              {PRO_ITEMS.map((item) => <li key={item.id}>{item.title}</li>)}
              <li>Early access to unfinished features</li>
              <li>Used on up to 6 PCs</li>
            </ul>
          </Reveal>
        </div>
      </section>

      {/* 5. Setup */}
      <section className="section home-setup" id="setup" aria-labelledby="setup-title">
        <div className="container">
          <Reveal className="home-sec-head">
            <h2 id="setup-title">Set up in minutes.</h2>
          </Reveal>
          <div className="home-setup-grid">
            <Reveal className="home-setup-card">
              <h3>MSFS 2024 and MSFS 2020</h3>
              <p>Install FSUIPC 7 or 8 before your first flight. SimConnect works as a fallback for basic data. The EFB app, the in-sim toolbar panel, GSX Pro and Ground Control are MSFS only.</p>
              <Link to="/getting-started" className="text-link">MSFS setup guide</Link>
            </Reveal>
            <Reveal className="home-setup-card" delay={80}>
              <h3>X-Plane 12</h3>
              <p>{XPLANE_LINE}</p>
              <Link to="/getting-started" className="text-link">X-Plane 12 setup</Link>
            </Reveal>
          </div>
        </div>
      </section>

      {/* 6. FAQ */}
      <section className="section home-faq" id="faq" aria-labelledby="home-faq-title">
        <div className="container home-faq-grid">
          <Reveal className="home-faq-head">
            <h2 id="home-faq-title">Questions, answered.</h2>
            <Link to="/faq" className="text-link">All questions</Link>
          </Reveal>
          <div className="home-faq-list">
            {FAQ.map((row) => (
              <details key={row.q} className="home-faq-item">
                <summary className="home-faq-q">
                  <span>{row.q}</span>
                  <span className="home-faq-plus" aria-hidden="true" />
                </summary>
                <p className="home-faq-a">{row.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
