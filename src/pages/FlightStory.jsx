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
    title: 'OPS ROOM wakes up with the simulator.',
    paras: [
      'Before Microsoft Flight Simulator loads, Flight Watch shows a waiting state. There is nothing to start by hand.',
      'Load into a flight and OPS ROOM connects on its own. The Status Board fills in, and Black Box starts recording.',
    ],
    hear: null,
    images: [
      { file: 'flight-watch.png', caption: 'Flight Watch before the simulator connects.' },
    ],
  },
  {
    n: 2,
    rail: 'At the gate',
    title: 'The plan comes from SimBrief.',
    paras: [
      'Dispatch pulls your latest SimBrief OFP and scores routes against your aircraft type and ATC.',
      'Briefing puts charts, the weather pack, route, METAR and TAF in one view. Sign it and the plan locks for every module after this.',
    ],
    hear: null,
    images: [
      { file: 'dispatch.png', caption: 'Dispatch: SimBrief route search and suggested flights.' },
      { file: 'briefing.png', caption: 'Briefing: route, weather, NOTAMs and the SimBrief OFP in one signed view.' },
    ],
  },
  {
    n: 3,
    rail: 'Boarding',
    title: 'Ground work runs from one panel.',
    paras: [
      'Ground Control runs the GSX Pro menu from OPS ROOM: boarding, fueling and pushback. Each time is logged against your ETD, and the OFP ETD is updated with the real ground time.',
      'Announcer plays cabin PA cues for boarding and safety. The free app ships with default announcements and local voices. Pro adds cabin crew voice packs and airline packs.',
    ],
    hear: 'You hear boarding and safety announcements from the Announcer.',
    images: [
      { file: 'voice-setup.png', caption: 'Announcer: cabin announcements, automation and volume controls.' },
    ],
  },
  {
    n: 4,
    rail: 'Taxi and takeoff',
    title: 'Eyes on the taxiway, ears on the runway.',
    paras: [
      'Live Map shows ownship, your route, VATSIM traffic and the airport surface. Network / Comms mirrors the in-sim frequency panel and swaps frequency in one click.',
      'Runway Awareness plays aural cues for hold short, on runway, approaching and opposite-direction traffic.',
    ],
    hear: 'You hear RAAS cues from Runway Awareness.',
    images: [
      { file: 'live-map.png', caption: 'Live Map: VATSIM traffic, your route and ground guidance on one map.' },
    ],
  },
  {
    n: 5,
    rail: 'Climb and cruise',
    title: 'The recorder never blinks.',
    paras: [
      'Flight Watch compares planned and actual fuel. CPDLC Datalink exchanges ACARS messages over Hoppie and shows the upstream return code when a message fails.',
      'Kneeboard keeps ATIS letters, gate, altimeter and transponder in one scratchpad. Black Box records 60+ parameters every cycle, with hard-landing and overspeed markers on the timeline.',
    ],
    hear: null,
    images: [
      { file: 'black-box.png', caption: 'Black Box: recorder controls and recorded flight graphs.' },
    ],
  },
  {
    n: 6,
    rail: 'Descent and approach',
    title: 'The cabin gets ready before you do.',
    paras: [
      'Announcer plays descent and arrival cues. Flight Watch flags unstable approaches on the same tick.',
      'Procedures shows the checklist for the active aircraft, with QRH items and step tracking. Runway Awareness gives approach and runway cues.',
    ],
    hear: 'You hear the descent announcement and RAAS approach cues.',
    images: [
      { file: 'cabin-sim.png', caption: 'Cabin motion: cabin stage, seat plan and door state.' },
      { file: 'performance.png', caption: 'Performance: takeoff and landing calculator with live weather.' },
    ],
  },
  {
    n: 7,
    rail: 'Landing',
    title: 'Touchdown gets a grade.',
    paras: [
      'Flight Analysis grades vertical speed, G-force, centreline and the stabilised gate at 1000 ft.',
      'Hard-landing and overspeed markers land on the Black Box timeline. Logbook finalises the flight entry automatically.',
    ],
    hear: null,
    images: [
      { file: 'logbook.png', caption: 'Logbook: flights, landing rate, career totals and current flight progress.' },
    ],
  },
  {
    n: 8,
    rail: 'Shutdown',
    title: 'The flight closes itself out.',
    paras: [
      'At the gate, the logbook entry gets its route, aircraft, times, fuel and landings. The Black Box recording is complete and ready to replay.',
    ],
    hear: null,
    images: [
      { file: 'logbook.png', caption: 'Logbook: flights, landing rate, career totals and current flight progress.' },
      { file: 'black-box.png', caption: 'Black Box: recorder controls and recorded flight graphs.' },
    ],
  },
  {
    n: 9,
    rail: 'Debrief',
    title: 'Scrub it, export it, file it.',
    paras: [
      'Open Black Box replay and scrub the flight. Export the portable .opsroom bundle, or CSV, GPX and KML.',
      'Logbook stats roll up per type, per month and per destination, with per-flight PDF and CSV export. Flight Analysis builds a PIREP and submits it to VATSIM.',
    ],
    hear: null,
    images: [
      { file: 'career.png', caption: 'Career and finances: rank, pay, reputation, contract and type ratings.' },
    ],
  },
];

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
            <h1>One flight, from cold and dark to shutdown.</h1>
          </div>

          <div className="fs-layout">
            <nav className="fs-rail" aria-label="Flight phases" ref={railRef}>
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
                    </div>
                    <h2 id={`phase-${p.n}-title`}>{p.title}</h2>
                    {p.paras.map((text) => (
                      <p key={text} className="fs-p">{text}</p>
                    ))}
                    {p.hear && <p className="fs-p fs-hear">{p.hear}</p>}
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
                          <figcaption>{img.caption}</figcaption>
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
              <h2 id="fs-next-title">Fly it yourself.</h2>
            </Reveal>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/features" className="btn btn-secondary">See the modules</Link>
              <Link to="/airline-packs" className="btn btn-ghost">Hear the airline packs</Link>
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}
