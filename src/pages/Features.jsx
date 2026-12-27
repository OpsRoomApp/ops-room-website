import { useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './features.css';

/*
 * Modules explorer (round 0.69.0).
 * Every module that ships in the app, grouped as a system. Pick a module to
 * see its real screen (when one is published), what it reads from the sim and
 * what the pilot sees. No module is invented, no screenshot is mocked.
 */

const MODULES = [
  {
    code: 'FIDS', group: 'Operations', title: 'VATSIM FIDS',
    brief: 'Live airport departures and arrivals from VATSIM.',
    shot: { file: 'fids-board.png' },
    reads: ['VATSIM network feed'],
    shows: [
      'Departures, arrivals and prefiles for any ICAO',
      'ATIS and METAR in one view',
      'Updates as the VATSIM feed refreshes',
    ],
  },
  {
    code: 'DSP', group: 'Operations', title: 'Dispatch',
    brief: 'Route selection, fuel planning and a signed OFP.',
    shot: { file: 'dispatch.png' },
    reads: ['SimBrief pilot ID and latest OFP', 'Aircraft type and route'],
    shows: [
      'Routes scored against aircraft type and ATC',
      'Fuel, alternates and ATC cross-checks',
      'A signed OFP for every later module',
    ],
  },
  {
    code: 'BRF', group: 'Operations', title: 'Briefing',
    brief: 'Charts, weather, route, METAR and TAF in one signed view.',
    shot: { file: 'briefing.png' },
    reads: ['SimBrief OFP', 'ChartFox and Navigraph charts'],
    shows: [
      'Charts, weather, route, METAR and TAF in one view',
      'Charts open in the local PDF viewer',
      'Status shows when the briefing is signed',
    ],
  },
  {
    code: 'GND', group: 'Operations', title: 'Ground Control',
    brief: 'GSX Pro boarding, fueling and pushback.',
    shot: null,
    reads: ['GSX Pro on the same PC (local COM bridge)'],
    shows: [
      'Boarding, fueling and pushback from OPS ROOM',
      'Ground times logged against ETD',
    ],
  },
  {
    code: 'AOC', group: 'Operations', title: 'Announcer',
    brief: 'Cabin voice announcements from sim events.',
    shot: { file: 'voice-setup.png' },
    reads: ['Sim events: boarding, safety, taxi, takeoff, descent, arrival', 'Camera distance'],
    shows: [
      'Bundled announcements with local voices',
      'Pro adds cloud neural voices and cabin crew packs',
      'Switch on in Settings; no per-aircraft setup',
    ],
  },
  {
    code: 'WTC', group: 'Watch', title: 'Flight Watch',
    brief: 'Live aircraft telemetry, phase changes and fuel.',
    shot: { file: 'flight-watch.png' },
    reads: ['Live telemetry over WebSocket', 'Planned and actual fuel'],
    shows: [
      'Phases: STD, TAXOUT, RWY, CRZ, DSC, ARR',
      'Planned vs actual fuel',
      'Unstable approaches flagged',
    ],
  },
  {
    code: 'RAAS', group: 'Watch', title: 'Runway Awareness',
    brief: 'Aural warnings for approach and runway hazards.',
    shot: null,
    reads: ['Runway state from the simulator'],
    shows: [
      'Aural cues for approaching, on runway, hold short and opposite-direction traffic',
      'The same RAAS cues as real airliners',
    ],
  },
  {
    code: 'MAP', group: 'Watch', title: 'Live Map',
    brief: 'Ownship, VATSIM traffic, navaids and airspaces.',
    shot: { file: 'live-map.png' },
    reads: ['Ownship position', 'VATSIM traffic, navaids, airways, airspaces and airport surfaces'],
    shows: [
      'Layer toggles for traffic, navaids, airways and airspaces',
      'Click traffic to target it with the in-sim camera',
      'Your route against the active OFP',
    ],
  },
  {
    code: 'BBX', group: 'Recording', title: 'Black Box',
    brief: 'Flight recorder with scrubbable replay.',
    shot: { file: 'black-box.png' },
    reads: ['60+ simulator parameters every cycle'],
    shows: [
      'Continuous recording with scrubbable replay',
      'Hard-landing and overspeed markers on the timeline',
      'Export .opsroom, CSV, GPX and KML',
    ],
  },
  {
    code: 'LOC', group: 'Recording', title: 'Logbook',
    brief: 'Automatic logbook with stats and export.',
    shot: { file: 'logbook.png' },
    reads: ['Each recorded flight: route, aircraft, time, fuel, landings and PIREP data'],
    shows: [
      'Stats per aircraft type, month and destination',
      'Per-flight PDF and CSV export',
      'Pro adds cloud sync and a live flight page',
    ],
  },
  {
    code: 'ANL', group: 'Analysis', title: 'Flight Analysis',
    brief: 'Landing grade, taxi time, fuel and PIREPs.',
    shot: null,
    reads: ['Touchdown telemetry and the stabilised gate at 1000 ft', 'Planned and actual fuel'],
    shows: [
      'Landing grade: vertical speed, G-force and centreline',
      'Fuel efficiency and taxi time',
      'PIREPs filed to VATSIM',
    ],
  },
  {
    code: 'OBS', group: 'Analysis', title: 'OBS Tools',
    brief: 'Streaming overlays and airline branding.',
    shot: { file: 'obs-overlay.png' },
    reads: ['Airline branding from your SimBrief ID'],
    shows: [
      'Logo, airline branding and status badges',
      'Side-pinned overlay clear of sim controls',
    ],
  },
  {
    code: 'DAT', group: 'Comms', title: 'CPDLC Datalink',
    brief: 'Controller-pilot text over the Hoppie network.',
    shot: null,
    reads: ['Hoppie logon code and live callsign', 'ACARS uplink and downlink messages'],
    shows: [
      'A terminal-style history of every exchange',
      'The upstream return code on failure',
    ],
  },
  {
    code: 'NET', group: 'Comms', title: 'Network / Comms',
    brief: 'ATC frequencies, swap and squawk state.',
    shot: null,
    reads: ['Active and standby frequencies, transponder squawk'],
    shows: [
      'Same labels and order as the in-sim panel',
      'Squawk checked against the transponder',
      'One click swaps frequency',
    ],
  },
  {
    code: 'SP', group: 'Briefing', title: 'Kneeboard',
    brief: 'ATIS, gate, altimeter and transponder in flight.',
    shot: null,
    reads: ['ATIS letters, gate, altimeter and transponder'],
    shows: [
      'Quick scratchpad pinned while you fly',
      'Items reorder freely; notes persist per flight',
    ],
  },
  {
    code: 'PRC', group: 'Briefing', title: 'Procedures',
    brief: 'Normal and non-normal checklists.',
    shot: null,
    reads: ['The active aircraft checklist index'],
    shows: [
      'Normal, non-normal and QRH checklists',
      'Step tracking',
    ],
  },
];

const GROUPS = ['Operations', 'Watch', 'Recording', 'Analysis', 'Comms', 'Briefing'];
const SHOT_MODULES = MODULES.filter((m) => m.shot);

function Arrow() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true" focusable="false">
      <path d="M3.5 8h9M9 4.5 12.5 8 9 11.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Points({ items }) {
  return (
    <ul>
      {items.map((item) => <li key={item}>{item}</li>)}
    </ul>
  );
}

