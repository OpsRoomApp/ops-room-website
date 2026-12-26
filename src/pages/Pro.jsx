import { useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import NotFound from './NotFound.jsx';
import './pro.css';

/*
 * Round 0.46.0: hidden Pro page (draft for the owner).
 * Round 0.51.0: owner set the price: Pro is 14.99 EUR one-time.
 *
 * Nothing links here: no header, footer, sitemap or prerender entry.
 * The route is behind a runtime flag that nginx serves from
 * /opt/opsroom-releases/pro-page.json as /api/pro-page.json.
 * Missing file or {"enabled": false} -> the normal NotFound view.
 * One-step switch: write {"enabled": true} to that file (no rebuild).
 * While the flag is on the page still sends noindex, nofollow.
 */

const FREE_VATSIM = [
  { code: 'FIDS', title: 'VATSIM FIDS', brief: 'Live airport departures and arrivals from the VATSIM network.' },
  { code: 'NET', title: 'Network / Comms', brief: 'VATSIM network status, pilots and controllers.' },
  { code: 'MAP', title: 'Live Map', brief: 'The live VATSIM map.' },
  { code: 'DAT', title: 'Datalink', brief: 'Hoppie ACARS / CPDLC datalink.' },
  { code: 'GND', title: 'Ground Control', brief: 'Ground services, the GSX panel and manuals.' },
  { code: 'RAAS', title: 'Runway Awareness', brief: 'Runway and taxi advisories.' },
];

const FREE_CORE = [
  { code: 'STA', title: 'Status', brief: 'Status board and advisories.' },
  { code: 'DSP', title: 'Dispatch', brief: 'Dispatch documents and OFP tools.' },
  { code: 'BRF', title: 'Briefing', brief: 'Weather, NOTAMs and SimBrief briefing.' },
  { code: 'PRC', title: 'Procedures', brief: 'Checklists and procedures.' },
  { code: 'SP', title: 'Scratchpad', brief: 'Scratchpad pages and strokes.' },
  { code: 'LOG', title: 'Logbook', brief: 'Flight logbook and PIREPs.' },
  { code: 'BBX', title: 'Black Box core', brief: 'Record, list, replay and export (CSV, GPX, KML, .opsbb).' },
  { code: 'SET', title: 'Settings', brief: 'App settings and audio devices.' },
  { code: 'ANL', title: 'Local announcer', brief: 'Local Phonon announcer voices.' },
  { code: 'BG', title: 'Airline background', brief: 'One airline background wallpaper.' },
];

const PRO_DRAFT = [
  { code: 'FO', title: 'Pro first officer voice', brief: 'A voice first officer: keyword commands, checklists and callouts.' },
  { code: 'STR', title: 'Streamer kit', brief: 'OBS overlays and a shareable live flight page.' },
  { code: 'CLOUD', title: 'Cloud pilot logbook', brief: 'Cloud pilot logbook with career stats and PDF export.' },
  { code: 'CAB', title: 'Cabin simulation', brief: 'The full cabin simulation with passenger experience.' },
  { code: 'GSX', title: 'GSX automation', brief: 'The one-press GSX flow, from the LSK panel.' },
  { code: 'VOX', title: 'Cloud neural voices and cabin crew packs', brief: 'Cloud neural voices and cabin crew voice packs. The local Phonon voices stay free.' },
  { code: 'THM', title: 'Theme and airline packs', brief: 'Extra theme and airline packs for the tablet.' },
  { code: 'EA', title: 'Early access', brief: 'Unfinished features first.' },
  { code: 'SEAT', title: 'Two seats', brief: 'The same licence on a second PC.' },
  { code: 'VOTE', title: 'Roadmap vote', brief: 'A say on what gets built next.' },
];

function FeatureList({ items }) {
  return (
    <ul className="pro-list">
      {items.map((it) => (
        <li key={it.code} className="pro-item">
          <span className="pro-code" aria-hidden="true">{it.code}</span>
          <span className="pro-item-text">
            <b>{it.title}</b>
            <span>{it.brief}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function ProPage() {
  return (
    <>
      <Helmet>
        <title>Pro (draft): OPS ROOM</title>
        <meta name="robots" content="noindex, nofollow" />
        <meta name="description" content="Draft Pro page for owner review. Not linked from the site and not indexed." />
      </Helmet>

      <section className="section pro-page">
        <div className="container">
          <div className="pro-draftbar" role="note">
            <span className="tag pro-tag-draft"><span className="tag-dot tag-dot--amber" /> DRAFT · NOT PUBLISHED</span>
            <span className="pro-draftbar-text">This page is not linked from the site, not in the sitemap and asks search engines not to index it. There is no checkout here.</span>
          </div>

          <div className="section-head">
            <span className="section-eyebrow">/ FREE AND PRO · DRAFT</span>
            <h1 className="section-title">Free stays free. Pro is 14.99 EUR one-time.</h1>
            <p className="section-subtitle">
              OPS ROOM is a free cockpit ops suite for MSFS 2020 and 2024. Everything it does today stays
              free, with no account and no server. Pro is an optional one-time licence for a short list
              of extras: 14.99 EUR, paid once.
            </p>
          </div>

          <div className="callout pro-callout">
            <strong>Short version.</strong> Every VATSIM feature stays free, forever. The free app never
            asks for a licence and never shows a nag screen. Pro is an optional one-time licence for
            extras, not a replacement for the free app.
          </div>

          <div className="pro-columns">
            <article className="panel pro-col pro-col-free">
              <div className="panel-head">
                <span className="panel-title">FREE · STAYS FREE</span>
                <span className="tag"><span className="tag-dot" /> NO LICENCE · NO SERVER</span>
              </div>
              <div className="panel-body">
                <h3 className="pro-col-head">Every VATSIM module is free, forever</h3>
                <p className="pro-col-lead">
                  Not one VATSIM feature moves to Pro. The tier list in the app refuses to start if a
                  VATSIM feature is ever put in Pro.
                </p>
                <FeatureList items={FREE_VATSIM} />
                <h3 className="pro-col-head pro-col-head-gap">And the rest of the free tier</h3>
                <FeatureList items={FREE_CORE} />
                <p className="pro-col-note">
                  Free works offline: no account, no licence key, no server. The local Phonon announcer
                  voices and one airline background are included.
                </p>
              </div>
            </article>

            <article className="panel pro-col pro-col-pro">
              <div className="panel-head">
                <span className="panel-title">PRO · OPTIONAL ONE-TIME LICENCE</span>
                <span className="tag"><span className="tag-dot" /> 14.99 EUR · ONE-TIME</span>
              </div>
              <div className="panel-body">
                <h3 className="pro-col-head">What Pro adds</h3>
                <p className="pro-col-lead">
                  These are the planned Pro items. The owner still decides the final list.
                </p>
                <FeatureList items={PRO_DRAFT} />
                <p className="pro-col-note">
                  The free app stays complete on its own. Pro adds extras on top; it does not take
                  anything away from the free tier.
                </p>
              </div>
            </article>
          </div>

          <div className="panel pro-price">
            <div className="panel-head">
              <span className="panel-title">PRICE</span>
              <span className="tag"><span className="tag-dot" /> ONE-TIME</span>
            </div>
            <div className="panel-body pro-price-body">
              <div className="pro-price-slot" aria-label="Pro price: 14.99 EUR one-time">
                <span className="pro-price-label">PRO LICENCE · ONE-TIME</span>
                <span className="pro-price-value">&euro;14.99</span>
                <span className="pro-price-text">14.99 EUR, one-time payment. Pay once, keep the licence. No subscription.</span>
              </div>
              <ul className="pro-notes">
                <li><b>Price:</b> 14.99 EUR one-time per licence.</li>
                <li><b>Still draft:</b> the final Pro feature list and the terms are not final.</li>
                <li><b>Not here yet:</b> no checkout, no payment and no account sign-up on this page.</li>
                <li><b>Not invented:</b> no testimonials, no countdown, no launch date and no user numbers on this page.</li>
              </ul>
            </div>
          </div>

          <p className="pro-foot">
            Draft page for owner review. Pro is 14.99 EUR one-time. When the page is approved it can be
            switched on and linked from the site. Until then it stays unlinked and asks search engines
            not to index it.
          </p>
        </div>
      </section>
    </>
  );
}

function Checking() {
  return (
    <section className="section" style={{ minHeight: '40vh', display: 'flex', alignItems: 'center' }}>
      <div className="container">
        <span className="section-eyebrow">/ CHECKING ROUTE</span>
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
