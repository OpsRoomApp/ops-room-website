import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import Reveal from '../components/Reveal.jsx';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './flight-story.css';

/*
 * Flight story: one flight from cold and dark to shutdown.
 * Facts come from the verified site copy (Features, Documentation, Screenshots).
 * No invented times, flight numbers or sounds: only Announcer and Runway
 * Awareness have real audio in these phases.
 */

const SHOT = {
  'flight-watch.png': { w: 1600, h: 1000, alt: 'OPS ROOM Flight Watch waiting for Microsoft Flight Simulator' },
  'dispatch.png': { w: 2880, h: 1800, alt: 'OPS ROOM Dispatch with a SimBrief route list' },
  'briefing.png': { w: 2880, h: 1800, alt: 'OPS ROOM Briefing with route, weather and the SimBrief OFP' },
  'voice-setup.png': { w: 2880, h: 1800, alt: 'OPS ROOM Announcer settings for cabin announcements and volume' },
  'live-map.png': { w: 2880, h: 1800, alt: 'OPS ROOM Live Map with ownship, route and ground layout' },
  'black-box.png': { w: 2880, h: 1800, alt: 'OPS ROOM Black Box recorder controls and recorded flight graphs' },
  'logbook.png': { w: 2880, h: 1800, alt: 'OPS ROOM Logbook with flights, landing rate and totals' },
  'career.png': { w: 2880, h: 1800, alt: 'OPS ROOM Career and finances with rank, pay and contract' },
  'cabin-sim.png': { w: 2880, h: 1800, alt: 'OPS ROOM Cabin motion with cabin stage tabs and the seat plan' },
  'performance.png': { w: 2880, h: 1800, alt: 'OPS ROOM Performance takeoff and landing calculator with live weather' },
};

