import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import {
  PRICE_EUR,
  FREE_PACKS_LINE,
  FREE_ITEMS,
  VATSIM_LINE,
  PRO_ITEMS,
  PRO_EXTRAS,
} from '../data/proOffer.js';
import './pro.css';

/*
 * OPS ROOM Pro page, round 17.
 * Purchase is off, so the page reads Coming soon and points to the free
 * download. If /api/stripe/status reports enabled true, the Buy button
 * opens the existing checkout flow.
 */

const ACTIVATION_STEPS = [
  'When Pro opens, press the Pro button. Stripe handles the card payment on its checkout page.',
  'Your licence key appears on the thank-you page and arrives by email.',
  'Open OPS ROOM, open Settings, then Activate License. Paste the key and press Activate.',
  'To move Pro to another PC, deactivate this PC first, then activate the new one.',
];

const PRO_ADDITIONS = [
  {
    name: 'Voices',
    line: 'Iris, Miles, Sana and Rex. Four first officers, four voices, PTT commands and callouts from taxi to shutdown.',
  },
  {
    name: 'Airline packs',
    line: '146 packs in total. 6 are free. Pro adds the other 140, with airline backgrounds and extra theme packs.',
  },
  {
    name: 'Cabin',
    line: 'Cabin crew and passengers move with the flight. Service timeline, PA score, special passengers and purser intercom.',
  },
  {
    name: 'Career and logbook',
    line: 'Seven ranks from Cadet to Check Captain, up to 8 profiles, contracts, type ratings, cloud sync and an A4 PDF logbook.',
  },
];

const PRO_ROWS = [
  {
    label: 'First officer',
    free: 'Crew preview: one sample character, no PTT commands',
    pro: 'All four voices, PTT commands, callouts, Hush, favourite per airline',
  },
  {
    label: 'Airline packs',
    free: '6 packs: DLH, BAW, UAE, BWA, QXE, VOZ',
    pro: 'All 146 packs, 140 more than free, plus themes and backgrounds',
  },
  {
    label: 'Cabin',
    free: 'Local announcer voices and default announcements',
    pro: 'Cabin crew, passengers, service timeline, PA score, purser intercom',
  },
  {
    label: 'Career and logbook',
    free: 'One profile, Cadet and Second Officer, local logbook, CSV and JSON export',
    pro: 'Up to 8 profiles, First Officer to Check Captain, contracts, type ratings, cloud sync, A4 PDF',
  },
  {
    label: 'Ground, taxi and diversion',
    free: 'Live Map, airport layout, default ground announcements',
    pro: 'GSX flows on MSFS with GSX Pro, X-Plane 12 turnaround, live taxi guidance, diversion report',
  },
  {
    label: 'Voices and Black Box',
    free: 'Local Phonon announcer, Black Box with CSV, GPX, KML and .opsbb',
    pro: 'Cloud neural voices, speech training, Black Box MP4 clips up to 5 minutes',
  },
  {
    label: 'Streaming and fleet',
    free: 'OBS Tools and local data',
    pro: 'Streamer kit overlays, live flight page, fleet hangar with wear and service costs',
  },
  {
    label: 'VATSIM features',
    free: 'FIDS, Network / Comms, Live Map, Datalink, Ground Control, Runway Awareness',
    pro: 'Free forever. No VATSIM feature is behind Pro',
  },
];

const SHOT_IDS = ['crew', 'cabin', 'career', 'fleet'];
const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

