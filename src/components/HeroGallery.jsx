import { useId, useRef, useState } from 'react';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './hero-gallery.css';

// Real panels from the current build (same captions as the Screenshots page).
const SHOTS = [
  {
    file: 'flight-deck.png',
    label: 'Status board',
    tab: 'Status board',
    note: 'Live flight state, OFP, position and advisories in one board.',
  },
  {
    file: 'briefing.png',
    label: 'Briefing',
    tab: 'Briefing',
    note: 'Charts, weather pack, route, METAR and TAF, signed.',
  },
  {
    file: 'career.png',
    label: 'Career and finances',
    tab: 'Career',
    note: 'Rank, pay, reputation, contract and type ratings.',
  },
];

export default function HeroGallery() {
  const [active, setActive] = useState(0);
  const tabRefs = useRef([]);
  const baseId = useId();
  const shot = SHOTS[active];
  const tabId = (i) => `${baseId}-tab-${i}`;
  const panelId = `${baseId}-panel`;

  const onKeyDown = (e) => {
    let next = null;
    if (e.key === 'ArrowRight') next = (active + 1) % SHOTS.length;
    else if (e.key === 'ArrowLeft') next = (active - 1 + SHOTS.length) % SHOTS.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = SHOTS.length - 1;
    if (next === null) return;
    e.preventDefault();
    setActive(next);
    tabRefs.current[next]?.focus();
  };

  return (
    <div className="hg">
      <figure
        className="hg-stage"
        id={panelId}
        role="tabpanel"
        aria-labelledby={tabId(active)}
      >
        <img
          key={shot.file}
          className="hg-img"
          src={shotWebp(shot.file, 800)}
          srcSet={shotWebpSet(shot.file)}
          sizes="(max-width: 640px) calc(100vw - 42px), (max-width: 900px) calc(100vw - 74px), (max-width: 1100px) 505px, (max-width: 1280px) 552px, 608px"
          alt={`OPS ROOM ${shot.label} panel`}
          width="2880"
          height="1800"
          loading={active === 0 ? 'eager' : 'lazy'}
          fetchPriority={active === 0 ? 'high' : undefined}
          decoding="async"
        />
      </figure>

      <div className="hg-caption" aria-live="polite">
        <span className="sr-only">{shot.label}</span>
        <span className="hg-note">{shot.note}</span>
      </div>

      <div className="hg-tabs" role="tablist" aria-label="Product screenshots" onKeyDown={onKeyDown}>
        {SHOTS.map((s, i) => (
          <button
            key={s.file}
            ref={(el) => { tabRefs.current[i] = el; }}
            id={tabId(i)}
            type="button"
            role="tab"
            aria-selected={i === active}
            aria-controls={panelId}
            tabIndex={i === active ? 0 : -1}
            className={`hg-tab${i === active ? ' is-active' : ''}`}
            onClick={() => setActive(i)}
          >
            <img
              className="hg-thumb"
              src={shotWebp(s.file, 400)}
              alt=""
              width="2880"
              height="1800"
              loading="lazy"
              decoding="async"
            />
            <span className="hg-tab-label">{s.tab}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
