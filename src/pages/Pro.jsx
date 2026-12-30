import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import NotFound from './NotFound.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import { useProPage } from '../hooks/useProPage.js';
import {
  PRICE_EUR,
  PRICE_TERMS,
  PRICE_TAX_LINE,
  PRICE_TAX_NOTE,
  VATSIM_LINE,
  PRO_LEADS,
  PRO_ITEMS,
  FREE_ITEMS,
  PRO_COMING_SOON,
  PRO_COMING_SOON_NOTE,
  FREE_PACKS_LINE,
} from '../data/proOffer.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './pro.css';

/*
 * OPS ROOM Pro page.
 * Visibility sits behind ONE runtime switch, /api/pro-page.json:
 *   missing or {"enabled": false} -> NotFound
 *   {"enabled": true}             -> this page renders
 * The Buy button has its own separate sales state from /api/stripe/status.
 * While sales are closed the page shows the coming-soon state and never calls
 * checkout. Price: EUR 24.99 including VAT, one-time, up to 6 PCs.
 * The checkout charges 24.99 EUR total with no extra tax line.
 */

const ACTIVATION_STEPS = [
  'When Pro opens, press Buy Pro. Stripe handles the card payment on its secure checkout page.',
  'Your licence key appears on the thank-you page and arrives by email.',
  'Open OPS ROOM, open Licence & Pro, paste the key and press ACTIVATE.',
  'To move Pro to a new PC, press DEACTIVATE THIS PC on the old PC first, then activate the key on the new one.',
];

function BuyButton({ status, buyState, buyError, onBuy }) {
  if (!status.loaded) {
    return <p className="pro-state-note" role="status">Checking sales status…</p>;
  }
  if (!status.enabled) {
    return (
      <div className="pro-state" role="status">
        <span className="pro-state-badge"><span className="dot" aria-hidden="true" /> Coming soon</span>
        <p className="pro-state-line">{PRO_COMING_SOON}</p>
        <p className="pro-state-note">{PRO_COMING_SOON_NOTE}</p>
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
        {buyState === 'opening' ? 'Opening secure checkout…' : `Buy Pro: €${PRICE_EUR}`}
      </button>
      {buyError && <p className="buy-note buy-note--error" role="status">{buyError}</p>}
      <p className="buy-note">Secure checkout by Stripe. Total charged: €{PRICE_EUR} including VAT. No account needed.</p>
    </div>
  );
}

function ProPage() {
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
        title="OPS ROOM Pro: first officer, cabin and career | OPS ROOM"
        description="OPS ROOM Pro adds four first officers, a working cabin, seven career ranks, 140 more airline packs, GSX automation, cloud logbook and streamer kit. €24.99 including VAT, once, up to 6 PCs."
        path="/pro"
        keywords="OPS ROOM Pro, flight sim first officer, cabin service, pilot career, airline packs, GSX automation, cloud logbook, streamer kit"
      />

      <section className="page pro-page">
        <div className="container">

          {/* Hero: the promise, the list and the price */}
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <p className="home-kicker">OPS ROOM Pro</p>
              <h1>A first officer, a working cabin and a career.</h1>
              <p className="lead">
                One licence adds the crew, the cabin, the career, the airline packs and the pilot
                tools to the free OPS ROOM app.
              </p>
              <ul className="pro-leads">
                {PRO_LEADS.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price and availability">
              <span className="pro-price-label">One-time licence</span>
              <p className="pro-price"><span className="pro-price-cur">€</span>{PRICE_EUR}</p>
              <p className="pro-price-terms">{PRICE_TERMS}</p>
              <p className="pro-price-tax">{PRICE_TAX_LINE}</p>
              <p className="pro-price-small">{PRICE_TAX_NOTE}</p>
              <div className="pro-price-rule" aria-hidden="true" />
              <BuyButton status={status} buyState={buyState} buyError={buyError} onBuy={handleBuy} />
              <p className="pro-price-after">
                When checkout opens, the key appears on the thank-you page and arrives by email.
              </p>
            </aside>
          </div>

          {/* Free vs Pro */}
          <section className="pro-block pro-compare" aria-labelledby="pro-compare-title">
            <div className="section-head">
              <h2 id="pro-compare-title">What changes when you pay.</h2>
              <p>Free is not a trial. Here is exactly what Pro adds on top.</p>
            </div>
            <FreeProTable ariaLabel="Free and Pro features on the Pro page" />
          </section>

          {/* Every Pro item with its real 0.99 screen */}
          <section className="pro-block" aria-labelledby="pro-items-title">
            <div className="section-head">
              <h2 id="pro-items-title">Every Pro feature, with its real screen.</h2>
              <p>
                These captures come from the installed OPS ROOM 0.99 build. On a free install the
                Pro sections show the real preview or PRO label.
              </p>
            </div>
            <div className="pro-items">
              {PRO_ITEMS.map((item) => (
                <article className="pro-item" key={item.id} id={item.id}>
                  <figure className="pro-shot">
                    <img
                      src={shotWebp(item.shot, 800)}
                      srcSet={shotWebpSet(item.shot)}
                      sizes="(max-width: 700px) calc(100vw - 42px), (max-width: 1100px) calc(50vw - 42px), 540px"
                      alt={item.alt}
                      width="1600"
                      height="1000"
                      loading="lazy"
                      decoding="async"
                    />
                    <figcaption>{item.caption}</figcaption>
                  </figure>
                  <div className="pro-item-body">
                    <h3>{item.title}</h3>
                    <p>{item.line}</p>
                    <ul className="pro-item-points">
                      {item.points.map((pt) => <li key={pt}>{pt}</li>)}
                    </ul>
                  </div>
                </article>
              ))}
            </div>
            <p className="pro-items-note">
              {FREE_PACKS_LINE} Early access to unfinished features is included too.
            </p>
          </section>

          {/* Free stays free */}
          <section className="pro-block pro-free" aria-labelledby="free-title">
            <div className="pro-free-grid">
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

          {/* Activation */}
          <section className="pro-block pro-activate" aria-labelledby="steps-title">
            <div className="pro-activate-grid">
              <div>
                <div className="section-head">
                  <h2 id="steps-title">How activation will work</h2>
                </div>
                <ol className="steps pro-steps">
                  {ACTIVATION_STEPS.map((line) => <li key={line}>{line}</li>)}
                </ol>
                <p className="pro-support">
                  Questions or a lost key: <a href="mailto:support@opsroom.live">support@opsroom.live</a>
                </p>
              </div>
              <aside className="pro-cta-card" aria-label="Pro availability">
                <p className="pro-cta-line">{PRO_COMING_SOON}</p>
                <p className="pro-cta-note">{PRO_COMING_SOON_NOTE}</p>
                <Link to="/download" className="btn btn-secondary btn-sm">Get the free app</Link>
              </aside>
            </div>
          </section>
        </div>
      </section>
    </>
  );
}

function Checking() {
  return (
    <section className="page">
      <SEO title="Checking page: OPS ROOM" description="Checking access." path="/pro" noindex />
      <div className="container">
        <p className="muted" role="status">Checking this page…</p>
      </div>
    </section>
  );
}

/* One switch: /api/pro-page.json. Off or missing -> NotFound. */
export default function Pro() {
  const { enabled, loading } = useProPage();
  if (loading) return <Checking />;
  if (!enabled) return <NotFound />;
  return <ProPage />;
}