function BuyButton({ status, buyState, buyError, onBuy }) {
  if (!status.loaded) {
    return <p className="pro-state-note" role="status">Checking sales status.</p>;
  }
  if (!status.enabled) {
    return (
      <div className="pro-state" role="status">
        <p className="pro-soon">Coming soon</p>
        <p className="pro-state-line">Checkout is not open yet. Nothing is charged today.</p>
        <a href={NOTIFY_HREF} className="btn btn-secondary pro-notify">Email me when Pro opens</a>
      </div>
    );
  }
  const disabled = buyState === 'opening';
  return (
    <div className="buy-block">
      <button
        type="button"
        className="btn btn-primary buy-btn"
        onClick={onBuy}
        disabled={disabled}
        aria-busy={buyState === 'opening'}
      >
        {buyState === 'opening' ? 'Opening secure checkout...' : `Buy Pro: €${PRICE_EUR}`}
      </button>
      {buyError && <p className="buy-note buy-note--error" role="status">{buyError}</p>}
      <p className="buy-note">Secure checkout by Stripe. Total charged: €{PRICE_EUR} including VAT. No account needed.</p>
    </div>
  );
}

export default function Pro() {
  const [status, setStatus] = useState({ loaded: false, enabled: false });
  const [buyState, setBuyState] = useState('idle');
  const [buyError, setBuyError] = useState('');

  useEffect(() => {
    let alive = true;
    fetch('/api/stripe/status', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!alive) return;
        setStatus({ loaded: true, enabled: !!(data && data.enabled === true) });
      })
      .catch(() => {
        if (alive) setStatus({ loaded: true, enabled: false });
      });
    return () => { alive = false; };
  }, []);

  const handleBuy = async () => {
    if (buyState === 'opening' || !status.enabled) return;
    setBuyError('');
    setBuyState('opening');
    try {
      const resp = await fetch('/api/stripe/checkout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: '{}',
      });
      const body = await resp.json().catch(() => null);
      if (resp.ok && body && body.ok === true && body.url) {
        window.location.href = body.url;
        return;
      }
      setBuyError('Checkout is not open yet. Nothing was charged.');
    } catch {
      setBuyError('Checkout is not open yet. Nothing was charged.');
    }
    setBuyState('idle');
  };

  const shots = SHOT_IDS.map((id) => PRO_ITEMS.find((item) => item.id === id)).filter(Boolean);
  const extras = PRO_EXTRAS.filter((line) => !line.toLowerCase().includes('6 pcs'));

  return (
    <>
      <SEO
        title="OPS ROOM Pro: Coming Soon"
        description="OPS ROOM Pro adds four first officers, cabin crew and passengers, seven career ranks, 140 more airline packs, cloud logbook and GSX automation. €24.99 including VAT, once. Coming soon."
        path="/pro"
        keywords="OPS ROOM Pro, flight sim first officer, cabin service, pilot career, airline packs, GSX automation, cloud logbook"
      />

      <section className="page pro-page">
        <div className="container">

          <div className="pro-hero">
            <div className="pro-hero-copy">
              <p className="pro-label">OPS ROOM Pro</p>
              <h1>A crew, a cabin and a career.</h1>
              <p className="lead">
                Ops Room is an EFB, a talking first officer, cabin and ground crew, charts and a
                logbook for MSFS 2020, MSFS 2024 and X-Plane 12. Free gives you the EFB, the
                announcer and every VATSIM tool. Pro adds the full crew, the cabin and the career.
              </p>
              <p className="pro-coming-line">Pro is coming soon. The free app is ready now.</p>
              <div className="btn-row pro-hero-actions">
                <Link to="/download" className="btn btn-primary">Download for Windows</Link>
                <a href="#what-pro-adds" className="text-link">What Pro adds</a>
              </div>
            </div>

            <aside className="pro-price-card" id="pro-price" aria-label="Pro price and availability">
              <p className="pro-price-label">One-time licence</p>
              <p className="pro-price"><span className="pro-price-cur">€</span>{PRICE_EUR}</p>
              <p className="pro-price-tax">Including VAT. Paid once, not a subscription.</p>
              <p className="pro-price-small">6 PCs. Works offline for 14 days.</p>
              <BuyButton status={status} buyState={buyState} buyError={buyError} onBuy={handleBuy} />
              <p className="pro-price-after">
                When checkout opens, the key appears on the thank-you page and arrives by email.
              </p>
            </aside>
          </div>

          <section className="pro-block pro-what" id="what-pro-adds" aria-labelledby="pro-adds-title">
            <div className="pro-split">
              <div className="section-head">
                <h2 id="pro-adds-title">What Pro adds.</h2>
                <p>Voices, packs, cabin and career. In that order.</p>
              </div>
              <div>
                <ol className="pro-additions">
                  {PRO_ADDITIONS.map((item) => (
                    <li key={item.name}>
                      <b>{item.name}</b>
                      <p>{item.line}</p>
                    </li>
                  ))}
                </ol>
                <ul className="pro-extra" aria-label="Also in Pro">
                  {extras.map((line) => <li key={line}>{line}</li>)}
                </ul>
              </div>
            </div>
          </section>

          <section className="pro-block pro-compare" aria-labelledby="pro-compare-title">
            <div className="pro-split pro-compare-head">
              <div className="section-head">
                <h2 id="pro-compare-title">Free and Pro, side by side.</h2>
                <p>Free is a full EFB, not a trial.</p>
              </div>
              <p className="pro-compare-note">{VATSIM_LINE}</p>
            </div>
            <FreeProTable rows={PRO_ROWS} ariaLabel="Free and Pro features on the Pro page" />
            <p className="pro-pack-note">{FREE_PACKS_LINE}</p>
          </section>

          <section className="pro-block" aria-labelledby="pro-shots-title">
            <div className="section-head">
              <h2 id="pro-shots-title">Screens from the app.</h2>
              <p>Captured from the installed build. On a free install the Pro sections show a preview.</p>
            </div>
            <div className="pro-shots">
              {shots.map((item, index) => (
                <article className={`pro-row${index % 2 === 1 ? ' pro-row--flip' : ''}`} key={item.id} id={item.id}>
                  <figure className="pro-shot">
                    <img
                      src={shotWebp(item.shot, 800)}
                      srcSet={shotWebpSet(item.shot)}
                      sizes="(max-width: 760px) calc(100vw - 40px), 560px"
                      alt={item.alt}
                      width={1600}
                      height={1000}
                      loading="lazy"
                      decoding="async"
                    />
                    <figcaption>{item.caption}</figcaption>
                  </figure>
                  <div className="pro-row-body">
                    <h3>{item.title}</h3>
                    <p>{item.line}</p>
                    <ul>
                      {item.points.map((pt) => <li key={pt}>{pt}</li>)}
                    </ul>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className="pro-block pro-free" aria-labelledby="free-title">
            <div className="pro-split">
              <div>
                <h2 id="free-title">The free app is ready now.</h2>
                <p className="pro-free-line">Download it, load a SimBrief flight and fly. No account needed.</p>
                <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              </div>
              <ul className="pro-free-list">
                {FREE_ITEMS.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>
          </section>

          <section className="pro-block pro-activate" aria-labelledby="steps-title">
            <div className="pro-split">
              <div>
                <h2 id="steps-title">How activation will work.</h2>
                <ol className="pro-steps">
                  {ACTIVATION_STEPS.map((line) => <li key={line}>{line}</li>)}
                </ol>
                <p className="pro-support">
                  Questions or a lost key: <a href="mailto:support@opsroom.live">support@opsroom.live</a>
                </p>
              </div>
              <aside className="pro-cta" aria-label="Pro availability">
                <p className="pro-cta-line">Pro is not on sale yet.</p>
                <p className="pro-cta-note">Leave your email and we will tell you when checkout opens.</p>
                <div className="btn-row">
                  <a href={NOTIFY_HREF} className="btn btn-primary">Email me when Pro opens</a>
                  <Link to="/download" className="btn btn-secondary">Download the free app</Link>
                </div>
              </aside>
            </div>
          </section>
        </div>
      </section>
    </>
  );
}
