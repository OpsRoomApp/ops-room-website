import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import NotFound from './NotFound.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import {
  PACK_COUNT,
  PRICE_EUR,
  PRICE_LINE,
  PRICE_TERMS,
  LOGBOOK_LINE,
  EVERY_AIRLINE_LINE,
} from '../data/proOffer.js';
import './pro.css';

/*
 * Hidden Pro page.
 * The route is behind a runtime flag that nginx serves from
 * /opt/opsroom-releases/pro-page.json as /api/pro-page.json.
 * Missing file or {"enabled": false} -> the normal NotFound view.
 * While the flag is on the page still sends noindex, nofollow.
 * The page never renders a Buy button unless /api/stripe/status says checkout is enabled.
 * Price: 24.99 EUR one-time. No launch discount, no timers.
 */

/* Pack shelf. Only claims that are true today.
   Docs: docs/CONTENT_PACKS.md. The count comes from src/data/packs.js
   (owner count, Dec 2026: Announcements folder minus Default). */
const PACKS = [
  {
    name: `${PACK_COUNT} airline announcement packs`,
    detail: 'One pack for each airline in the library. Downloads when your SimBrief airline matches.',
    state: 'Pro',
    locked: true,
  },
  {
    name: 'Airline backgrounds',
    detail: 'Tablet backgrounds for your airline. Pro unlocks the full set.',
    state: 'Pro',
    locked: true,
  },
  {
    name: 'Default announcements',
    detail: 'The bundled cabin PA set. Ships with the free app.',
    state: 'Included free',
    locked: false,
  },
];

const ACTIVATION_STEPS = [
  'Buy Pro. Stripe handles the card payment on its secure checkout page.',
  'Your licence key appears on the thank-you page. We also email it to you.',
  'Open OPS ROOM and go to Licence. Paste the key and press Activate. Pro unlocks at once.',
  'To move Pro to another PC, deactivate the key on the old PC first, then activate it on the new one.',
];

/* The shared logbook line starts with the section heading. Drop that first
   sentence in the body so the page does not say it twice. */
const LOGBOOK_BODY = LOGBOOK_LINE.replace(/^Your logbook follows you\.\s*/i, '');

function LockIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="3" y="7" width="10" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function BuyButton({ status, buyState, buyError, onBuy }) {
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
      <p className="buy-note">
        Secure checkout by Stripe. No account needed.
      </p>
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

  return (
    <>
      <Helmet>
        <title>Pro: OPS ROOM</title>
        <meta name="robots" content="noindex, nofollow" />
        <meta name="description" content="OPS ROOM Pro: optional one-time licence for voices, airline packs, career and cloud logbook. Free stays free." />
      </Helmet>

      <section className="page pro-page">
        <div className="container">

          {/* Hero: pitch on the left, price and the one Buy button on the right */}
          <div className="pro-hero">
            <div className="pro-hero-copy">
              <span className="eyebrow">OPS ROOM Pro</span>
              <h1>Pro adds the voices, the packs and the career.</h1>
              <p className="lead">
                OPS ROOM stays free. Every VATSIM module, dispatch, briefing, the logbook and
                Black Box core stay free, with no account and no server. Pro is an optional
                one-time licence for the extras on top.
              </p>
              <ul className="check-list pro-hero-list">
                <li><strong>Realistic first officer and cabin voices.</strong> The default announcer and local voices stay free.</li>
                <li><strong>{PACK_COUNT} airline announcement packs.</strong> The app fetches the pack for the airline in your SimBrief plan.</li>
                <li><strong>Pilot career.</strong> Real schedules, pay and rank.</li>
                <li><strong>Cloud logbook and live page.</strong> Sync, PDF export, a live flight page and streamer overlays.</li>
              </ul>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price">
              <span className="pro-price-label">One-time licence</span>
              <p className="pro-price-line">{PRICE_LINE}</p>
              <p className="pro-price-terms">{PRICE_TERMS.join(' · ')}</p>
              <BuyButton status={status} buyState={buyState} buyError={buyError} onBuy={handleBuy} />
              <p className="pro-price-after">
                The key appears on the thank-you page and arrives by email right after payment.
              </p>
            </aside>
          </div>

          {/* Hear it: real clips from the airline packs. Copy left, player right. */}
          <section className="pro-block pro-hear" aria-labelledby="hear-title">
            <div className="pro-hear-grid">
              <div className="pro-hear-copy">
                <span className="eyebrow">Hear it</span>
                <h2 id="hear-title">Every airline, its own crew.</h2>
                <p>{EVERY_AIRLINE_LINE}</p>
                <p className="pro-hear-note">Real announcements from the airline packs. Press play.</p>
              </div>
              <div className="pro-hear-player">
                <AnnouncementPlayer />
              </div>
            </div>
          </section>

          {/* Free vs Pro */}
          <section className="pro-block" aria-labelledby="cmp-title">
            <div className="section-head">
              <span className="eyebrow">Free and Pro</span>
              <h2 id="cmp-title">Free and Pro, side by side</h2>
              <p>Free is complete on its own. Pro never takes a free feature away.</p>
            </div>
            <FreeProTable ariaLabel="Free and Pro comparison" />
          </section>

          {/* Logbook follows you. Quiet editorial band: heading left, sentence right. */}
          <section className="pro-block pro-logbook" aria-labelledby="logbook-title">
            <div className="pro-logbook-grid">
              <div className="pro-logbook-lead">
                <span className="eyebrow">Logbook</span>
                <h2 id="logbook-title">Your logbook follows you.</h2>
              </div>
              <p className="pro-logbook-body">{LOGBOOK_BODY}</p>
            </div>
          </section>

          {/* Pack shelf */}
          <section className="pro-block" aria-labelledby="packs-title">
            <div className="section-head">
              <span className="eyebrow">Pack library</span>
              <h2 id="packs-title">Airline packs</h2>
              <p>
                Packs download on their own inside the app. It reads the airline in your SimBrief
                plan and fetches the matching pack.
              </p>
            </div>
            <ul className="shelf">
              {PACKS.map((pack) => (
                <li key={pack.name} className={`shelf-row ${pack.locked ? 'shelf-row--locked' : ''}`}>
                  <span className="shelf-icon" aria-hidden="true">
                    {pack.locked ? <LockIcon /> : <span className="dot" style={{ color: 'var(--green)' }} />}
                  </span>
                  <span className="shelf-text">
                    <strong>{pack.name}</strong>
                    <span>{pack.detail}</span>
                  </span>
                  <span className={`pill ${pack.locked ? 'pill--warn' : 'pill--ok'}`}>{pack.state}</span>
                </li>
              ))}
            </ul>
          </section>

          {/* Activation */}
          <section className="pro-block" aria-labelledby="steps-title">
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
