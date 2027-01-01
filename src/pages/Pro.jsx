import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import Reveal from '../components/Reveal.jsx';
import { PRICE_EUR, COMPARE_ROWS } from '../data/proOffer.js';
import './pro.css';

const LEDGER = [
  {
    id: 'voices',
    index: '01',
    name: 'First officer voices',
    line: 'Four first officers with their own voice, face and manner. Cloud voices in Pro, local voices on Free.',
    points: [
      'Iris, Miles, Sana and Rex, each with a different voice',
      'Push to talk commands for seven aircraft systems',
      'Callouts, checklists, Hush and a favourite officer per airline',
    ],
    media: '/screenshots/r22-crew.webp',
    alt: 'OPS ROOM Crew page with the four first officers and the crew settings panel',
    caption: 'Crew page',
    side: 'right',
  },
  {
    id: 'packs',
    index: '02',
    name: 'Airline packs and themes',
    line: '146 airline packs in the library. Six are free. Pro adds the other 140, extra theme packs and the airline background library.',
    points: [
      'Airline themes repaint the accent, background and logo',
      'Announcement packs and airline backgrounds',
      'Four looks in the app: default, Lufthansa, easyJet and Austrian',
    ],
    livery: true,
    side: 'left',
  },
  {
    id: 'career',
    index: '03',
    name: 'Career and logbook',
    line: 'A career that follows every sector, with a logbook that stays with you across PCs.',
    points: [
      'Seven ranks from Cadet to Check Captain',
      'Up to eight profiles, contracts, duty lines and type ratings',
      'Cloud logbook sync, A4 PDF export and the fleet hangar',
    ],
    media: '/screenshots/r22-career.webp',
    alt: 'OPS ROOM Career page with rank progress, pay totals and passenger experience',
    caption: 'Career page',
    side: 'right',
  },
  {
    id: 'cabin',
    index: '04',
    name: 'Cabin crew and passengers',
    line: 'The cabin runs with the flight. Crew work the aisle, passengers fill the seats and the service follows the stage.',
    points: [
      'Cabin service timeline and PA score',
      'Special passengers and purser intercom',
      'SOP packs and cabin states through the flight',
    ],
    media: '/screenshots/r22-cabin.webp',
    alt: 'OPS ROOM Cabin page with the A320 seat plan, passenger panel, doors and crew list',
    caption: 'Cabin page',
    side: 'left',
  },
];

const LIVERY = [
  { id: 'none', label: 'No airline, default', src: '/screenshots/r22-airline-no-airline.webp', alt: 'OPS ROOM Status Board in the default graphite look with no airline theme' },
  { id: 'lh', label: 'Lufthansa', src: '/screenshots/r22-airline-lufthansa.webp', alt: 'OPS ROOM Status Board with the Lufthansa airline theme' },
  { id: 'u2', label: 'easyJet', src: '/screenshots/r22-airline-easyjet.webp', alt: 'OPS ROOM Status Board with the easyJet airline theme' },
  { id: 'os', label: 'Austrian', src: '/screenshots/r22-airline-austrian.webp', alt: 'OPS ROOM Status Board with the Austrian airline theme' },
];

const MORE = [
  {
    title: 'Ground and turnaround',
    rows: [
      ['GSX', 'Departure, arrival and turnaround flows on MSFS 2020 and 2024 with GSX Pro'],
      ['X-Plane 12', 'Native nine-step turnaround'],
      ['Taxi', 'Live taxi route and follow-me guidance on the Live Map'],
      ['Diversion', 'Automatic detection and a post-flight report'],
    ],
  },
  {
    title: 'Logbook and streamer kit',
    rows: [
      ['Sync', 'Logbook, career, scratchpad and aircraft bindings across your PCs'],
      ['Export', 'A4 PDF logbook and fleet hangar with per-airframe wear'],
      ['Stream', 'OBS overlays and an opt-in live flight page'],
    ],
  },
  {
    title: 'Voices and Black Box',
    rows: [
      ['Cloud voices', 'Neural announcer and cabin crew voices, with local voice fallback'],
      ['Speech', 'Recognition training with your own correction rules and hotwords'],
      ['Black Box', 'MP4 clip export up to five minutes and 3000 frames'],
    ],
  },
];

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

function PriceState({ status }) {
  if (!status.loaded) {
    return <p className="pro-state-note" role="status">Checking sales status.</p>;
  }
  if (!status.enabled) {
    return (
      <div className="pro-state" role="status">
        <p className="pro-soon">Coming soon</p>
        <p className="pro-state-line">Checkout is not open yet. Nothing is charged today.</p>
        <a href={NOTIFY_HREF} className="btn btn-primary pro-notify">Email me when Pro opens</a>
      </div>
    );
  }
  return (
    <div className="pro-state" role="status">
      <p className="pro-state-line">Checkout is open.</p>
      <Link to="/download" className="btn btn-primary">Open the app</Link>
    </div>
  );
}

function ProFigure({ src, alt, caption, className = '' }) {
  return (
    <figure className={`shot-visual shot-visual--plain pro-figure ${className}`.trim()}>
      <div className="shot-visual-frame">
        <img
          src={src}
          alt={alt}
          width={1600}
          height={1000}
          loading="lazy"
          decoding="async"
        />
      </div>
      {caption ? (
        <figcaption className="shot-visual-chip"><span className="shot-visual-chip-dot" aria-hidden="true" />{caption}</figcaption>
      ) : null}
    </figure>
  );
}

