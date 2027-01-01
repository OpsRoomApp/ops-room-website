import { useEffect, useRef, useState } from 'react';
import './feature-moments.css';

const ITEMS = [
  { id: 'belts', label: 'Seat belt sign on' },
  { id: 'doors', label: 'Doors armed and cross checked' },
  { id: 'flaps', label: 'Flaps set for departure' },
  { id: 'trim', label: 'Trim set for takeoff' },
  { id: 'fms', label: 'Flight plan loaded in FMS' },
];

export default function ChecklistDemo() {
  const [done, setDone] = useState(() => new Set(['belts']));
  const timerRef = useRef(null);

  useEffect(() => () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
  }, []);

  const toggle = (id) => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    setDone((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const runAll = () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
    setDone(new Set());
    let index = 0;
    timerRef.current = window.setInterval(() => {
      if (index >= ITEMS.length) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
        return;
      }
      const id = ITEMS[index].id;
      index += 1;
      setDone((prev) => new Set(prev).add(id));
    }, 260);
  };

  const pct = Math.round((done.size / ITEMS.length) * 100);
  const complete = done.size === ITEMS.length;

  return (
    <div className="fm-card fm-checklist" aria-label="Checklist demo">
      <div className="fm-checklist-head">
        <div>
          <p className="fm-kicker">Before departure checklist items</p>
          <p className="fm-check-status" aria-live="polite">
            {complete ? 'All five checks are complete.' : `${done.size} of ${ITEMS.length} checks complete.`}
          </p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={runAll}>Run checks</button>
      </div>

      <div className="fm-meter" aria-hidden="true"><span style={{ width: `${pct}%` }} /></div>

      <ul className="fm-check-list">
        {ITEMS.map((item) => {
          const checked = done.has(item.id);
          return (
            <li key={item.id}>
              <button
                type="button"
                role="checkbox"
                aria-checked={checked}
                className={`fm-check-item${checked ? ' is-done' : ''}`}
                onClick={() => toggle(item.id)}
              >
                <span className="fm-check-box" aria-hidden="true">
                  <svg viewBox="0 0 16 16" width="12" height="12" fill="none">
                    <path d="M3.2 8.2 6.4 11.3 12.8 4.7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <span>{item.label}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
