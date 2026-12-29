import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router-dom';
import {
  PRICE_EUR,
  PRICE_TERMS,
  PRICE_SMALL,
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
 * Public Pro preview page.
 * Pro is coming soon. The page renders a Buy button ONLY when
 * /api/stripe/status says checkout is enabled. While sales are closed it
 * shows a plain "coming soon" state and never calls checkout.
 * Price: EUR 24.99 including VAT, one-time, not a subscription, up to 6 PCs.
 * Every Pro item has its real 0.98.0 app screen.
 */

const ACTIVATION_STEPS = [
  'When Pro opens, press Buy Pro. Stripe handles the card payment on its secure checkout page.',
  'Your licence key appears on the thank-you page and arrives by email.',
  'Open OPS ROOM, open Licence & Pro, paste the key and press ACTIVATE.',
  'To move Pro to a new PC, press DEACTIVATE THIS PC on the old PC first, then activate the key on the new one.',
];

function BuyButton({ status, buyState, buyError, onBuy, compact = false }) {
  if (!status.loaded) {
    return <p className="pro-state-note" role="status">Checking sales status…</p>;
  }
  if (!status.enabled) {
    return (
      <div className="pro-state" role="status">
        <span className="pro-state-badge"><span className="dot" aria-hidden="true" /> Coming soon</span>
        <p className="pro-state-line">Pro is coming soon.</p>
        <p className="pro-state-note">Checkout is not open yet. Nothing is charged.</p>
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
      {!compact && <p className="buy-note">Secure checkout by Stripe. No account needed.</p>}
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
      setBuyError('Checkout is not open yet.');
    } catch {
      setBuyError('Checkout is not open yet.');
    }
    setBuyState('idle');
  };

  const buyProps = { status, buyState, buyError, onBuy: handleBuy };

  return (
    <>
      <Helmet>
        <title>OPS ROOM Pro: Coming soon</title>
        <meta name="description" content="OPS ROOM Pro is coming soon. €24.99 including VAT, one-time, up to 6 PCs. First officer crew, cabin service, career ranks, fleet hangar, taxi guidance, diversion report, GSX automation, 140 airline packs, cloud logbook and streamer kit. VATSIM features stay free forever." />
      </Helmet>

      <section className="page pro-page">
        <div className="container">

          {/* Hero: what Pro adds, the single Pro list, price and sales state */}
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <span className="pill pill--acc pro-hero-pill"><span className="dot" aria-hidden="true" /> Pro preview · coming soon</span>
              <h1>OPS ROOM Pro.</h1>
              <p className="lead">
                The optional one-time licence for OPS ROOM. It adds the crew, the cabin, the career,
                the airline packs and the pilot tools on top of the free app.
              </p>
              <ul className="pro-leads">
                {PRO_LEADS.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price and availability">
              <span className="pro-price-label">One-time licence</span>
              <p className="pro-price"><span className="pro-price-cur">€</span>{PRICE_EUR}</p>
              <p className="pro-price-terms">{PRICE_TERMS}</p>
              <p className="pro-price-small">{PRICE_SMALL}</p>
              <div className="pro-price-rule" aria-hidden="true" />
              <BuyButton {...buyProps} />
              <p className="pro-price-after">
                When Pro opens, the key appears on the thank-you page and arrives by email.
              </p>
            </aside>
          </div>

          {/* Every Pro item with its real screen */}
          <section className="pro-block" aria-labelledby="pro-items-title">
            <div className="section-head">
              <h2 id="pro-items-title">Everything in Pro.</h2>
            </div>
            <div className="pro-items">
              {PRO_ITEMS.map((item) => (
                <article key={item.id} className="pro-item" id={item.id}>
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

          {/* Free stays free: what the free app still has */}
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

          {/* Activation: four steps */}
          <section className="pro-block pro-activate" aria-labelledby="steps-title">
            <div className="pro-activate-grid">
              <div>
                <div className="section-head">
                  <h2 id="steps-title">How activation will work</h2>
                </div>
                <ol className="steps pro-steps">
                  {ACTIVATION_STEPS.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ol>
                <p className="pro-support">
                  Questions or a lost key: <a href="mailto:support@opsroom.live">support@opsroom.live</a>
                </p>
              </div>
              <aside className="pro-cta-card" aria-label="Pro availability">
                <p className="pro-cta-line">{PRO_COMING_SOON}</p>
                <p className="pro-cta-note">{PRO_COMING_SOON_NOTE} There is nothing to buy today.</p>
                <Link to="/download" className="btn btn-secondary btn-sm">Get the free app</Link>
              </aside>
            </div>
          </section>
        </div>
      </section>
    </>
  );
}

// Public Pro preview: the page renders for everyone. Sales state comes from
// /api/stripe/status, which stays disabled until checkout is opened.
export default function Pro() {
  return <ProPage />;
}