export default function Features() {
  const [active, setActive] = useState(MODULES[0].code);
  const tabRefs = useRef({});
  const railRef = useRef(null);
  const detailRef = useRef(null);
  const explorerRef = useRef(null);
  const baseId = useId();
  const mod = MODULES.find((m) => m.code === active) || MODULES[0];
  const tabId = (code) => `${baseId}-tab-${code.toLowerCase()}`;
  const panelId = `${baseId}-panel`;

  const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Scroll only the chip row so the active module stays in the middle of the
  // phone strip. Never scroll the page here.
  const centerTab = (code) => {
    const rail = railRef.current;
    const tab = tabRefs.current[code];
    if (!rail || !tab) return;
    const left = tab.offsetLeft - rail.offsetLeft - (rail.clientWidth - tab.offsetWidth) / 2;
    rail.scrollTo({ left: Math.max(0, left), behavior: reduceMotion() ? 'auto' : 'smooth' });
  };

  const select = (code, { focus = false, scroll = false } = {}) => {
    setActive(code);
    if (focus) tabRefs.current[code]?.focus();
    if (scroll && typeof window !== 'undefined' && window.matchMedia('(max-width: 860px)').matches) {
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ block: 'start', behavior: reduceMotion() ? 'auto' : 'smooth' });
        centerTab(code);
      });
    }
  };

  // Closing tiles: pick the module, bring the explorer back into view and
  // put keyboard focus on its tab so the list continues from there. On a phone
  // the target is the panel, so the sticky chip row sits right under the header.
  const openModule = (code) => {
    setActive(code);
    window.requestAnimationFrame(() => {
      const phone = window.matchMedia('(max-width: 860px)').matches;
      const target = phone ? detailRef.current : explorerRef.current;
      target?.scrollIntoView({ block: 'start', behavior: reduceMotion() ? 'auto' : 'smooth' });
      if (phone) centerTab(code);
      tabRefs.current[code]?.focus({ preventScroll: true });
    });
  };

  const onKeyDown = (e) => {
    const codes = MODULES.map((m) => m.code);
    const i = codes.indexOf(active);
    let next = null;
    if (e.key === 'ArrowDown') next = codes[(i + 1) % codes.length];
    else if (e.key === 'ArrowUp') next = codes[(i - 1 + codes.length) % codes.length];
    else if (e.key === 'Home') next = codes[0];
    else if (e.key === 'End') next = codes[codes.length - 1];
    if (next === null) return;
    e.preventDefault();
    select(next, { focus: true });
  };

  return (
    <>
      <SEO
        title={PAGE_TITLES.features}
        description="Free cockpit ops suite for Microsoft Flight Simulator 2020 and 2024 and X-Plane 12: VATSIM FIDS, Dispatch, Flight Watch, Black Box replay, RAAS, Ground Control and 16 modules in one app. Explore what each module reads and shows."
        path="/features"
      />

      <section className="page page--tight mx-page">
        <div className="container container--wide">
          <div className="page-head">
            <h1>16 modules. One app on your PC.</h1>
          </div>

          <div className="mx-explorer" id="explorer" ref={explorerRef}>
            <nav
              ref={railRef}
              className="mx-rail"
              aria-label="Module list"
              role="tablist"
              aria-orientation="vertical"
              onKeyDown={onKeyDown}
            >
              {GROUPS.map((group) => {
                const items = MODULES.filter((m) => m.group === group);
                return (
                  <div key={group} className="mx-group">
                    <div className="mx-group-head">
                      <span>{group}</span>
                    </div>
                    <div className="mx-group-items">
                      {items.map((m) => (
                        <button
                          key={m.code}
                          ref={(el) => { tabRefs.current[m.code] = el; }}
                          id={tabId(m.code)}
                          type="button"
                          role="tab"
                          aria-selected={m.code === active}
                          aria-controls={panelId}
                          tabIndex={m.code === active ? 0 : -1}
                          className={`mx-tab${m.code === active ? ' is-active' : ''}`}
                          onClick={() => select(m.code, { scroll: true })}
                        >
                          <span className="mx-tab-title">{m.title}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </nav>

            <div
              ref={detailRef}
              id={panelId}
              className="mx-detail"
              role="tabpanel"
              aria-labelledby={tabId(mod.code)}
              tabIndex={-1}
            >
              <div className="mx-detail-head">
                <h2>{mod.title}</h2>
                <p className="mx-brief">{mod.brief}</p>
              </div>

              <div className="mx-detail-body">
                <div className="mx-facts">
                  <div>
                    <h3>Reads</h3>
                    <Points items={mod.reads} />
                  </div>
                  <div>
                    <h3>Shows</h3>
                    <Points items={mod.shows} />
                  </div>
                </div>

                {mod.shot ? (
                  <figure className="mx-figure">
                    <img
                      src={shotWebp(mod.shot.file, 800)}
                      srcSet={shotWebpSet(mod.shot.file)}
                      sizes="(max-width: 640px) calc(100vw - 50px), (max-width: 860px) calc(100vw - 70px), (max-width: 1100px) calc(100vw - 540px), (max-width: 1280px) calc(100vw - 628px), 735px"
                      alt={`OPS ROOM ${mod.title} panel`}
                      width="1600"
                      height="1000"
                      loading="lazy"
                      decoding="async"
                    />
                  </figure>
                ) : (
                  <div className="mx-signal">
                    <p className="mx-signal-title">{mod.title}</p>
                    <p className="mx-signal-note">No public screen capture of this panel yet.</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section mx-close" id="all-modules">
        <div className="container container--wide">
          <div className="mx-close-head">
            <h2>All sixteen modules are free.</h2>
            <div className="mx-close-links">
              <Link to="/airline-packs" className="text-link">Hear the airline packs <Arrow /></Link>
              <Link to="/flight" className="text-link">Follow one flight <Arrow /></Link>
              <Link to="/download" className="btn btn-secondary btn-sm">Download free</Link>
            </div>
          </div>

          <ul className="mx-tiles">
            {SHOT_MODULES.map((m) => (
              <li key={m.code}>
                <button
                  type="button"
                  className="mx-tile"
                  onClick={() => openModule(m.code)}
                  aria-label={`Open ${m.title} in the module list`}
                >
                  <span className="mx-tile-thumb">
                    <img
                      src={shotWebp(m.shot.file, 400)}
                      alt=""
                      width="1600"
                      height="1000"
                      loading="lazy"
                      decoding="async"
                    />
                  </span>
                  <span className="mx-tile-title">{m.title}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
