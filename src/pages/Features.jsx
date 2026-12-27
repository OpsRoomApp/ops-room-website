import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { PACK_COUNT } from '../data/packs.js';
import './features.css';

const MODULES = [
  {
    code: 'FIDS', group: 'Operations', title: 'VATSIM FIDS',
    brief: 'Live airport departures and arrivals from the VATSIM network.',
    bullets: [
      'Search any ICAO to read departures, arrivals and prefiles.',
      'ATIS summary and METAR in the same view.',
      'The view updates as the VATSIM feed refreshes.',
    ],
  },
  {
    code: 'DSP', group: 'Operations', title: 'Dispatch',
    brief: 'Pre-flight route selection, fuel planning and a signed OFP.',
    bullets: [
      'Routes are scored against your aircraft type and ATC.',
      'Pulls from your SimBrief identifiers.',
      'Cross-checks fuel, alternates and ATC sectors.',
    ],
  },
  {
    code: 'BRF', group: 'Operations', title: 'Briefing',
    brief: 'Signed flight briefing: charts, weather pack, route, METAR and TAF.',
    bullets: [
      'Reads SimBrief OFP HTML and text variants.',
      'ChartFox and Navigraph catalogues open inside OPS ROOM.',
      'The status pill shows when the briefing is signed.',
    ],
  },
  {
    code: 'GND', group: 'Operations', title: 'Ground Control',
    brief: 'GSX Pro coordination for boarding, fueling and pushback.',
    bullets: [
      'Runs GSX Pro menus from inside OPS ROOM.',
      'Logs boarding, fueling and pushback time against ETD.',
      'Updates the OFP ETD with the real ground time.',
    ],
  },
  {
    code: 'AOC', group: 'Operations', title: 'Announcer',
    brief: 'Cabin-style voice announcements from sim events.',
    bullets: [
      'Boarding, safety, taxi, takeoff, after takeoff, descent and arrival.',
      'Volume follows the camera distance, so PA cues sound like the cabin.',
      'Switch on in Settings. No per-aircraft setup is needed.',
    ],
  },
  {
    code: 'WTC', group: 'Watch', title: 'Flight Watch',
    brief: 'Live aircraft telemetry over WebSocket, phase changes and uplink state.',
    bullets: [
      'Reports phase changes STD, TAXOUT, RWY, CRZ, DSC and ARR.',
      'Compares planned and actual fuel burn.',
      'Flags unstable approaches on the same tick.',
    ],
  },
  {
    code: 'RAAS', group: 'Watch', title: 'Runway Awareness',
    brief: 'Aural warnings for runway incursion and approach hazards.',
    bullets: [
      'Reads runway state from the simulator.',
      'Plays the same RAAS cues used on real airliners.',
      'Approaching, on runway, hold short, opposite-direction traffic.',
    ],
  },
  {
    code: 'MAP', group: 'Watch', title: 'Live Map',
    brief: 'Ownship, VATSIM traffic, navaids, airways and airspaces.',
    bullets: [
      'Layer toggles for traffic, navaids, airways and airspaces.',
      'Click a traffic flight to target it with the in-sim camera.',
      'Shows your route against the active OFP.',
    ],
  },
  {
    code: 'BBX', group: 'Recording', title: 'Black Box',
    brief: 'Continuous flight recorder with scrubbable replay.',
    bullets: [
      'Captures 60+ parameters every cycle.',
      'Hard-landing markers and overspeed flags on the timeline.',
      'Exports a portable .opsroom bundle for debrief.',
    ],
  },
  {
    code: 'LOC', group: 'Recording', title: 'Logbook',
    brief: 'Automatic flight logbook with stats and PDF export.',
    bullets: [
      'Every flight: route, aircraft, time, fuel, landings and PIREP.',
      'Stats roll up per type, per month and per destination.',
      'Per-flight PDF and CSV export.',
    ],
  },
  {
    code: 'ANL', group: 'Analysis', title: 'Flight Analysis',
    brief: 'Landing grade, taxi time, fuel efficiency and active PIREP filing.',
    bullets: [
      'Grades touchdown vertical speed, G-force and centreline.',
      'Compares planned and actual fuel burn.',
      'Builds structured PIREPs and submits them to VATSIM.',
    ],
  },
  {
    code: 'OBS', group: 'Analysis', title: 'OBS Tools',
    brief: 'Streaming overlays and brand artwork for cockpit recording.',
    bullets: [
      'Custom logo, airline branding and status badges.',
      'Pulls your airline branding from your SimBrief identifier.',
      'Side-pinned overlay that stays clear of sim controls.',
    ],
  },
  {
    code: 'DAT', group: 'Comms', title: 'CPDLC Datalink',
    brief: 'Controller-pilot data link over the Hoppie network.',
    bullets: [
      'Uplink and downlink messages on the live callsign.',
      'A history of every exchange in the terminal style.',
      'Shows the upstream return code when a message fails.',
    ],
  },
  {
    code: 'NET', group: 'Comms', title: 'Network / Comms',
    brief: 'Discrete ATC frequencies, swap and squawk state.',
    bullets: [
      'Same labels and order as the in-sim panel.',
      'Active squawk is checked against the transponder.',
      'One click swaps to the next frequency when ATC asks.',
    ],
  },
  {
    code: 'SP', group: 'Briefing', title: 'Kneeboard',
    brief: 'ATIS letters, gate, altimeter and transponder in flight.',
    bullets: [
      'Quick reference scratchpad pinned while you fly.',
      'Reorder items freely. Notes persist for each flight.',
      'A compact panel that reads well at small font.',
    ],
  },
  {
    code: 'PRC', group: 'Briefing', title: 'Procedures',
    brief: 'Normal and non-normal checklists and SOPs.',
    bullets: [
      'Checklists indexed to the active aircraft.',
      'QRH items for non-normal conditions.',
      'Tracks which steps are complete.',
    ],
  },
];

