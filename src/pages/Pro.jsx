import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import { PRICE_EUR, COMPARE_ROWS } from '../data/proOffer.js';
import './pro.css';

const PRO_ROWS = [
  {
    id: 'voices',
    name: 'First officers',
    line: 'Four voices for push to talk, callouts and checklists.',
    file: 'audio-099.png',
    alt: 'OPS ROOM Audio and voice settings with outputs, volumes and callout settings',
  },
  {
    id: 'cabin',
    name: 'Cabin crew and PA',
    line: 'Cabin crew, passengers, a service timeline and a PA score.',
    file: 'announcer-099.png',
    alt: 'OPS ROOM Announcer page with Cabin crew and passengers and Cabin service timeline',
  },
  {
    id: 'career',
    name: 'Career',
    line: 'Seven ranks, eight profiles, contracts, type ratings and pay.',
    file: 'career-099.png',
    alt: 'OPS ROOM Career page with Cadet rank, contract and type ratings',
  },
  {
    id: 'packs',
    name: 'Airline packs',
    line: '140 more packs, extra themes and airline backgrounds.',
    file: 'packs-099.png',
    alt: 'OPS ROOM Theme and airline packs page',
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
        description="OPS ROOM Pro adds four first officers, cabin crew and passengers, seven career ranks, 140 more airline packs and cloud logbook. €24.99 including VAT, once. Coming soon."
        path="/pro"
        keywords="OPS ROOM Pro, flight sim first officer, cabin service, pilot career, airline packs, GSX automation, cloud logbook"
      />

      <section className="page pro-page">
        <div className="container">
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <p className="pro-label">OPS ROOM Pro</p>
              <h1>A crew, a cabin and a career.</h1>
              <p className="lead">Four first officers, a working cabin, a career and 140 more airline packs. Pro is coming soon. The free app is ready now.</p>
              <div className="pro-hero-actions">
                <Link to="/download" className="btn btn-primary">Download for Windows</Link>
                <a href="#what-pro-adds" className="text-link">What Pro adds</a>
              </div>
            </div>

            <aside className="pro-price-card" aria-label="Pro price and availability">
              <p className="pro-price-label">One-time licence</p>
              <p className="pro-price"><span>€</span>{PRICE_EUR}</p>
              <p className="pro-price-tax">Including VAT, paid once.</p>
              <p className="pro-price-small">Up to 6 PCs. Works offline for 14 days.</p>
              <PriceState status={status} />
            </aside>
          </div>

          <figure className="pro-hero-shot">
            <img
              src={shotWebp('crew-099.png', 800)}
              srcSet={shotWebpSet('crew-099.png')}
              sizes="(max-width: 1280px) calc(100vw - 40px), 1180px"
              alt="OPS ROOM Crew page with Iris, Miles, Rex and Sana and the Pro crew features"
              width={1600}
              height={1000}
              loading="eager"
              decoding="async"
            />
          </figure>

          <section className="pro-block pro-what" id="what-pro-adds" aria-labelledby="pro-adds-title">
            <div className="page-head">
              <h2 id="pro-adds-title">What Pro adds.</h2>
            </div>
            <div className="pro-rows">
              {PRO_ROWS.map((row) => (
                <article className="pro-row" key={row.id}>
                  <figure className="pro-shot">
                    <img
                      src={shotWebp(row.file, 800)}
                      srcSet={shotWebpSet(row.file)}
                      sizes="(max-width: 900px) calc(100vw - 40px), 590px"
                      alt={row.alt}
                      width={1600}
                      height={1000}
                      loading="lazy"
                      decoding="async"
                    />
                  </figure>
                  <div className="pro-row-body">
                    <h3>{row.name}</h3>
                    <p>{row.line}</p>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className="pro-block pro-compare" aria-labelledby="pro-compare-title">
            <div className="page-head">
              <h2 id="pro-compare-title">Free and Pro, side by side.</h2>
              <p className="lead">Free is a full EFB, not a trial.</p>
            </div>
            <FreeProTable rows={COMPARE_ROWS} ariaLabel="Free and Pro features on the Pro page" />
          </section>

          <section className="pro-block pro-close" aria-labelledby="pro-close-title">
            <h2 id="pro-close-title">Start with the free app.</h2>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/features" className="text-link">Inside the app</Link>
            </div>
          </section>
        </div>
      </section>
    </>
  );
}