const PHASES = [
  {
    n: 1,
    rail: 'Cold and dark',
    tag: 'Cold and dark',
    title: 'OPS ROOM wakes up with the simulator.',
    paras: [
      'Before Microsoft Flight Simulator loads, Flight Watch shows a waiting state. There is nothing to start by hand.',
      'Load into a flight and OPS ROOM connects on its own. Status Board fills with your aircraft, airport and flight phase, and Black Box starts recording.',
    ],
    hear: null,
    see: 'Flight Watch waiting for MSFS, then live aircraft, airport and phase on the Status Board.',
    modules: ['Flight Watch', 'Black Box'],
    images: [
      { file: 'flight-watch.png', caption: 'Flight Watch before the simulator connects.' },
    ],
  },
  {
    n: 2,
    rail: 'At the gate',
    tag: 'At the gate',
    title: 'The plan comes from SimBrief.',
    paras: [
      'Dispatch pulls your latest SimBrief OFP and scores routes against your aircraft type and ATC.',
      'Briefing puts charts, the weather pack, route, METAR and TAF in one view. Sign the briefing and the plan locks, so every module after this works from the same plan.',
    ],
    aside: 'Pro adds a pilot career with schedules, pay and rank.',
    hear: null,
    see: 'A scored route list in Dispatch, then a signed briefing.',
    modules: ['Dispatch', 'Briefing'],
    images: [
      { file: 'dispatch.png', caption: 'Dispatch: SimBrief route search and suggested flights.' },
      { file: 'briefing.png', caption: 'Briefing: route, weather, NOTAMs and the SimBrief OFP in one signed view.' },
    ],
  },
  {
    n: 3,
    rail: 'Boarding',
    tag: 'Boarding',
    title: 'Ground work runs from one panel.',
    paras: [
      'Ground Control runs the GSX Pro menu from inside OPS ROOM: boarding, fueling and pushback. Each time is logged against your ETD, and the OFP ETD is updated with the real ground time.',
      'Announcer plays cabin PA cues for boarding and safety. The free app ships with default announcements and local voices. Pro adds cabin crew voice packs and airline packs.',
    ],
    hear: 'Boarding and safety announcements from the Announcer.',
    see: 'Ground timings against ETD, and the Flight Watch phase moving from STD to TAXOUT.',
    modules: ['Ground Control', 'Announcer', 'Flight Watch'],
    images: [
      { file: 'voice-setup.png', caption: 'Announcer: cabin announcements, automation and volume controls.' },
    ],
  },
  {
    n: 4,
    rail: 'Taxi and takeoff',
    tag: 'Taxi and takeoff',
    title: 'Eyes on the taxiway, ears on the runway.',
    paras: [
      'Live Map shows ownship, your route, VATSIM traffic and the airport surface. Network / Comms mirrors the in-sim frequency panel and swaps to the next frequency in one click.',
      'Runway Awareness plays aural cues for hold short, on runway, approaching and opposite-direction traffic. Flight Watch moves the phase from TAXOUT to RWY.',
    ],
    hear: 'RAAS aural cues from Runway Awareness.',
    see: 'Ownship, traffic and route on the Live Map, and the phase change on Flight Watch.',
    modules: ['Live Map', 'Network / Comms', 'Runway Awareness', 'Flight Watch'],
    images: [
      { file: 'live-map.png', caption: 'Live Map: VATSIM traffic, your route and ground guidance on one map.' },
    ],
  },
  {
    n: 5,
    rail: 'Climb and cruise',
    tag: 'Climb and cruise',
    title: 'The recorder never blinks.',
    paras: [
      'Flight Watch reports phase CRZ and compares planned and actual fuel. CPDLC Datalink exchanges ACARS messages over Hoppie and shows the upstream return code when a message fails.',
      'Kneeboard keeps ATIS letters, gate, altimeter and transponder in one scratchpad. Black Box records 60+ parameters every cycle, with hard-landing and overspeed markers on the timeline.',
    ],
    hear: null,
    see: 'Fuel against plan, uplink messages, the Kneeboard and the live recording on the Black Box timeline.',
    modules: ['Flight Watch', 'CPDLC Datalink', 'Kneeboard', 'Black Box'],
    images: [
      { file: 'black-box.png', caption: 'Black Box: recorder controls and recorded flight graphs.' },
    ],
  },
  {
    n: 6,
    rail: 'Descent and approach',
    tag: 'Descent and approach',
    title: 'The cabin gets ready before you do.',
    paras: [
      'Announcer plays descent and arrival cues. Flight Watch flags unstable approaches on the same tick.',
      'Procedures shows the checklist for the active aircraft, with QRH items and step tracking. Runway Awareness gives approaching and runway cues.',
    ],
    hear: 'The descent announcement and RAAS approach cues.',
    see: 'Checklist steps and approach flags.',
    modules: ['Announcer', 'Flight Watch', 'Procedures', 'Runway Awareness'],
    images: [
      { file: 'cabin-sim.png', caption: 'Cabin motion: cabin stage, seat plan and door state.' },
      { file: 'performance.png', caption: 'Performance: takeoff and landing calculator with live weather.' },
    ],
  },
  {
    n: 7,
    rail: 'Landing',
    tag: 'Landing',
    title: 'Touchdown gets a grade.',
    paras: [
      'Flight Analysis grades vertical speed, G-force, centreline and the stabilised gate at 1000 ft, and compares planned and actual fuel.',
      'Hard-landing and overspeed markers land on the Black Box timeline. Logbook finalises the flight entry automatically.',
    ],
    hear: null,
    see: 'A landing grade, markers on the timeline, and a finished logbook entry.',
    modules: ['Flight Analysis', 'Black Box', 'Logbook'],
    images: [
      { file: 'logbook.png', caption: 'Logbook: flights, landing rate, career totals and current flight progress.' },
    ],
  },
  {
    n: 8,
    rail: 'Shutdown',
    tag: 'Taxi in and shutdown',
    title: 'The flight closes itself out.',
    paras: [
      'At the gate, the logbook entry gets its route, aircraft, times, fuel and landings.',
      'The Black Box recording is complete and ready to replay.',
    ],
    hear: null,
    see: 'A closed logbook entry and a complete recording.',
    modules: ['Logbook', 'Black Box'],
    images: [
      { file: 'logbook.png', caption: 'Logbook: flights, landing rate, career totals and current flight progress.' },
      { file: 'black-box.png', caption: 'Black Box: recorder controls and recorded flight graphs.' },
    ],
  },
  {
    n: 9,
    rail: 'Debrief',
    tag: 'Debrief',
    title: 'Scrub it, export it, file it.',
    paras: [
      'Open Black Box replay and scrub the flight. Export the portable .opsroom bundle, or CSV, GPX and KML.',
      'Logbook stats roll up per type, per month and per destination, with per-flight PDF and CSV export. Flight Analysis builds a PIREP and submits it to VATSIM.',
    ],
    aside: 'Pro adds the cloud logbook, a live flight page and career progress across PCs.',
    hear: null,
    see: 'Replay, exports, PIREP filing and career totals.',
    modules: ['Black Box', 'Logbook', 'Flight Analysis'],
    images: [
      { file: 'career.png', caption: 'Career and finances: rank, pay, reputation, contract and type ratings.' },
    ],
  },
];

const MODULE_COUNT = new Set(PHASES.flatMap((p) => p.modules)).size;

