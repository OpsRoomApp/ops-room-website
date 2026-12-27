import { useEffect, useRef, useState } from 'react';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet, shotRaw } from '../config/shots.js';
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

function Chevron({ dir }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" focusable="false">
      <path
        d={dir === 'prev' ? 'M10 3.5 5.5 8l4.5 4.5' : 'M6 3.5 10.5 8 6 12.5'}
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const FOCUSABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

export default function Screenshots() {
  // Index into SHOTS while the lightbox is open, null when closed.
  const [activeIndex, setActiveIndex] = useState(null);
  const isOpen = activeIndex !== null;
  const active = isOpen ? SHOTS[activeIndex] : null;
  const closeRef = useRef(null);
  const dialogRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const trigger = document.activeElement;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeRef.current?.focus();

    const step = (delta) => {
      setActiveIndex((i) => (i === null ? i : (i + delta + SHOTS.length) % SHOTS.length));
    };

    const onKey = (e) => {
      if (e.key === 'Escape') {
        setActiveIndex(null);
        return;
      }
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        step(-1);
        return;
      }
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        step(1);
        return;
      }
      if (e.key === 'Tab') {
        const dialog = dialogRef.current;
        if (!dialog) return;
        const items = Array.from(dialog.querySelectorAll(FOCUSABLE)).filter(
          (el) => !el.hasAttribute('disabled') && el.getClientRects().length > 0
        );
        if (items.length === 0) return;
        const first = items[0];
        const last = items[items.length - 1];
        const current = document.activeElement;
        if (e.shiftKey) {
          if (current === first || !dialog.contains(current)) {
            e.preventDefault();
            last.focus();
          }
        } else if (current === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = prevOverflow;
      if (trigger && typeof trigger.focus === 'function') trigger.focus();
    };
  }, [isOpen]);

  const [featured, ...rest] = SHOTS;

  const openAt = (index) => setActiveIndex(index);
  const step = (delta) => {
    setActiveIndex((i) => (i === null ? i : (i + delta + SHOTS.length) % SHOTS.length));
  };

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
            <button type="button" className="shot-open" onClick={() => openAt(0)} aria-label={`Open ${featured.label} at full size`}>
              <img
                src={shotWebp(featured.file, 800)}
                srcSet={shotWebpSet(featured.file)}
                sizes="(max-width: 640px) calc(100vw - 42px), (max-width: 900px) calc(100vw - 74px), (max-width: 1100px) calc(100vw - 82px), 1120px"
                alt={`OPS ROOM ${featured.label}`}
              />
            </button>
            <figcaption>
              <span className="shot-label">{featured.label}</span>
              <span className="shot-note">{featured.note}</span>
            </figcaption>
          </figure>

          <div className="shot-grid">
            {rest.map((s, i) => (
              <figure key={s.file} className="shot-item">
                <button type="button" className="shot-open" onClick={() => openAt(i + 1)} aria-label={`Open ${s.label} at full size`}>
                  <img
                    src={shotWebp(s.file, 800)}
                    srcSet={shotWebpSet(s.file)}
                    sizes="(max-width: 640px) calc(100vw - 42px), (max-width: 900px) calc(100vw - 74px), (max-width: 1100px) calc(100vw - 84px), 546px"
                    alt={`OPS ROOM ${s.label}`}
                    loading="lazy"
                  />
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

      {isOpen && (
        <div
          ref={dialogRef}
          className="shot-lightbox"
          role="dialog"
          aria-modal="true"
          aria-label={`${active.label} full size`}
          onClick={() => setActiveIndex(null)}
        >
          <button ref={closeRef} type="button" className="shot-close" onClick={() => setActiveIndex(null)} aria-label="Close image">Close</button>
          <figure className="shot-lightbox-inner" onClick={(e) => e.stopPropagation()}>
            <img
              key={active.file}
              src={shotWebp(active.file, 1600)}
              srcSet={shotWebpSet(active.file, [800, 1600])}
              sizes="(max-width: 640px) calc(100vw - 34px), (max-width: 1400px) 93vw, 1278px"
              alt={`OPS ROOM ${active.label}`}
            />
            <figcaption>
              <span className="shot-lightbox-text">
                <span className="shot-label">{active.label}</span>
                <span className="shot-note">{active.note}</span>
              </span>
              <span className="shot-lightbox-ctrl">
                <button type="button" className="shot-nav" onClick={() => step(-1)} aria-label="Previous screenshot" title="Previous screenshot">
                  <Chevron dir="prev" />
                </button>
                <span className="shot-counter" aria-live="polite" aria-atomic="true">
                  {activeIndex + 1} / {SHOTS.length}
                </span>
                <button type="button" className="shot-nav" onClick={() => step(1)} aria-label="Next screenshot" title="Next screenshot">
                  <Chevron dir="next" />
                </button>
                <a href={shotRaw(active.file)} target="_blank" rel="noreferrer" className="shot-raw">Open full-resolution PNG</a>
              </span>
            </figcaption>
          </figure>
        </div>
      )}
    </>
  );
}
