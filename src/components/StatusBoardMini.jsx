import { useCallback, useEffect, useRef, useState } from 'react';
import './status-board-mini.css';

/*
 * Live mini status board for the home hero.
 * Three sample flights are built into the bundle; nothing is fetched.
 * The clock is real UTC time. The board steps to the next sample flight
 * every 7 seconds and steps the sequence ticker every 2.4 seconds.
 */

const FLIGHTS = [
  {
    id: 'dlh400',
    flight: 'DLH 400',
    airline: 'Lufthansa',
    aircraft: 'Airbus A350-900',
    from: { iata: 'FRA', city: 'Frankfurt', time: '13:20' },
    to: { iata: 'JFK', city: 'New York', time: '21:55' },
    status: 'En route',
    tone: 'enroute',
    progress: 58,
    altitude: 'FL370',
    speed: '486 kt',
    stand: 'B44',
    steps: ['Top of climb', 'Cruise flight level 370', 'Position report sent', 'Descent planning'],
  },
  {
    id: 'baw117',
    flight: 'BAW 117',
    airline: 'British Airways',
    aircraft: 'Boeing 777-300ER',
    from: { iata: 'LHR', city: 'London', time: '14:05' },
    to: { iata: 'JFK', city: 'New York', time: '21:50' },
    status: 'Boarding',
    tone: 'boarding',
    progress: 6,
    altitude: 'Ground',
    speed: '0 kt',
    stand: 'A12',
    steps: ['Aircraft on stand', 'Doors closed', 'Boarding complete', 'Load sheet received'],
  },
  {
    id: 'klm1007',
    flight: 'KLM 1007',
    airline: 'KLM',
    aircraft: 'Embraer 195-E2',
    from: { iata: 'AMS', city: 'Amsterdam', time: '13:05' },
    to: { iata: 'LHR', city: 'London', time: '14:20' },
    status: 'Landing',
    tone: 'landing',
    progress: 94,
    altitude: '1,200 ft',
    speed: '142 kt',
    stand: 'D6',
    steps: ['Descent started', 'Approach clearance', 'Gear down', 'Runway 27L in sight'],
  },
];

const TICKS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
const SWITCH_MS = 7000;
const STEP_MS = 2400;

function utcClock() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
}