export default function FlightStory() {
  const [active, setActive] = useState(1);
  const bodyRef = useRef(null);
  const railRef = useRef(null);

  useEffect(() => {
    const root = bodyRef.current;
    if (!root || typeof IntersectionObserver === 'undefined') return undefined;
    const els = Array.from(root.querySelectorAll('[data-phase]'));
    if (!els.length) return undefined;
    const visible = new Map();
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          const n = Number(e.target.getAttribute('data-phase'));
          if (e.isIntersecting) visible.set(n, e.boundingClientRect.top);
          else visible.delete(n);
        });
        if (visible.size) {
          const top = Array.from(visible.entries()).sort((a, b) => a[1] - b[1])[0][0];
          setActive(top);
        }
      },
      { rootMargin: '-18% 0px -62% 0px', threshold: 0 }
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  // Phone: keep the active chip in view in the sticky strip. The rail scrolls
  // by itself: an element scrollIntoView here would also cancel the smooth
  // page scroll of a chip tap in Chromium, and the tap would stop short.
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia('(max-width: 960px)').matches) return;
    const rail = railRef.current;
    const link = rail?.querySelector('.fs-rail-link.active');
    if (!rail || !link) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const r = link.getBoundingClientRect();
    const rr = rail.getBoundingClientRect();
    const max = rail.scrollWidth - rail.clientWidth;
    const left = rail.scrollLeft + (r.left - rr.left) + r.width / 2 - rail.clientWidth / 2;
    rail.scrollTo({ left: Math.max(0, Math.min(max, left)), behavior: reduce ? 'auto' : 'smooth' });
  }, [active]);

  return (
    <div className="fs">
      <SEO
        title="One flight, from cold and dark to shutdown | OPS ROOM"
        description="Follow one flight through OPS ROOM, from cold and dark to shutdown: which module acts at each phase, and what the pilot sees or hears."
        path="/flight"
      />

      <section className="page fs-page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Flight story</span>
            <h1>One flight, from cold and dark to shutdown.</h1>
            <p className="lead">
              A short walk through one flight with OPS ROOM running. Every screen is from the current build.
            </p>
            <p className="fs-count">{PHASES.length} phases · {MODULE_COUNT} modules in action</p>
          </div>

          <div className="fs-layout">
            <nav className="fs-rail" aria-label="Flight phases" ref={railRef}>
              <span className="fs-rail-title">The flight</span>
              <ol>
                {PHASES.map((p) => (
                  <li key={p.n}>
                    <a
                      href={`#phase-${p.n}`}
                      className={`fs-rail-link${active === p.n ? ' active' : ''}`}
                      aria-current={active === p.n ? 'true' : undefined}
                      onClick={() => setActive(p.n)}
                    >
                      <span className="fs-rail-num" aria-hidden="true">{String(p.n).padStart(2, '0')}</span>
                      <span>{p.rail}</span>
                    </a>
                  </li>
                ))}
              </ol>
            </nav>

            <div className="fs-body" ref={bodyRef}>
              {PHASES.map((p) => (
                <section
                  key={p.n}
                  id={`phase-${p.n}`}
                  data-phase={p.n}
                  className="fs-phase"
                  aria-labelledby={`phase-${p.n}-title`}
                >
                  {/* Left cell: the copy. Reveal sits on this short block only. */}
                  <Reveal className="fs-copy">
                    <div className="fs-meta">
                      <span className="fs-num" aria-hidden="true">{String(p.n).padStart(2, '0')}</span>
                      <span className="fs-tag">{p.tag}</span>
                    </div>
                    <h2 id={`phase-${p.n}-title`}>{p.title}</h2>
                    {p.paras.map((text) => (
                      <p key={text} className="fs-p">{text}</p>
                    ))}
                    {p.aside && <p className="fs-aside">{p.aside}</p>}

                    <div className="fs-notes">
                      {p.hear && (
                        <div className="fs-note">
                          <span className="fs-note-label">You hear</span>
                          <p>{p.hear}</p>
                        </div>
                      )}
                      <div className="fs-note">
                        <span className="fs-note-label">You see</span>
                        <p>{p.see}</p>
                      </div>
                    </div>

                    <div className="fs-mods">
                      <span className="fs-mods-label">Modules in action</span>
                      {p.modules.map((name) => (
                        <Link key={name} to="/features" className="fs-mod" title="Open the module explorer">
                          {name}
                        </Link>
                      ))}
                    </div>
                  </Reveal>

                  {/* Right cell: real screens. Never hidden. */}
                  <div className="fs-media">
                    {p.images.map((img, i) => {
                      const meta = SHOT[img.file];
                      return (
                        <figure key={img.file} className="feature-shot fs-shot">
                          <img
                            src={shotWebp(img.file, 800)}
                            srcSet={shotWebpSet(img.file)}
                            sizes="(max-width: 640px) calc(100vw - 42px), (max-width: 960px) calc(100vw - 74px), (max-width: 1100px) 406px, (max-width: 1280px) 452px, 448px"
                            alt={meta.alt}
                            width={meta.w}
                            height={meta.h}
                            loading={p.n === 1 && i === 0 ? 'eager' : 'lazy'}
                            decoding="async"
                          />
                          <figcaption>Real OPS ROOM screen. {img.caption}</figcaption>
                        </figure>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </div>

          <section className="fs-next" aria-labelledby="fs-next-title">
            <Reveal>
              <span className="eyebrow">Next</span>
              <h2 id="fs-next-title">Fly it yourself.</h2>
              <p>Install OPS ROOM, open the module explorer, or hear the airline packs first.</p>
            </Reveal>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/getting-started" className="btn btn-secondary">Set it up</Link>
              <Link to="/features" className="btn btn-ghost">See the modules</Link>
              <Link to="/airline-packs" className="btn btn-ghost">Hear the airline packs</Link>
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}
