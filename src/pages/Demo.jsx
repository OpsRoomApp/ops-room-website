import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import './demo.css';

/*
 * Live demo (round 0.65.0).
 * Five screens rebuilt from the OPS ROOM desktop app's real panels and real
 * stylesheets, with sample data. Each panel is a static preview inside an
 * iframe (public/demo/panels/*.html). The tour controls are live.
 */

const STEPS = [
  {
    id: 'home',
    label: 'Home',
    src: '/demo/panels/home.html',
    title: 'The module launcher',
    caption: 'The EFB home board. Every module opens from one place: status, dispatch, briefing, logbook, Black Box and more.',
    height: 800,
  },
  {
    id: 'briefing',
    label: 'Briefing',
    src: '/demo/panels/briefing.html',
    title: 'One flight package',
    caption: 'Route, fuel, weather, NOTAMs and charts stay in one view. The briefing is signed before departure.',
    height: 820,
  },
  {
    id: 'voices',
    label: 'Voices',
    src: '/demo/panels/voices.html',
    title: 'The first officer and the cabin',
    caption: 'The first officer reads each checklist item and waits for your answer. Callouts follow the flight phase from the simulator.',
    height: 700,
  },
  {
    id: 'career',
    label: 'Career',
    src: '/demo/panels/career.html',
    title: 'A pilot career that adds up',
    caption: 'Rank, reputation, pilot pay, costs and type ratings. Flights from real schedules feed the record.',
    height: 760,
  },
  {
    id: 'logbook',
    label: 'Logbook',
    src: '/demo/panels/logbook.html',
    title: 'Every flight scored and saved',
    caption: 'Each flight gets a score, a landing grade and a full debrief. Export CSV, JSON or a PDF logbook.',
    height: 880,
  },
];

export default function Demo() {
  const [index, setIndex] = useState(0);
  const [proOn, setProOn] = useState(false);
  const tabRefs = useRef([]);
  const step = STEPS[index];

  useEffect(() => {
    // Keep the active chip centred in the horizontal strip without moving the page.
    // On a wide screen the strip does not scroll, so this does nothing there.
    const el = tabRefs.current[index];
    const strip = el?.parentElement;
    if (!el || !strip) return;
    const max = strip.scrollWidth - strip.clientWidth;
    if (max <= 0) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const centre = el.offsetLeft + el.offsetWidth / 2 - strip.clientWidth / 2;
    strip.scrollTo({ left: Math.max(0, Math.min(max, centre)), behavior: reduce ? 'auto' : 'smooth' });
  }, [index]);

  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => { if (alive) setProOn(Boolean(j && j.enabled === true)); })
      .catch(() => { if (alive) setProOn(false); });
    return () => { alive = false; };
  }, []);

  const go = (n) => setIndex((n + STEPS.length) % STEPS.length);

  const onTourKeyDown = (e) => {
    let next = null;
    if (e.key === 'ArrowRight') next = (index + 1) % STEPS.length;
    else if (e.key === 'ArrowLeft') next = (index - 1 + STEPS.length) % STEPS.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = STEPS.length - 1;
    if (next === null) return;
    e.preventDefault();
    setIndex(next);
    tabRefs.current[next]?.focus();
  };

  return (
    <>
      <SEO
        title="Live demo: OPS ROOM"
        description="Try the real OPS ROOM screens in your browser: Home, Briefing, Voices, Career and Logbook, with sample data."
        path="/demo"
      />
      <section className="page demo-page">
        <div className="container">
          <div className="page-head demo-head">
            <span className="eyebrow">Live demo</span>
            <h1>See OPS ROOM before you install.</h1>
            <p className="lead">
              Five real screens from the desktop app, shown with sample data. Follow the short tour, or jump to any stop.
            </p>
          </div>

          <div className="demo-tour" role="tablist" aria-label="Demo tour steps" onKeyDown={onTourKeyDown}>
            {STEPS.map((s, i) => (
              <button
                key={s.id}
                ref={(el) => { tabRefs.current[i] = el; }}
                id={`demo-tab-${s.id}`}
                type="button"
                role="tab"
                aria-selected={i === index}
                aria-controls="demo-panel"
                tabIndex={i === index ? 0 : -1}
                className={`demo-step ${i === index ? 'is-active' : ''}`}
                onClick={() => setIndex(i)}
              >
                <span className="demo-step-num">{i + 1}</span>
                {s.label}
              </button>
            ))}
          </div>

          <figure className="demo-viewer" id="demo-panel" role="tabpanel" aria-labelledby={`demo-tab-${step.id}`}>
            <div className="demo-viewer-bar">
              <span className="demo-viewer-dot" aria-hidden="true" />
              <span className="demo-viewer-title">OPS ROOM · {step.label}</span>
              <span className="demo-viewer-count">{index + 1} / {STEPS.length}</span>
            </div>
            <iframe
              key={step.id}
              className="demo-frame"
              style={{ '--demo-h': `${step.height}px` }}
              src={step.src}
              title={`OPS ROOM ${step.label} panel`}
              loading="lazy"
            />
          </figure>

          <div className="demo-caption">
            <div className="demo-caption-text">
              <h2>{step.title}</h2>
              <p>{step.caption}</p>
              {step.id === 'voices' && proOn && (
                <p className="demo-pro-line">
                  The realistic first officer and cabin voices are part of <Link to="/pro">Pro</Link>.
                </p>
              )}
              <p className="demo-note">Sample data. Use the tabs above to change the screen.</p>
            </div>
            <div className="demo-caption-nav">
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => go(index - 1)} disabled={index === 0}>
                Back
              </button>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => go(index + 1)} disabled={index === STEPS.length - 1}>
                Next stop
              </button>
            </div>
          </div>

          <div className="demo-foot">
            <Link to="/download" className="btn btn-primary">Download for Windows</Link>
            <Link to="/features" className="btn btn-ghost">See all 16 modules</Link>
          </div>
        </div>
      </section>
    </>
  );
}
