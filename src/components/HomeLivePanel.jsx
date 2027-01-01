import { useRef, useState } from 'react';
import VatsimFIDS from './VatsimFIDS.jsx';
import StatusBoardMini from './StatusBoardMini.jsx';
import CommunityMap from './CommunityMap.jsx';

/* Hero live panel: three moving views of the real app. VATSIM FIDS uses the
   live VATSIM feed. Status Board uses the recorded sample flights with a live
   UTC clock. Live Map uses the community feed, and falls back to labelled
   recorded sample flights when the feed is empty or cannot run locally. */

const SAMPLE_FLIGHTS = [
  {
    discord_id: 'sample-dlh400',
    callsign: 'DLH400',
    origin: 'EDDF',
    destination: 'KJFK',
    aircraft: 'A350-900',
    phase: 'CRUISE',
    altitude_ft: 37000,
    ground_speed_kts: 486,
    heading: 295,
    latitude: 52.4,
    longitude: -38.2,
    route: [[50.03, 8.56], [53.2, -12], [53.8, -34], [51.4, -55], [44.6, -69], [40.64, -73.78]],
  },
  {
    discord_id: 'sample-baw117',
    callsign: 'BAW117',
    origin: 'EGLL',
    destination: 'KJFK',
    aircraft: 'B777-300ER',
    phase: 'CRUISE',
    altitude_ft: 36000,
    ground_speed_kts: 478,
    heading: 288,
    latitude: 50.8,
    longitude: -42.5,
    route: [[51.47, -0.45], [52.4, -16], [52.7, -38], [50.2, -57], [43.9, -70], [40.64, -73.78]],
  },
  {
    discord_id: 'sample-klm1007',
    callsign: 'KLM1007',
    origin: 'EHAM',
    destination: 'EGLL',
    aircraft: 'E195-E2',
    phase: 'DESCENT',
    altitude_ft: 1200,
    ground_speed_kts: 142,
    heading: 245,
    latitude: 51.58,
    longitude: 0.9,
    route: [[52.31, 4.76], [52.0, 3.2], [51.7, 1.6], [51.47, -0.45]],
  },
];

const TABS = [
  { id: 'fids', label: 'VATSIM FIDS' },
  { id: 'status', label: 'Status Board' },
  { id: 'map', label: 'Live Map' },
];

export default function HomeLivePanel() {
  const [tab, setTab] = useState('fids');
  const tabRefs = useRef([]);

  const onTabKey = (event, index) => {
    let next = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = (index + 1) % TABS.length;
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = (index - 1 + TABS.length) % TABS.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = TABS.length - 1;
    if (next === null) return;
    event.preventDefault();
    setTab(TABS[next].id);
    tabRefs.current[next]?.focus();
  };

  return (
    <section className="home-live" aria-label="Live app panel">
      <div className="home-live-head">
        <div className="home-live-brand">
          <span className="home-live-pulse" aria-hidden="true" />
          OPS ROOM <span>/</span> Live panel
        </div>
        <div className="home-live-tabs" role="tablist" aria-label="Live panel views">
          {TABS.map((t, i) => (
            <button
              key={t.id}
              ref={(el) => { tabRefs.current[i] = el; }}
              type="button"
              role="tab"
              id={`home-live-tab-${t.id}`}
              aria-selected={tab === t.id}
              aria-controls="home-live-view"
              tabIndex={tab === t.id ? 0 : -1}
              className={`home-live-tab${tab === t.id ? ' is-active' : ''}`}
              onClick={() => setTab(t.id)}
              onKeyDown={(e) => onTabKey(e, i)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div
        className="home-live-stage"
        id="home-live-view"
        role="tabpanel"
        aria-labelledby={`home-live-tab-${tab}`}
      >
        {tab === 'fids' ? (
          <div className="home-live-fids">
            <VatsimFIDS defaultAirport="EGLL" compact maxRows={10} />
          </div>
        ) : null}
        {tab === 'status' ? (
          <div className="home-live-status">
            <p className="home-live-caption">Recorded sample flights · 30 Dec 2026 · live UTC clock</p>
            <StatusBoardMini />
          </div>
        ) : null}
        {tab === 'map' ? (
          <div className="home-live-map">
            <CommunityMap sampleFlights={SAMPLE_FLIGHTS} />
          </div>
        ) : null}
      </div>

      <div className="home-live-foot">
        <span>Live feeds and recorded sample flights from OPS ROOM 0.99</span>
        <span className="home-live-foot-tag">MSFS 2020 · MSFS 2024 · X-Plane 12</span>
      </div>
    </section>
  );
}
