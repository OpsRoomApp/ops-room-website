import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import { SIMS, XPLANE_LINE } from '../data/proOffer.js';
import { useProPage } from '../hooks/useProPage.js';
import './features.css';

/*
 * Modules explorer.
 * Every module that ships in the app, grouped as a system. Pick a group or a
 * module to see its real screen (when one is published), what it reads from
 * the sim and what the pilot sees. No module is invented, no screenshot is mocked.
 */

const MODULES = [
  {
    code: 'FIDS', group: 'Operations', title: 'VATSIM FIDS',
    brief: 'Live airport departures and arrivals from VATSIM.',
    shot: { file: 'fids-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'dispatch-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'briefing-098.png', w: 1600, h: 1000 },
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
    sim: 'MSFS only',
  },
  {
    code: 'AOC', group: 'Operations', title: 'Announcer',
    brief: 'Cabin voice announcements from sim events.',
    shot: { file: 'announcer-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'flight-watch-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'live-map-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'black-box-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'logbook-098.png', w: 1600, h: 1000 },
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
    shot: { file: 'streamer-098.png', w: 1600, h: 1000 },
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
  const { enabled: proEnabled } = useProPage();
  const [group, setGroup] = useState('All');
  const [active, setActive] = useState(MODULES[0].code);
  const visible = useMemo(
    () => (group === 'All' ? MODULES : MODULES.filter((m) => m.group === group)),
    [group],
  );
  const mod = MODULES.find((m) => m.code === active) || MODULES[0];
  const panelId = 'module-detail';

  const pickGroup = (g) => {
    setGroup(g);
    if (g !== 'All' && !MODULES.some((m) => m.code === active && m.group === g)) {
      const first = MODULES.find((m) => m.group === g);
      if (first) setActive(first.code);
    }
  };

  const select = (code, { scroll = false } = {}) => {
    setActive(code);
    if (scroll && typeof window !== 'undefined' && window.matchMedia('(max-width: 860px)').matches) {
      window.requestAnimationFrame(() => {
        document.getElementById(panelId)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
      });
    }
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
          <div className="mx-hero">
            <div className="mx-hero-copy">
              <p className="hero-eyebrow">Modules</p>
              <h1>16 modules. One app on your PC.</h1>
              <p className="lead">
                Every module shares one live data source, so dispatch, briefing, flight watch and the logbook all see the same flight.
              </p>
            </div>
            <ul className="sim-row mx-sims" aria-label="Supported simulators">
              {SIMS.map((sim) => (
                <li key={sim} className="sim-chip">
                  <span className="sim-chip-dot" aria-hidden="true" />
                  {sim}
                </li>
              ))}
            </ul>
          </div>

          {/* Group filter */}
          <div className="mx-filters" role="group" aria-label="Filter modules by group">
            {['All', ...GROUPS].map((g) => {
              const count = g === 'All' ? MODULES.length : MODULES.filter((m) => m.group === g).length;
              return (
                <button
                  key={g}
                  type="button"
                  className={`mx-filter${group === g ? ' is-active' : ''}`}
                  aria-pressed={group === g}
                  onClick={() => pickGroup(g)}
                >
                  {g}
                  <span className="mx-filter-count">{count}</span>
                </button>
              );
            })}
          </div>

          <div className="mx-explorer" id="explorer">
            <div className="mx-grid" role="list" aria-label="Modules">
              {visible.map((m) => (
                <button
                  key={m.code}
                  type="button"
                  role="listitem"
                  className={`mx-card${m.code === active ? ' is-active' : ''}`}
                  aria-pressed={m.code === active}
                  aria-controls={panelId}
                  onClick={() => select(m.code, { scroll: true })}
                >
                  <span className="mx-card-top">
                    <span className="mx-card-code">{m.code}</span>
                    <span className="mx-card-group">{m.group}</span>
                  </span>
                  <span className="mx-card-title">{m.title}</span>
                  <span className="mx-card-brief">{m.brief}</span>
                </button>
              ))}
            </div>

            <div
              id={panelId}
              className="mx-detail"
              role="region"
              aria-live="polite"
              aria-label={`${mod.title} module details`}
            >
              <div className="mx-detail-head">
                <div>
                  <span className="mx-detail-kicker">{mod.group} module</span>
                  <h2>{mod.title}</h2>
                </div>
                {mod.sim && <span className="pill pill--warn">{mod.sim}</span>}
              </div>
              <p className="mx-brief">{mod.brief}</p>

              <div className={mod.shot ? 'mx-detail-body' : 'mx-detail-body mx-detail-body--no-shot'}>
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

                {mod.shot && (
                  <figure className="mx-figure">
                    <img
                      src={shotWebp(mod.shot.file, 800)}
                      srcSet={shotWebpSet(mod.shot.file)}
                      sizes="(max-width: 640px) calc(100vw - 50px), (max-width: 860px) calc(100vw - 70px), (max-width: 1100px) 50vw, 640px"
                      alt={`OPS ROOM ${mod.title} panel`}
                      width={mod.shot.w}
                      height={mod.shot.h}
                      loading="lazy"
                      decoding="async"
                    />
                    <figcaption>Real OPS ROOM screen.</figcaption>
                  </figure>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section mx-close" id="all-modules">
        <div className="container container--wide">
          <div className="mx-close-grid">
            <div>
              <h2>Every VATSIM module is free.</h2>
              <p className="mx-close-note">{XPLANE_LINE} GSX Pro, the EFB app and the in-sim toolbar panel are MSFS only. X-Plane 12 has its own ground turnaround.</p>
            </div>
            <div className="mx-close-links">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <Link to={proEnabled ? '/pro' : '/#pro'} className="btn btn-secondary">{proEnabled ? 'Pro' : 'What Pro adds'}</Link>
              <Link to="/flight" className="text-link">Follow one flight <Arrow /></Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
