import { useEffect, useRef, useState } from 'react';
import { createAppCabin } from './cabinDeck/appCabin.js';
import {
  SITE_CABIN_TYPES,
  SITE_CYCLE_SECONDS,
  SITE_PHASE_START,
  buildSiteGeometry,
  buildSiteMotion,
} from './cabinDeck/siteCabinFeed.js';

/*
 * Home cabin deck. The deck itself is the app's cabin module
 * (cabinDeck/appCabin.js, ported from app static/cabin.js). This component is
 * only the site wrapper: panel size, theme colours, the A320/B777 switch, the
 * legend and the live phase label. Site options: fitDeck sizes the stage to the
 * deck plus its inner margin, dimAirframe dims hull, wings, tailplane and pods
 * so the seat plan and class bands stay the brightest layer.
 */

const DECK_INFO = {
  A320: { rows: 30, seats: 180 },
  B777: { rows: 42, seats: 420 },
};
const FEED_MS = 450;
const THEME = { crewCloth: '#223449', crewBar: '#9cc9f9' };

export default function HomeCabinDeck() {
  const [type, setType] = useState('A320');
  const [phaseLabel, setPhaseLabel] = useState('Boarding');
  const stageRef = useRef(null);
  const canvasRef = useRef(null);
  const cabinRef = useRef(null);
  const info = DECK_INFO[type] || DECK_INFO.A320;

  useEffect(() => {
    const canvas = canvasRef.current;
    const host = stageRef.current;
    if (!canvas || !host) return undefined;
    const geometry = buildSiteGeometry(type);
    const cabin = createAppCabin({
      canvas,
      host,
      classBands: true,
      dimAirframe: true,
      fitDeck: true,
      theme: THEME,
      onPhase: (label) => { if (label && label !== 'empty') setPhaseLabel(label); },
    });
    cabinRef.current = cabin;
    cabin.resetGeometry(geometry);

    const reduced = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    if (reduced) {
      cabin.setMotion(buildSiteMotion(type, geometry, SITE_PHASE_START.cruise + 1));
      return () => { cabin.destroy(); cabinRef.current = null; };
    }

    let raf = 0;
    let lastFeed = -1e9;
    let visible = true;
    let io = null;
    let prevT = 0;
    const start = performance.now();
    if (typeof IntersectionObserver !== 'undefined') {
      io = new IntersectionObserver((entries) => {
        entries.forEach((e) => { if (e.target === host) visible = e.isIntersecting; });
      }, { threshold: 0.05 });
      io.observe(host);
    }
    cabin.setMotion(buildSiteMotion(type, geometry, 0));
    const tick = () => {
      raf = requestAnimationFrame(tick);
      if (!visible || document.hidden) return;
      const now = performance.now();
      if (now - lastFeed < FEED_MS) return;
      lastFeed = now;
      const t = ((now - start) / 1000) % SITE_CYCLE_SECONDS;
      if (t < prevT) cabin.resetGeometry(geometry);
      prevT = t;
      cabin.setMotion(buildSiteMotion(type, geometry, t));
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      if (io) io.disconnect();
      cabin.destroy();
      cabinRef.current = null;
    };
  }, [type]);

  return (
    <div
      className="cabin-deck"
      role="img"
      aria-label={`Top-down ${type} cabin deck: ${info.rows} rows, ${info.seats} seats, ${phaseLabel.toLowerCase()}`}
    >
      <div className="cabin-deck-bar">
        <span className="cabin-deck-type">{type} · {info.rows} rows · {info.seats} seats</span>
        <div className="cabin-deck-switch" role="group" aria-label="Aircraft type">
          {SITE_CABIN_TYPES.map((t) => (
            <button key={t} type="button" className={t === type ? 'is-on' : ''} aria-pressed={t === type} onClick={() => setType(t)}>{t}</button>
          ))}
        </div>
      </div>
      <div className="cabin-deck-stage" ref={stageRef}>
        <canvas ref={canvasRef} className="cabin-deck-canvas" aria-hidden="true" />
      </div>
      <div className="cabin-deck-legend" aria-hidden="true">
        <span><i className="key key--pax" /> Passenger</span>
        <span><i className="key key--crew" /> Cabin crew</span>
        <span><i className="key key--trolley" /> Service trolley</span>
        <span className="cabin-deck-live"><i /> {phaseLabel}</span>
      </div>
    </div>
  );
}