const GROUPS = ['Operations', 'Watch', 'Recording', 'Analysis', 'Comms', 'Briefing'];

const METAR_AIRPORTS = [
  { icao: 'EGLL', name: 'London Heathrow' },
  { icao: 'KORD', name: "Chicago O'Hare" },
  { icao: 'EHAM', name: 'Amsterdam Schiphol' },
  { icao: 'RJTT', name: 'Tokyo Haneda' },
];

function MetarStrip() {
  const [metars, setMetars] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let alive = true;
    const load = () => {
      Promise.all(
        METAR_AIRPORTS.map((a) =>
          fetch(`https://metar.vatsim.net/metar.php?id=${a.icao}`)
            .then((res) => (res.ok ? res.text() : null))
            .catch(() => null)
        )
      ).then((results) => {
        if (!alive) return;
        const next = {};
        METAR_AIRPORTS.forEach((a, i) => {
          const raw = (results[i] || '').trim();
          next[a.icao] = raw || null;
        });
        setMetars(next);
        setLoading(false);
      }).catch((err) => {
        if (!alive) return;
        setError(err.message);
        setLoading(false);
      });
    };
    load();
    const id = setInterval(load, 300000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  return (
    <div className="metar-strip">
      {METAR_AIRPORTS.map((a) => (
        <div key={a.icao} className="metar-row">
          <div className="metar-head">
            <span className="metar-icao">{a.icao}</span>
            <span className="metar-name">{a.name}</span>
          </div>
          <code className="metar-text">
            {loading ? 'Loading METAR…' : error ? 'Unavailable' : metars[a.icao] || 'No METAR'}
          </code>
        </div>
      ))}
    </div>
  );
}

function ProBlock() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (alive) setOn(Boolean(d && d.enabled === true)); })
      .catch(() => {});
    return () => { alive = false; };
  }, []);
  if (!on) return null;
  return (
    <aside className="modules-pro">
      <div>
        <h3>OPS ROOM Pro</h3>
        <p>
          Pro adds realistic first officer and cabin voices, {PACK_COUNT} airline announcement packs,
          a pilot career with schedules, pay and rank, and a cloud logbook with a live page.
          The free app stays free.
        </p>
      </div>
      <Link to="/pro" className="btn btn-secondary btn-sm">See what Pro adds</Link>
    </aside>
  );
}

export default function Features() {
  return (
    <>
      <SEO
        title={PAGE_TITLES.features}
        description="Free cockpit ops suite for MSFS 2020 and 2024: VATSIM FIDS, Dispatch, Flight Watch, Black Box replay, RAAS, Ground Control and 16 modules in one app."
        path="/features"
      />

      <section className="page page--tight features-head">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Modules</span>
            <h1>Sixteen modules. One app on your PC.</h1>
            <p className="lead">
              Everything for dispatch, flight watch, recording and ground work runs in one
              OPS ROOM process. The modules share telemetry, the dispatch board and the local
              flight database. Every VATSIM module is free.
            </p>
          </div>

          <div className="modules-at-a-glance">
            {GROUPS.map((g) => (
              <a key={g} href={`#${g.toLowerCase()}`} className="modules-jump">
                <span>{g}</span>
                <span className="modules-jump-count">
                  {MODULES.filter((m) => m.group === g).length}
                </span>
              </a>
            ))}
          </div>
        </div>
      </section>

      <section className="section section--flush modules-index">
        <div className="container">
          <div className="modules-layout">
            {GROUPS.map((group) => (
              <div key={group} id={group.toLowerCase()} className="modules-group">
                <h2 className="modules-group-title">{group}</h2>
                <div className="modules-rows">
                  {MODULES.filter((m) => m.group === group).map((m) => (
                    <article key={m.code} className="module-row">
                      <div className="module-row-id">
                        <span className="module-code">{m.code}</span>
                      </div>
                      <div className="module-row-main">
                        <h3>{m.title}</h3>
                        <p className="module-row-brief">{m.brief}</p>
                        <ul className="module-bullets">
                          {m.bullets.map((b) => <li key={b}>{b}</li>)}
                        </ul>
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="split modules-pro-split">
            <div>
              <span className="eyebrow">Free and Pro</span>
              <h2>The free app is not a trial.</h2>
            </div>
            <div className="prose">
              <p>
                Every VATSIM feature, every flight recording tool and the local announcer voices
                stay free. Pro is one optional licence for the extras: realistic officer and
                cabin voices, {PACK_COUNT} airline announcement packs, a pilot career, and a cloud
                logbook with a live page.
              </p>
            </div>
          </div>
          <ProBlock />
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="eyebrow">Live METAR</span>
            <h2>Current METAR at four airports.</h2>
            <p>Live data from VATSIM. It refreshes every 5 minutes.</p>
          </div>
          <MetarStrip />
        </div>
      </section>
    </>
  );
}
