import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router-dom';
import {
  PRICE_EUR,
  PRICE_LINE,
  PRICE_TERMS,
  VATSIM_LINE,
  PRO_LEADS,
  FREE_PACKS_LINE,
  PACKS_LOOK_LINE,
} from '../data/proOffer.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './pro.css';

/*
 * Public Pro preview page.
 * The route is behind a runtime flag that nginx serves from
 * /opt/opsroom-releases/pro-page.json as /api/pro-page.json.
 * Missing file or {"enabled": false} -> the normal NotFound view.
 * Pro is coming soon. The page renders a Buy button ONLY when
 * /api/stripe/status says checkout is enabled. While sales are closed it
 * shows a plain "coming soon" state and never calls checkout.
 * Price: EUR 24.99 including VAT, one-time, not a subscription, up to 6 PCs.
 */

const CHAPTERS = [
  {
    id: 'voices',
    num: '01',
    label: 'Voices',
    title: 'First officer and cabin crew voices.',
    body: ['Four first officer characters, each with a voice, a persona and a callout style. Mute with Hush, or pick a favourite per airline.'],
    shot: 'crew-096.png',
    alt: 'OPS ROOM crew roster with first officer characters',
    caption: 'Crew roster. Real OPS ROOM 0.96 screen.',
    w: 1600,
    h: 1000,
  },
  {
    id: 'packs',
    num: '02',
    label: 'Airline packs',
    title: '6 free packs. 140 more with Pro.',
    body: [FREE_PACKS_LINE, PACKS_LOOK_LINE],
    link: { to: '/airline-packs', label: 'Hear four real clips' },
    shot: 'cabin-sim.png',
    alt: 'OPS ROOM cabin simulation screen',
    caption: 'Cabin simulation. Real OPS ROOM screen.',
    w: 2880,
    h: 1800,
  },
  {
    id: 'career',
    num: '03',
    label: 'Career',
    title: 'Pilot career.',
    body: ['Start as Cadet First Officer. Move up to First Officer, then Captain. Pro adds extra career profiles and the full rank ladder.'],
    shot: 'career-096.png',
    alt: 'OPS ROOM career and finances screen',
    caption: 'Career and finances. Real OPS ROOM 0.96 screen.',
    w: 1600,
    h: 1000,
  },
  {
    id: 'logbook',
    num: '04',
    label: 'Cloud logbook',
    title: 'Cloud logbook and streamer kit.',
    body: ['Your logbook follows you to every PC. The streamer kit adds live flight pages and overlays for your stream.'],
    shot: 'logbook.png',
    alt: 'OPS ROOM logbook screen',
    caption: 'Logbook. Real OPS ROOM screen.',
    w: 2880,
    h: 1800,
  },
];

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
        <meta name="description" content="OPS ROOM Pro is coming soon. €24.99 including VAT, one-time, up to 6 PCs. First officer and cabin crew voices, per-airline packs, pilot career and profiles, cabin service, fleet, taxi, diversion and GSX automation, cloud logbook and streamer kit. VATSIM features stay free forever." />
      </Helmet>

      <section className="page pro-page">
        <div className="container">

          {/* Hero: what Pro adds, the single Pro list, price and sales state */}
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <span className="pill pill--acc pro-hero-pill"><span className="dot" aria-hidden="true" /> Pro preview · coming soon</span>
              <h1>OPS ROOM Pro.</h1>
              <p className="lead">
                The optional one-time licence for OPS ROOM. Adds the voices, the packs, the career and profile tools, the cloud logbook and the streamer kit.
              </p>
              <ul className="pro-leads">
                {PRO_LEADS.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price and availability">
              <span className="pro-price-label">One-time licence</span>
              <p className="pro-price"><span className="pro-price-cur">€</span>{PRICE_EUR}</p>
              <p className="pro-price-terms">{PRICE_TERMS}</p>
              <div className="pro-price-rule" aria-hidden="true" />
              <BuyButton {...buyProps} />
              <p className="pro-price-after">
                When Pro opens, the key appears on the thank-you page and arrives by email.
              </p>
            </aside>
          </div>

          {/* Walkthrough: four chapters, real screen on the right of every row */}
          {CHAPTERS.map((ch) => (
            <section key={ch.id} className="pro-block pro-chapter" aria-labelledby={`ch-${ch.id}`}>
              <div className="pro-chapter-grid">
                <div className="pro-chapter-copy">
                  <div className="pro-chapter-meta">
                    <span className="pro-chapter-num" aria-hidden="true">{ch.num}</span>
                    <span className="pro-chapter-label">{ch.label}</span>
                  </div>
                  <h2 id={`ch-${ch.id}`}>{ch.title}</h2>
                  {ch.body.map((line) => <p key={line}>{line}</p>)}
                  {ch.link && (
                    <Link to={ch.link.to} className="text-link pro-chapter-link">{ch.link.label}</Link>
                  )}
                </div>
                <figure className="pro-shot">
                  <img
                    src={shotWebp(ch.shot, 800)}
                    srcSet={shotWebpSet(ch.shot)}
                    sizes="(max-width: 900px) calc(100vw - 42px), 560px"
                    alt={ch.alt}
                    width={ch.w}
                    height={ch.h}
                    loading="lazy"
                    decoding="async"
                  />
                  <figcaption>{ch.caption}</figcaption>
                </figure>
              </div>
            </section>
          ))}

          {/* Free stays free: one plain line */}
          <section className="pro-block pro-free" aria-labelledby="free-title">
            <div className="pro-free-grid">
              <div>
                <h2 id="free-title">{VATSIM_LINE}</h2>
              </div>
              <div className="pro-free-body">
                <p>The free app is not a trial. Pro is optional.</p>
                <Link to="/download" className="text-link">Download the free app</Link>
              </div>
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
                <p className="pro-cta-line">Pro is coming soon.</p>
                <p className="pro-cta-note">There is nothing to buy today. Checkout and activation are not open yet.</p>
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
