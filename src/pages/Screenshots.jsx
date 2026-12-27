import { useEffect, useRef, useState } from 'react';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './secondary-a.css';

const SHOTS = [
  { file: 'flight-deck.png',   label: 'Status board',           note: 'Live flight state, OFP, position and advisories in one board.' },
  { file: 'efb-home.png',      label: 'EFB home',               note: 'Every module in one launcher, built for the MSFS 2024 EFB and the desktop.' },
  { file: 'briefing.png',      label: 'Briefing',               note: 'Route, weather, NOTAMs and the SimBrief OFP in one signed view.' },
  { file: 'dispatch.png',      label: 'Dispatch',               note: 'SimBrief route search and suggested flights for your aircraft.' },
  { file: 'live-map.png',      label: 'Live map',               note: 'VATSIM traffic, your route and ground taxi guidance on one map.' },
  { file: 'black-box.png',     label: 'Black Box',              note: 'Flight recorder controls and recorded flight graphs for replay and export.' },
  { file: 'career.png',        label: 'Career and finances',    note: 'Rank, pay, reputation, contract and type ratings.' },
  { file: 'logbook.png',       label: 'Logbook',                note: 'Flights, landing rate, career totals and current flight progress.' },
  { file: 'voice-setup.png',   label: 'Announcer',              note: 'Cabin announcements, automation and volume controls.' },
  { file: 'cabin-sim.png',     label: 'Cabin simulation',       note: 'Cabin stage, seats and passenger plan for the flight.' },
  { file: 'packs.png',         label: 'Theme and airline packs', note: 'Theme and airline packs for the tablet.' },
  { file: 'performance.png',   label: 'Performance',            note: 'Takeoff and landing calculator with live weather.' },
  { file: 'audio-settings.png', label: 'Audio settings',        note: 'Audio devices, voice output and cabin sound levels.' },
];

export default function Screenshots() {
  const [active, setActive] = useState(null);
  const closeRef = useRef(null);

  useEffect(() => {
    if (!active) return undefined;
    const trigger = document.activeElement;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeRef.current?.focus();
    const onKey = (e) => { if (e.key === 'Escape') setActive(null); };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = prevOverflow;
      if (trigger && typeof trigger.focus === 'function') trigger.focus();
    };
  }, [active]);

  const [featured, ...rest] = SHOTS;

  return (
    <>
      <SEO
        title={PAGE_TITLES.screenshots}
        description="Real OPS ROOM screenshots from the current build: status board, EFB home, Briefing, Dispatch, Live map, Black Box, Career, Logbook, Announcer, Cabin simulation, packs and performance."
        path="/screenshots"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Screenshots</span>
            <h1>Inside OPS ROOM.</h1>
            <p className="lead">
              Real captures from the current build. Callsigns, routes and numbers come from
              sample SimBrief, VATSIM and flight data. Click any image to open it at full size.
            </p>
          </div>

          <figure className="shot-feature">
            <button type="button" className="shot-open" onClick={() => setActive(featured)} aria-label={`Open ${featured.label} at full size`}>
              <img src={`/screenshots/${featured.file}`} alt={`OPS ROOM ${featured.label}`} />
            </button>
            <figcaption>
              <span className="shot-label">{featured.label}</span>
              <span className="shot-note">{featured.note}</span>
            </figcaption>
          </figure>

          <div className="shot-grid">
            {rest.map((s) => (
              <figure key={s.file} className="shot-item">
                <button type="button" className="shot-open" onClick={() => setActive(s)} aria-label={`Open ${s.label} at full size`}>
                  <img src={`/screenshots/${s.file}`} alt={`OPS ROOM ${s.label}`} loading="lazy" />
                </button>
                <figcaption>
                  <span className="shot-label">{s.label}</span>
                  <span className="shot-note">{s.note}</span>
                </figcaption>
              </figure>
            ))}
          </div>
        </div>
      </section>

      {active && (
        <div
          className="shot-lightbox"
          role="dialog"
          aria-modal="true"
          aria-label={`${active.label} full size`}
          onClick={() => setActive(null)}
        >
          <button ref={closeRef} type="button" className="shot-close" onClick={() => setActive(null)} aria-label="Close image">Close</button>
          <figure className="shot-lightbox-inner" onClick={(e) => e.stopPropagation()}>
            <img src={`/screenshots/${active.file}`} alt={`OPS ROOM ${active.label}`} />
            <figcaption>
              <span className="shot-label">{active.label}</span>
              <span className="shot-note">{active.note}</span>
              <a href={`/screenshots/${active.file}`} target="_blank" rel="noreferrer" className="shot-raw">Open full-resolution PNG</a>
            </figcaption>
          </figure>
        </div>
      )}
    </>
  );
}
