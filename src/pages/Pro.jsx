import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router-dom';
import NotFound from './NotFound.jsx';
import {
  PRICE_EUR,
  PRICE_LINE,
  PRICE_TERMS,
  LOGBOOK_LINE,
  EVERY_AIRLINE_LINE,
} from '../data/proOffer.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './pro.css';

/*
 * Hidden Pro page.
 * The route is behind a runtime flag that nginx serves from
 * /opt/opsroom-releases/pro-page.json as /api/pro-page.json.
 * Missing file or {"enabled": false} -> the normal NotFound view.
 * While the flag is on the page still sends noindex, nofollow.
 * The page never renders a Buy button unless /api/stripe/status says checkout is enabled.
 * Price: 24.99 EUR one-time. No launch discount, no timers.
 *
 * Round 0.69.0: walkthrough page. Four chapters (voices, packs, career,
 * cloud logbook), one short free band, activation and a second Buy button.
 * The audio player lives on /packs and the Free vs Pro table lives on Home.
 */

const CHAPTERS = [
  {
    id: 'voices',
    num: '01',
    label: 'Voices',
    title: 'Realistic first officer and cabin voices.',
    body: [
      'First officer and cabin crew voices for the Announcer and cabin calls.',
      'The bundled default announcer and local voices stay free.',
    ],
    shot: 'voice-setup.png',
    alt: 'OPS ROOM Announcer and audio settings',
    caption: 'Announcer settings. Real OPS ROOM screen.',
  },
  {
    id: 'packs',
    num: '02',
    label: 'Airline packs',
    title: 'Every airline, its own crew.',
    body: [
      EVERY_AIRLINE_LINE,
      'Packs download on their own when the airline in your SimBrief plan matches, and update without a new installer.',
    ],
    link: { to: '/airline-packs', label: 'Hear four real clips' },
    shot: 'packs.png',
    alt: 'OPS ROOM theme and airline packs screen',
    caption: 'Theme and airline packs. Real OPS ROOM screen.',
  },
  {
    id: 'career',
    num: '03',
    label: 'Career',
    title: 'A career, not just a log.',
    body: [
      'Real schedules, pay and rank. Rank, pay, reputation, contract and type ratings grow flight by flight.',
    ],
    shot: 'career.png',
    alt: 'OPS ROOM career and finances screen',
    caption: 'Career and finances. Real OPS ROOM screen.',
  },
  {
    id: 'logbook',
    num: '04',
    label: 'Cloud logbook',
    title: 'Every hour, rank and flight on every PC.',
    body: [LOGBOOK_LINE],
    shot: 'logbook.png',
    alt: 'OPS ROOM logbook screen',
    caption: 'Logbook. Real OPS ROOM screen.',
  },
];

const ACTIVATION_STEPS = [
  'Buy Pro. Stripe handles the card payment on its secure checkout page.',
  'Your licence key appears on the thank-you page. We also email it to you.',
  'Open OPS ROOM and go to Licence. Paste the key and press Activate. Pro unlocks at once.',
  'To move Pro to another PC, deactivate the key on the old PC first, then activate it on the new one.',
];

function BuyButton({ status, buyState, buyError, onBuy, compact = false }) {
  const disabled = buyState === 'opening' || !status.enabled;
  return (
    <div className="buy-block">
      <button
        type="button"
        className="btn btn-primary buy-btn"
        onClick={onBuy}
        disabled={disabled}
        aria-busy={buyState === 'opening'}
      >
        {buyState === 'opening' ? 'Opening secure checkout…' : `Buy Pro: ${PRICE_EUR} EUR`}
      </button>
      {status.loaded && !status.enabled && (
        <p className="buy-note">Checkout is not open yet.</p>
      )}
      {buyError && <p className="buy-note buy-note--error" role="status">{buyError}</p>}
      {!compact && (
        <p className="buy-note">
          Secure checkout by Stripe. No account needed.
        </p>
      )}
    </div>
  );
}

function ProPage() {
  const [status, setStatus] = useState({ loaded: false, enabled: false });
  const [buyState, setBuyState] = useState('idle'); // idle | opening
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
    return () => {
      alive = false;
    };
  }, []);

  const handleBuy = async () => {
    if (buyState === 'opening') return;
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
      setBuyError('Checkout is not open yet. Try again in a moment.');
    } catch {
      setBuyError('Checkout is not open yet. Try again in a moment.');
    }
    setBuyState('idle');
  };

  const buyProps = { status, buyState, buyError, onBuy: handleBuy };

  return (
    <>
      <Helmet>
        <title>Pro: OPS ROOM</title>
        <meta name="robots" content="noindex, nofollow" />
        <meta name="description" content="OPS ROOM Pro: optional one-time licence for voices, airline packs, career and cloud logbook. Free stays free." />
      </Helmet>

      <section className="page pro-page">
        <div className="container">

          {/* Hero: short promise on the left, price and the one Buy button on the right */}
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <span className="eyebrow">OPS ROOM Pro</span>
              <h1>Pro adds the voices, the packs and the career.</h1>
              <p className="lead">
                OPS ROOM stays free. Pro is an optional one-time licence for the extras on top.
              </p>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price">
              <span className="pro-price-label">One-time licence</span>
              <p className="pro-price-line">{PRICE_LINE}</p>
              <p className="pro-price-terms">{PRICE_TERMS.join(' · ')}</p>
              <BuyButton {...buyProps} />
              <p className="pro-price-after">
                The key appears on the thank-you page and arrives by email right after payment.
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
                    <span className="eyebrow">{ch.label}</span>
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
                    width="2880"
                    height="1800"
                    loading="lazy"
                    decoding="async"
                  />
                  <figcaption>{ch.caption}</figcaption>
                </figure>
              </div>
            </section>
          ))}

          {/* Free stays free: one line, then a pointer to the Home table */}
          <section className="pro-block pro-free" aria-labelledby="free-title">
            <div className="pro-free-grid">
              <div>
                <span className="eyebrow">Free stays free</span>
                <h2 id="free-title">The free app is not a trial.</h2>
              </div>
              <div className="pro-free-body">
                <p>
                  Every VATSIM module, dispatch, briefing, Black Box and the EFB home stay free.
                  Pro never takes a free feature away.
                </p>
                <a href="/#free-pro" className="text-link">Compare Free and Pro</a>
              </div>
            </div>
          </section>

          {/* Activation: four steps, then a compact second Buy button */}
          <section className="pro-block pro-activate" aria-labelledby="steps-title">
            <div className="pro-activate-grid">
              <div>
                <div className="section-head">
                  <span className="eyebrow">Activation</span>
                  <h2 id="steps-title">How activation works</h2>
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
              <aside className="pro-cta-card" aria-label="Get Pro">
                <p className="pro-cta-line">Add Pro to this PC.</p>
                <BuyButton {...buyProps} compact />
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
      <div className="container">
        <p className="muted">Checking this page…</p>
      </div>
    </section>
  );
}

export default function Pro() {
  const [state, setState] = useState('checking');

  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (alive) setState(data && data.enabled === true ? 'on' : 'off');
      })
      .catch(() => {
        if (alive) setState('off');
      });
    return () => {
      alive = false;
    };
  }, []);

  if (state === 'on') return <ProPage />;
  if (state === 'off') return <NotFound />;
  return <Checking />;
}
