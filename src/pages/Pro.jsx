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
} from '../data/proOffer.js';
import './pro.css';

/*
 * OPS ROOM Pro page, round r6 (2026-12-30).
 * The page is always public and always shows the Coming soon state while
 * /api/stripe/status says sales are closed. The Buy button only appears if
 * that endpoint reports enabled true. Price: EUR 24.99 including VAT, once.
 */
const ACTIVATION_STEPS = [
  'When Pro opens, press Buy Pro. Stripe handles the card payment on its secure checkout page.',
  'Your licence key appears on the thank-you page and arrives by email.',
  'Open OPS ROOM, open Licence and Pro, paste the key and press ACTIVATE.',
  'To move Pro to a new PC, press DEACTIVATE THIS PC on the old PC first, then activate on the new one.',
];

const PRO_POINTS = [
  'Four first officers: Iris, Miles, Sana and Rex, each with their own voice and lines',
  'Cabin crew and passengers with a service timeline, PA score and special passengers',
  'Seven career ranks, up to 8 profiles, contracts, duty lines and a fleet hangar',
  '140 more airline packs, cloud logbook and sync, OBS overlays and streamer kit',
  'GSX automation on MSFS with GSX Pro, X-Plane 12 native turnaround, live taxi guidance and diversion report',
];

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
        <p className="pro-state-note">Leave your email and you will hear when Pro opens.</p>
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

  return (
    <>
      <SEO
        title="OPS ROOM Pro: Coming Soon"
        description="OPS ROOM Pro adds four first officers, cabin crew and passengers, seven career ranks, more airline packs, cloud logbook and GSX automation. €24.99 including VAT, once. Coming soon."
        path="/pro"
        keywords="OPS ROOM Pro, flight sim first officer, cabin service, pilot career, airline packs, GSX automation, cloud logbook"
      />

      <section className="page pro-page">
        <div className="container">

          <div className="pro-hero">
            <div className="pro-hero-copy">
              <p className="pro-label">OPS ROOM Pro</p>
              <h1>A first officer, a working cabin and a career.</h1>
              <p className="lead">
                Free gives you the EFB, a first officer, the cabin announcer and every VATSIM
                module. Pro adds the voices, the airline packs, cabin crew and passengers, and the
                full career and logbook.
              </p>
              <p className="pro-coming-line">Pro is coming soon. Nothing can be bought yet.</p>
            </div>

            <aside className="pro-price-card" id="pro-price" aria-label="Pro price and availability">
              <p className="pro-price-label">One-time licence</p>
              <p className="pro-price"><span className="pro-price-cur">€</span>{PRICE_EUR}</p>
              <p className="pro-price-tax">Including VAT. Paid once, not a subscription.</p>
              <p className="pro-price-small">Up to 6 PCs.</p>
              <BuyButton status={status} buyState={buyState} buyError={buyError} onBuy={handleBuy} />
              <p className="pro-price-after">
                When checkout opens, the key appears on the thank-you page and arrives by email.
              </p>
            </aside>
          </div>

          <section className="pro-block" aria-labelledby="pro-adds-title">
            <div className="pro-split">
              <div className="section-head">
                <h2 id="pro-adds-title">What Pro adds.</h2>
                <p>Voices first, then the packs, the cabin, the career and the tools that go with them.</p>
              </div>
              <ul className="pro-points">
                {PRO_POINTS.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>
          </section>

          <section className="pro-block pro-compare" aria-labelledby="pro-compare-title">
            <div className="section-head">
              <h2 id="pro-compare-title">Free and Pro, side by side.</h2>
              <p>Free is not a trial. Here is exactly what changes when Pro opens.</p>
            </div>
            <FreeProTable ariaLabel="Free and Pro features on the Pro page" />
            <p className="pro-pack-note">{FREE_PACKS_LINE}</p>
          </section>

          <section className="pro-block" aria-labelledby="pro-items-title">
            <div className="section-head">
              <h2 id="pro-items-title">Real screens from the app.</h2>
              <p>These captures come from the installed OPS ROOM build. On a free install the Pro sections show a preview and a Pro label.</p>
            </div>
            <div className="pro-shots">
              {PRO_ITEMS.slice(0, 4).map((item, index) => (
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
                <h2 id="free-title">{VATSIM_LINE}</h2>
                <p className="pro-free-line">The free app is not a trial. Pro is optional.</p>
                <Link to="/download" className="text-link">Download the free app</Link>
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
                <p className="pro-cta-line">Pro is coming soon.</p>
                <p className="pro-cta-note">Checkout and activation are not open yet. Nothing is charged.</p>
                <div className="btn-row">
                  <Link to="/download" className="btn btn-primary">Download for Windows</Link>
                  <a href={NOTIFY_HREF} className="btn btn-secondary">Email me when Pro opens</a>
                </div>
              </aside>
            </div>
          </section>
        </div>
      </section>
    </>
  );
}