function LedgerMedia({ row }) {
  if (row.livery) {
    return (
      <div className="pro-livery-grid">
        {LIVERY.map((item) => (
          <figure className="pro-livery" key={item.id}>
            <img src={item.src} alt={item.alt} width={1600} height={1000} loading="lazy" decoding="async" />
            <figcaption>{item.label}</figcaption>
          </figure>
        ))}
      </div>
    );
  }
  return <ProFigure src={row.media} alt={row.alt} caption={row.caption} />;
}

export default function Pro() {
  const [status, setStatus] = useState({ loaded: false, enabled: false });

  useEffect(() => {
    let alive = true;
    fetch('/api/stripe/status', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (alive) setStatus({ loaded: true, enabled: !!(data && data.enabled === true) });
      })
      .catch(() => {
        if (alive) setStatus({ loaded: true, enabled: false });
      });
    return () => { alive = false; };
  }, []);

  return (
    <>
      <SEO
        title="OPS ROOM Pro: Coming Soon"
        description="OPS ROOM Pro adds four first officers with cloud voices, cabin crew and passengers, seven career ranks, 140 more airline packs and cloud logbook. €24.99 including VAT, once. Coming soon."
        path="/pro"
        keywords="OPS ROOM Pro, flight sim first officer, cabin service, pilot career, airline packs, GSX automation, cloud logbook"
      />

      <div className="page pro-page">
        <div className="container">
          <section className="pro-hero" aria-labelledby="pro-title">
            <Reveal className="pro-hero-copy">
              <p className="pro-eyebrow">OPS ROOM Pro</p>
              <h1 id="pro-title">A crew, a cabin <span className="tone-acc">and a career.</span></h1>
              <p className="lead">Four first officers with cloud voices, a working cabin, a career and 140 more airline packs. Pro is coming soon. The free app is ready now.</p>
              <div className="pro-hero-actions">
                <Link to="/download" className="btn btn-primary">Download for Windows</Link>
                <a href="#what-pro-adds" className="text-link">What Pro adds</a>
              </div>
            </Reveal>

            <Reveal as="aside" className="pro-price-card" delay={80} aria-label="Pro price and availability">
              <p className="pro-price-label">One-time licence</p>
              <p className="pro-price"><span>€</span>{PRICE_EUR}</p>
              <p className="pro-price-tax">Including VAT, paid once.</p>
              <p className="pro-price-small">Up to 6 PCs. Works offline for 14 days.</p>
              <PriceState status={status} />
            </Reveal>
          </section>

          <figure className="shot-visual shot-visual--plain pro-band">
            <div className="shot-visual-frame">
              <img
                src="/screenshots/r22-announcer.webp"
                alt="OPS ROOM Announcer page with the cabin crew and passenger panel"
                width={1600}
                height={1000}
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>
            <figcaption className="shot-visual-chip"><span className="shot-visual-chip-dot" aria-hidden="true" />Announcer and cabin</figcaption>
          </figure>

          <section className="pro-block pro-what" id="what-pro-adds" aria-labelledby="pro-adds-title">
            <Reveal className="pro-ledger-head">
              <div>
                <p className="pro-section-tag">What Pro adds</p>
                <h2 id="pro-adds-title">The crew, the cabin <span className="tone-acc">and the career.</span></h2>
              </div>
              <p>Free gives you the full EFB. Pro adds the voices, the airline library, the career and the cloud logbook.</p>
            </Reveal>

            <div className="pro-rows">
              {LEDGER.map((row) => (
                <Reveal as="article" className="pro-row" key={row.id} delay={40}>
                  <div className="pro-row-copy">
                    <p className="pro-row-index">{row.index}</p>
                    <h3>{row.name}</h3>
                    <p className="pro-row-line">{row.line}</p>
                    <ul className="check-list pro-points">
                      {row.points.map((point) => <li key={point}>{point}</li>)}
                    </ul>
                  </div>
                  <div className="pro-row-media">
                    <LedgerMedia row={row} />
                  </div>
                </Reveal>
              ))}
            </div>
          </section>

          <section className="pro-block pro-more" aria-labelledby="pro-more-title">
            <Reveal className="pro-more-head">
              <p className="pro-section-tag">Also in Pro</p>
              <h2 id="pro-more-title">More of the flight <span className="tone-acc">in the licence.</span></h2>
            </Reveal>
            <div className="pro-more-grid">
              {MORE.map((group) => (
                <Reveal as="section" className="pro-more-col" key={group.title} delay={40}>
                  <h3>{group.title}</h3>
                  <dl className="pro-spec">
                    {group.rows.map(([term, desc]) => (
                      <div key={term}>
                        <dt>{term}</dt>
                        <dd>{desc}</dd>
                      </div>
                    ))}
                  </dl>
                </Reveal>
              ))}
            </div>
          </section>

          <section className="pro-block pro-compare" aria-labelledby="pro-compare-title">
            <Reveal className="pro-compare-head">
              <div>
                <p className="pro-section-tag">Free and Pro</p>
                <h2 id="pro-compare-title">Side by side, <span className="tone-acc">plain and open.</span></h2>
              </div>
              <p>Free is a full EFB, not a trial. Every VATSIM feature stays free forever.</p>
            </Reveal>
            <FreeProTable rows={COMPARE_ROWS} ariaLabel="Free and Pro features on the Pro page" />
          </section>

          <Reveal as="section" className="pro-close" aria-labelledby="pro-close-title">
            <div>
              <p className="pro-section-tag">Start today</p>
              <h2 id="pro-close-title">Start with <span className="tone-acc">the free app.</span></h2>
              <p>Install on Windows 10 or 11 and load a SimBrief flight. Pro opens later.</p>
            </div>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/features" className="text-link">Inside the app</Link>
            </div>
          </Reveal>
        </div>
      </div>
    </>
  );
}
