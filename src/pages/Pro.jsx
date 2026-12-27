import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import NotFound from './NotFound.jsx';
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

const PRICE_EUR = '24.99';
const PRICE_LABEL = '24.99 EUR';

/* Plain, true Free vs Pro rows built from the real tier list
   (app: Security/TierCatalog.cs) and what each side really does. */
const COMPARE = [
  {
    label: 'VATSIM modules: FIDS, Network, Live Map, Datalink, Ground Control, Runway Awareness',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'Dispatch, Briefing, Procedures, Scratchpad, Status, Logbook',
    free: 'Included',
    pro: 'Included',
  },
  {
    label: 'Black Box recording, replay and export',
    free: 'Core: record, list, replay, CSV, GPX, KML, .opsbb',
    pro: 'Included, plus long recordings and extended exports',
  },
  {
    label: 'Announcer voices',
    free: 'Default announcements and local Phonon voices',
    pro: 'Realistic first officer and cabin voices',
  },
  {
    label: 'Airline announcement packs',
    free: 'Default announcements included',
    pro: '77 airline announcement packs. The app fetches the pack for your SimBrief airline.',
  },
  {
    label: 'Pilot career',
    free: 'Not included',
    pro: 'Real schedules, pay and rank',
  },
  {
    label: 'Logbook and live page',
    free: 'Local logbook and PIREPs',
    pro: 'Cloud logbook with PDF export, live flight page and streamer kit',
  },
  {
    label: 'Cabin simulation',
    free: 'Not included',
    pro: 'Full cabin with passenger experience and PA quality',
  },
  {
    label: 'GSX',
    free: 'GSX panel',
    pro: 'One-press GSX automation',
  },
  {
    label: 'Themes and backgrounds',
    free: 'One airline background',
    pro: 'Extra theme and airline packs',
  },
  {
    label: 'Early access and roadmap vote',
    free: 'Not included',
    pro: 'Unfinished features first, and a vote on what comes next',
  },
];

/* Pack shelf. Only names that exist in the repo docs / tier list.
   Docs: docs/CONTENT_PACKS.md. The airline library has 77 announcement packs
   (owner count, Dec 2026: Announcements folder minus Default). */
const PACKS = [
  {
    name: 'BAW announcements',
    detail: 'Speedbird cabin PA pack. Downloads when your SimBrief airline is BAW.',
    state: 'Pro',
    locked: true,
  },
  {
    name: 'Cabin crew voice packs',
    detail: 'Cabin crew voices for the announcement system.',
    state: 'Pro',
    locked: true,
  },
  {
    name: '77 airline announcement packs',
    detail: 'One pack for each airline in the library. Downloads when your SimBrief airline matches.',
    state: 'Pro',
    locked: true,
  },
  {
    name: 'Lufthansa backgrounds',
    detail: 'Airline tablet background images for DLH.',
    state: 'Free',
    locked: false,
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
        Secure checkout by Stripe. Pay once, keep the licence. No subscription, no account.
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
                <li><strong>77 airline announcement packs.</strong> The app fetches the pack for the airline in your SimBrief plan.</li>
                <li><strong>Pilot career.</strong> Real schedules, pay and rank.</li>
                <li><strong>Cloud logbook and live page.</strong> Sync, PDF export, a live flight page and streamer overlays.</li>
              </ul>
            </div>

            <aside className="surface pro-price-card" aria-label="Pro price">
              <span className="pro-price-label">One-time licence</span>
              <div className="pro-price-line">
                <span className="pro-price-value">€{PRICE_EUR}</span>
                <span className="pro-price-unit">EUR</span>
              </div>
              <p className="pro-price-sub">One payment. The licence does not expire.</p>
              <p className="pro-price-small">Up to 6 PCs</p>
              <BuyButton status={status} buyState={buyState} buyError={buyError} onBuy={handleBuy} />
              <p className="pro-price-after">
                The key appears on the thank-you page and arrives by email right after payment.
              </p>
            </aside>
          </div>

          {/* Free vs Pro */}
          <section className="pro-block" aria-labelledby="cmp-title">
            <div className="section-head">
              <h2 id="cmp-title">Free and Pro, side by side</h2>
              <p>Free is complete on its own. Pro never takes a free feature away.</p>
            </div>
            <div className="cmp" role="table" aria-label="Free and Pro comparison">
              <div className="cmp-row cmp-head" role="row">
                <span role="columnheader">Feature</span>
                <span role="columnheader">Free</span>
                <span role="columnheader" className="cmp-pro-col">Pro</span>
              </div>
              {COMPARE.map((row) => (
                <div className="cmp-row" role="row" key={row.label}>
                  <span className="cmp-label" role="cell">{row.label}</span>
                  <span className="cmp-cell" role="cell" data-col="Free">
                    <em className="cmp-col-tag">Free</em>
                    <span className={row.free === 'Not included' ? 'cmp-none' : ''}>{row.free}</span>
                  </span>
                  <span className="cmp-cell cmp-cell--pro" role="cell" data-col="Pro">
                    <em className="cmp-col-tag">Pro</em>
                    <span className={row.pro === 'Not included' ? 'cmp-none' : ''}>{row.pro}</span>
                  </span>
                </div>
              ))}
            </div>
          </section>

          {/* Price anchor with real competitor prices */}
          <section className="pro-block" aria-labelledby="anchor-title">
            <div className="section-head">
              <h2 id="anchor-title">One price for all of it</h2>
              <p>Other sim add-ons sell these extras one at a time.</p>
            </div>
            <div className="anchor">
              <div className="anchor-row">
                <span>Cabin add-on</span>
                <span className="anchor-price">about £26.99</span>
              </div>
              <div className="anchor-row">
                <span>First officer add-on</span>
                <span className="anchor-price">about €34.99</span>
              </div>
              <div className="anchor-row anchor-row--ours">
                <span><strong>OPS ROOM Pro</strong> — 24.99 EUR one-time, for all of it</span>
                <span className="anchor-price"><strong>€{PRICE_EUR}</strong></span>
              </div>
            </div>
            <p className="pro-fineprint">
              Other add-on prices are typical prices at the time of writing and can change. They are
              separate products, sold by other shops. OPS ROOM Pro is one licence from us.
            </p>
          </section>

          {/* Pack shelf */}
          <section className="pro-block" aria-labelledby="packs-title">
            <div className="section-head">
              <h2 id="packs-title">Airline packs</h2>
              <p>
                Packs download on their own inside the app. It reads the airline in your SimBrief
                plan and fetches the matching pack. The library has 77 airline announcement
                packs. Pro packs need a licence.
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