export default function StatusBoardMini() {
  const [active, setActive] = useState(0);
  const [clock, setClock] = useState('--:--:--');
  const [bar, setBar] = useState(FLIGHTS[0].progress);
  const [step, setStep] = useState(0);
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(false);

  const tabRefs = useRef([]);
  const pausedRef = useRef(false);
  const skipOnceRef = useRef(false);

  const flight = FLIGHTS[active];

  /* Live UTC clock. Placeholder on the server and first paint. */
  useEffect(() => {
    setClock(utcClock());
    const timer = setInterval(() => setClock(utcClock()), 1000);
    return () => clearInterval(timer);
  }, []);

  /* Reduced motion: no auto advance, no ticker stepping, no CSS animation. */
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const apply = () => setReduced(mq.matches);
    apply();
    if (mq.addEventListener) mq.addEventListener('change', apply);
    else mq.addListener(apply);
    return () => {
      if (mq.removeEventListener) mq.removeEventListener('change', apply);
      else mq.removeListener(apply);
    };
  }, []);

  /* Auto switch every 7 seconds. A manual pick pauses one cycle. */
  useEffect(() => {
    if (reduced) return undefined;
    const timer = setInterval(() => {
      if (pausedRef.current) return;
      if (skipOnceRef.current) {
        skipOnceRef.current = false;
        return;
      }
      setActive((i) => (i + 1) % FLIGHTS.length);
    }, SWITCH_MS);
    return () => clearInterval(timer);
  }, [reduced]);

  /* Sequence ticker steps every 2.4 seconds and restarts on a new flight. */
  useEffect(() => {
    setStep(0);
  }, [active]);

  useEffect(() => {
    if (reduced || paused) return undefined;
    const timer = setInterval(() => {
      setStep((s) => (s + 1) % FLIGHTS[active].steps.length);
    }, STEP_MS);
    return () => clearInterval(timer);
  }, [active, reduced, paused]);

  /* Restart the progress track from the start of the route on each switch. */
  useEffect(() => {
    setBar(0);
    const timer = setTimeout(() => setBar(FLIGHTS[active].progress), 50);
    return () => clearTimeout(timer);
  }, [active]);

  const select = useCallback((index, manual) => {
    if (manual) skipOnceRef.current = true;
    setActive((current) => (index === current ? current : index));
  }, []);

  const onTabKey = (event, index) => {
    let next = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = (index + 1) % FLIGHTS.length;
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = (index - 1 + FLIGHTS.length) % FLIGHTS.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = FLIGHTS.length - 1;
    if (next === null) return;
    event.preventDefault();
    select(next, true);
    const el = tabRefs.current[next];
    if (el) el.focus();
  };

  const onMouseEnter = () => {
    pausedRef.current = true;
    setPaused(true);
  };
  const onMouseLeave = () => {
    pausedRef.current = false;
    setPaused(false);
  };
  const onFocus = () => {
    pausedRef.current = true;
    setPaused(true);
  };
  const onBlur = (event) => {
    if (event.currentTarget.contains(event.relatedTarget)) return;
    pausedRef.current = false;
    setPaused(false);
  };

  const from = flight.from;
  const to = flight.to;

  return (
    <div
      className={`sb-mini${paused ? ' is-paused' : ''}`}
      role="region"
      aria-label="Sample flight status board"
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
      onFocus={onFocus}
      onBlur={onBlur}
    >
      <div className="sb-mini-top">
        <span className="sb-mini-demo">
          <span className="sb-mini-dot" aria-hidden="true" />
          Sample flights
        </span>

        <div className="sb-mini-tabs" role="tablist" aria-label="Sample flights">
          {FLIGHTS.map((f, i) => (
            <button
              key={f.id}
              type="button"
              role="tab"
              id={`sb-mini-tab-${f.id}`}
              aria-selected={i === active}
              aria-controls="sb-mini-panel"
              tabIndex={i === active ? 0 : -1}
              className="sb-mini-tab"
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              onClick={() => select(i, true)}
              onKeyDown={(e) => onTabKey(e, i)}
            >
              {f.flight}
            </button>
          ))}
        </div>

        <span className="sb-mini-clock">
          <span className="sb-mini-clock-time">{clock}</span>
          <span className="sb-mini-clock-label">UTC</span>
        </span>
      </div>

      <div
        className="sb-mini-main"
        id="sb-mini-panel"
        role="tabpanel"
        aria-labelledby={`sb-mini-tab-${flight.id}`}
        aria-live="polite"
        aria-atomic="true"
      >
        <div className="sb-mini-id">
          <span className="sb-mini-flight">{flight.flight}</span>
          <span className="sb-mini-airline">
            {flight.airline}, {flight.aircraft}
          </span>
        </div>

        <div className="sb-mini-route">
          <div className="sb-mini-ends">
            <span className="sb-mini-end">
              <span className="sb-mini-iata">{from.iata}</span>
              <span className="sb-mini-city">{from.city}</span>
              <span className="sb-mini-time">{from.time}</span>
            </span>
            <span className="sb-mini-end sb-mini-end--to">
              <span className="sb-mini-time">{to.time}</span>
              <span className="sb-mini-city">{to.city}</span>
              <span className="sb-mini-iata">{to.iata}</span>
            </span>
          </div>
          <div className="sb-mini-track" aria-hidden="true">
            <div className="sb-mini-track-inner">
              <span className="sb-mini-rail" />
              <span className="sb-mini-fill" style={{ width: `${bar}%` }} />
              {TICKS.map((p) => (
                <span
                  key={p}
                  className={`sb-mini-tick${p <= bar ? ' is-past' : ''}${p % 20 === 0 ? ' is-major' : ''}`}
                  style={{ left: `${p}%` }}
                />
              ))}
              <span className="sb-mini-plane" style={{ left: `${bar}%` }}>
                <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true" focusable="false">
                  <path
                    d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z"
                    fill="currentColor"
                    transform="rotate(90 12 12)"
                  />
                </svg>
              </span>
            </div>
          </div>
        </div>

        <dl className="sb-mini-metrics">
          <div className="sb-mini-metric">
            <dt>Status</dt>
            <dd className={`sb-mini-state sb-mini-state--${flight.tone}`}>
              <span className="sb-mini-state-dot" aria-hidden="true" />
              {flight.status}
            </dd>
          </div>
          <div className="sb-mini-metric">
            <dt>Altitude</dt>
            <dd>{flight.altitude}</dd>
          </div>
          <div className="sb-mini-metric">
            <dt>Speed</dt>
            <dd>{flight.speed}</dd>
          </div>
          <div className="sb-mini-metric">
            <dt>Stand</dt>
            <dd>{flight.stand}</dd>
          </div>
        </dl>
      </div>

      <ul className="sb-mini-ticker" aria-hidden="true">
        {flight.steps.map((label, i) => (
          <li
            key={label}
            className={`sb-mini-step${i < step ? ' is-done' : ''}${i === step ? ' is-current' : ''}`}
          >
            <span className="sb-mini-step-dot" />
            {label}
          </li>
        ))}
      </ul>
    </div>
  );
}
