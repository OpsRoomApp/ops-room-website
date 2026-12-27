import { useId, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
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
    brief: 'Live airport departures and arrivals from the VATSIM network.',
    shot: { file: 'fids-board.png' },
    reads: ['VATSIM network feed (not the simulator).'],
    shows: [
      'Departures, arrivals and prefiles for any ICAO.',
      'ATIS summary and METAR in the same view.',
      'Everything updates as the VATSIM feed refreshes.',
    ],
    bullets: [
      'Search any ICAO to read departures, arrivals and prefiles.',
      'ATIS summary and METAR in the same view.',
      'The view updates as the VATSIM feed refreshes.',
    ],
  },
  {
    code: 'DSP', group: 'Operations', title: 'Dispatch',
    brief: 'Pre-flight route selection, fuel planning and a signed OFP.',
    shot: { file: 'dispatch.png' },
    reads: ['Your SimBrief pilot ID and latest OFP.', 'Aircraft type and planned route.'],
    shows: [
      'Routes scored against your aircraft type and ATC.',
      'Fuel, alternates and ATC cross-checks.',
      'A signed OFP that downstream modules work from.',
    ],
    bullets: [
      'Routes are scored against your aircraft type and ATC.',
      'Pulls from your SimBrief identifiers.',
      'Cross-checks fuel, alternates and ATC sectors.',
    ],
  },
  {
    code: 'BRF', group: 'Operations', title: 'Briefing',
    brief: 'Signed flight briefing: charts, weather pack, route, METAR and TAF.',
    shot: { file: 'briefing.png' },
    reads: ['SimBrief OFP (HTML and text variants).', 'ChartFox and Navigraph chart catalogues.'],
    shows: [
      'Charts, weather pack, route, METAR and TAF in one view.',
      'A status pill when the briefing is signed.',
      'Charts open in the local PDF viewer.',
    ],
    bullets: [
      'Reads SimBrief OFP HTML and text variants.',
      'ChartFox and Navigraph catalogues open inside OPS ROOM.',
      'The status pill shows when the briefing is signed.',
    ],
  },
  {
    code: 'GND', group: 'Operations', title: 'Ground Control',
    brief: 'GSX Pro coordination for boarding, fueling and pushback.',
    shot: null,
    reads: ['GSX Pro running on the same PC (local COM bridge).'],
    shows: [
      'Boarding, fueling and pushback controls inside OPS ROOM.',
      'Boarding, fueling and pushback times logged against ETD.',
      'OFP ETD updated with the real ground time.',
    ],
    bullets: [
      'Runs GSX Pro menus from inside OPS ROOM.',
      'Logs boarding, fueling and pushback time against ETD.',
      'Updates the OFP ETD with the real ground time.',
    ],
  },
  {
    code: 'AOC', group: 'Operations', title: 'Announcer',
    brief: 'Cabin-style voice announcements from sim events.',
    shot: { file: 'voice-setup.png' },
    reads: [
      'Sim events: boarding, safety, taxi, takeoff, after takeoff, descent, arrival.',
      'Camera distance, so PA cues follow the view.',
    ],
    shows: [
      'Cabin-style announcements from the bundled default set.',
      'Pro adds cloud neural voices and cabin crew voice packs.',
      'On/off in Settings; no per-aircraft setup.',
    ],
    bullets: [
      'Boarding, safety, taxi, takeoff, after takeoff, descent and arrival.',
      'Volume follows the camera distance, so PA cues sound like the cabin.',
      'Switch on in Settings. No per-aircraft setup is needed.',
    ],
  },
  {
    code: 'WTC', group: 'Watch', title: 'Flight Watch',
    brief: 'Live aircraft telemetry over WebSocket, phase changes and uplink state.',
    shot: { file: 'flight-watch.png' },
    reads: ['Live aircraft telemetry over WebSocket.', 'Planned and actual fuel burn.'],
    shows: [
      'Phase changes: STD, TAXOUT, RWY, CRZ, DSC, ARR.',
      'Planned vs actual fuel comparison.',
      'Unstable approaches flagged on the same tick.',
    ],
    bullets: [
      'Reports phase changes STD, TAXOUT, RWY, CRZ, DSC and ARR.',
      'Compares planned and actual fuel burn.',
      'Flags unstable approaches on the same tick.',
    ],
  },
  {
    code: 'RAAS', group: 'Watch', title: 'Runway Awareness',
    brief: 'Aural warnings for runway incursion and approach hazards.',
    shot: null,
    reads: ['Runway state from the simulator.'],
    shows: [
      'Aural cues for approaching, on runway, hold short, opposite-direction traffic.',
      'The same RAAS cues used on real airliners.',
    ],
    bullets: [
      'Reads runway state from the simulator.',
      'Plays the same RAAS cues used on real airliners.',
      'Approaching, on runway, hold short, opposite-direction traffic.',
    ],
  },
  {
    code: 'MAP', group: 'Watch', title: 'Live Map',
    brief: 'Ownship, VATSIM traffic, navaids, airways and airspaces.',
    shot: { file: 'live-map.png' },
    reads: [
      'Ownship position.',
      'VATSIM traffic, navaids, airways, airspaces and airport surface data.',
    ],
    shows: [
      'Layer toggles for traffic, navaids, airways and airspaces.',
      'Click a traffic flight to target it with the in-sim camera.',
      'Your route drawn against the active OFP.',
    ],
    bullets: [
      'Layer toggles for traffic, navaids, airways and airspaces.',
      'Click a traffic flight to target it with the in-sim camera.',
      'Shows your route against the active OFP.',
    ],
  },
  {
    code: 'BBX', group: 'Recording', title: 'Black Box',
    brief: 'Continuous flight recorder with scrubbable replay.',
    shot: { file: 'black-box.png' },
    reads: ['60+ simulator parameters every cycle.'],
    shows: [
      'Continuous recording with scrubbable replay.',
      'Hard-landing and overspeed markers on the timeline.',
      'Export a portable .opsroom bundle, plus CSV, GPX and KML.',
    ],
    bullets: [
      'Captures 60+ parameters every cycle.',
      'Hard-landing markers and overspeed flags on the timeline.',
      'Exports a portable .opsroom bundle for debrief.',
    ],
  },
  {
    code: 'LOC', group: 'Recording', title: 'Logbook',
    brief: 'Automatic flight logbook with stats and PDF export.',
    shot: { file: 'logbook.png' },
    reads: ['Each flight from the automatic recorder: route, aircraft, time, fuel, landings and PIREP data.'],
    shows: [
      'Stats per aircraft type, per month and per destination.',
      'Per-flight PDF and CSV export.',
      'Pro adds cloud sync, PDF export and a live flight page.',
    ],
    bullets: [
      'Every flight: route, aircraft, time, fuel, landings and PIREP.',
      'Stats roll up per type, per month and per destination.',
      'Per-flight PDF and CSV export.',
    ],
  },
  {
    code: 'ANL', group: 'Analysis', title: 'Flight Analysis',
    brief: 'Landing grade, taxi time, fuel efficiency and active PIREP filing.',
    shot: null,
    reads: [
      'Touchdown telemetry and the stabilised gate at 1000 ft.',
      'Planned vs actual fuel burn.',
    ],
    shows: [
      'Landing grade: vertical speed, G-force and centreline.',
      'Structured PIREPs submitted to VATSIM.',
      'Fuel efficiency and taxi time per flight.',
    ],
    bullets: [
      'Grades touchdown vertical speed, G-force and centreline.',
      'Compares planned and actual fuel burn.',
      'Builds structured PIREPs and submits them to VATSIM.',
    ],
  },
  {
    code: 'OBS', group: 'Analysis', title: 'OBS Tools',
    brief: 'Streaming overlays and brand artwork for cockpit recording.',
    shot: { file: 'obs-overlay.png' },
    reads: ['Your airline branding from your SimBrief identifier.'],
    shows: [
      'Custom logo, airline branding and status badges.',
      'A side-pinned overlay that stays clear of sim controls.',
    ],
    bullets: [
      'Custom logo, airline branding and status badges.',
      'Pulls your airline branding from your SimBrief identifier.',
      'Side-pinned overlay that stays clear of sim controls.',
    ],
  },
  {
    code: 'DAT', group: 'Comms', title: 'CPDLC Datalink',
    brief: 'Controller-pilot data link over the Hoppie network.',
    shot: null,
    reads: ['Hoppie logon code and your live callsign.', 'ACARS uplink and downlink messages.'],
    shows: [
      'A terminal-style history of every exchange.',
      'The upstream return code when a message fails.',
    ],
    bullets: [
      'Uplink and downlink messages on the live callsign.',
      'A history of every exchange in the terminal style.',
      'Shows the upstream return code when a message fails.',
    ],
  },
  {
    code: 'NET', group: 'Comms', title: 'Network / Comms',
    brief: 'Discrete ATC frequencies, swap and squawk state.',
    shot: null,
    reads: ['Active and standby frequencies and the transponder squawk.'],
    shows: [
      'The same labels and order as the in-sim panel.',
      'Active squawk checked against the transponder.',
      'One click swaps to the next frequency when ATC asks.',
    ],
    bullets: [
      'Same labels and order as the in-sim panel.',
      'Active squawk is checked against the transponder.',
      'One click swaps to the next frequency when ATC asks.',
    ],
  },
  {
    code: 'SP', group: 'Briefing', title: 'Kneeboard',
    brief: 'ATIS letters, gate, altimeter and transponder in flight.',
    shot: null,
    reads: ['ATIS letters, gate, altimeter and transponder.'],
    shows: [
      'A quick-reference scratchpad pinned while you fly.',
      'Items reorder freely; notes persist for each flight.',
    ],
    bullets: [
      'Quick reference scratchpad pinned while you fly.',
      'Reorder items freely. Notes persist for each flight.',
      'A compact panel that reads well at small font.',
    ],
  },
  {
    code: 'PRC', group: 'Briefing', title: 'Procedures',
    brief: 'Normal and non-normal checklists and SOPs.',
    shot: null,
    reads: ['The active aircraft checklist index.'],
    shows: [
      'Normal and non-normal checklists and QRH items.',
      'Tracks which steps are complete.',
    ],
    bullets: [
      'Checklists indexed to the active aircraft.',
      'QRH items for non-normal conditions.',
      'Tracks which steps are complete.',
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
        description="Free cockpit ops suite for MSFS 2020 and 2024: VATSIM FIDS, Dispatch, Flight Watch, Black Box replay, RAAS, Ground Control and 16 modules in one app. Explore what each module reads and shows."
        path="/features"
      />

      <section className="page page--tight mx-page">
        <div className="container container--wide">
          <div className="page-head">
            <span className="eyebrow">Modules</span>
            <h1>Sixteen modules. One app on your PC.</h1>
            <p className="mx-count">16 modules · 6 groups · 9 real screens</p>
            <p className="lead">
              One OPS ROOM process shares telemetry, the dispatch board and the local flight
              database across every module. Pick a module to see what it reads and what the
              pilot sees.
            </p>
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
              <p className="mx-rail-hint">Pick a module. Its panel and details open below.</p>
              {GROUPS.map((group) => {
                const items = MODULES.filter((m) => m.group === group);
                return (
                  <div key={group} className="mx-group">
                    <div className="mx-group-head">
                      <span>{group}</span>
                      <span className="mx-group-count">{items.length}</span>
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
                          <span className="mx-tab-code">{m.code}</span>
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
                <div className="mx-kicker">
                  <span className="mx-kicker-code">{mod.code}</span>
                  <span>{mod.group}</span>
                  <span className="pill pill--ok">Free</span>
                </div>
                <h2>{mod.title}</h2>
                <p className="mx-brief">{mod.brief}</p>
              </div>

              <div className="mx-detail-body">
                <div className="mx-facts">
                  <div>
                    <h3>Reads from the sim</h3>
                    <Points items={mod.reads} />
                  </div>
                  <div>
                    <h3>What the pilot sees</h3>
                    <Points items={mod.shows} />
                  </div>
                </div>

                {mod.shot ? (
                  <figure className="mx-figure">
                    <img
                      src={`/screenshots/webp/${mod.shot.file.replace(/\.png$/, '')}-800.webp`}
                      srcSet={`/screenshots/webp/${mod.shot.file.replace(/\.png$/, '')}-400.webp 400w, /screenshots/webp/${mod.shot.file.replace(/\.png$/, '')}-800.webp 800w, /screenshots/webp/${mod.shot.file.replace(/\.png$/, '')}-1600.webp 1600w`}
                      sizes="(max-width: 640px) calc(100vw - 50px), (max-width: 860px) calc(100vw - 70px), (max-width: 1100px) calc(100vw - 540px), (max-width: 1280px) calc(100vw - 628px), 735px"
                      alt={`OPS ROOM ${mod.title} panel`}
                      width="1600"
                      height="1000"
                      loading="lazy"
                      decoding="async"
                    />
                    <figcaption>{mod.title} panel. Real OPS ROOM screen.</figcaption>
                  </figure>
                ) : (
                  <div className="mx-signal">
                    <span className="mx-signal-code">{mod.code}</span>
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
            <div>
              <span className="eyebrow">Free</span>
              <h2>All sixteen modules are free.</h2>
            </div>
            <div className="mx-close-copy">
              <p>
                Every module on this page ships with the free app. Airline announcement packs and
                the Pro extras are on the Airline packs page. To see how the modules work together
                on one flight, read the flight story.
              </p>
              <div className="mx-close-links">
                <Link to="/airline-packs" className="text-link">Hear the airline packs <Arrow /></Link>
                <Link to="/flight" className="text-link">Follow one flight <Arrow /></Link>
                <Link to="/download" className="btn btn-secondary btn-sm">Download free</Link>
              </div>
            </div>
          </div>

          <div className="mx-close-screens">
            <p className="mx-close-label">Nine real module screens. Pick one to open its tab above.</p>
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
                        src={`/screenshots/webp/${m.shot.file.replace(/\.png$/, '')}-400.webp`}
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
        </div>
      </section>
    </>
  );
}
