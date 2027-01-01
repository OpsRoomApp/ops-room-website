import { useEffect, useRef, useState } from 'react';
import './feature-moments.css';

const ROWS = 12;
const SEATS = ['A', 'B', 'C', 'D', 'E', 'F'];
const ALL_SEATS = Array.from({ length: ROWS }, (_, row) => SEATS.map((seat) => `${row + 1}${seat}`)).flat();

function stageFor(boarded) {
  if (boarded === 0) return 'Cabin is cold and dark';
  if (boarded >= ALL_SEATS.length) return 'All passengers are seated';
  return 'Boarding is in progress';
}

export default function CabinBoard() {
  const [boarded, setBoarded] = useState(() => new Set(['1A', '1B', '1C', '2A', '2B', '3A', '3B', '4A', '4B', '5A']));
  const timerRef = useRef(null);

  useEffect(() => () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
  }, []);

  const stop = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const toggleSeat = (seat) => {
    stop();
    setBoarded((prev) => {
      const next = new Set(prev);
      if (next.has(seat)) next.delete(seat);
      else next.add(seat);
      return next;
    });
  };

  const boardAll = () => {
    stop();
    let cursor = 0;
    timerRef.current = window.setInterval(() => {
      const seat = ALL_SEATS[cursor];
      cursor += 1;
      setBoarded((prev) => {
        if (prev.has(seat)) return prev;
        const next = new Set(prev);
        next.add(seat);
        return next;
      });
      if (cursor >= ALL_SEATS.length) stop();
    }, 32);
  };

  const reset = () => {
    stop();
    setBoarded(new Set());
  };

  const count = boarded.size;
  const stage = stageFor(count);
  const pct = Math.round((count / ALL_SEATS.length) * 100);

  return (
    <div className="fm-card fm-cabin" aria-label="Cabin boarding demo">
      <div className="fm-cabin-top">
        <div>
          <p className="fm-kicker">Cabin boarding stage demo</p>
          <p className="fm-cabin-stage" aria-live="polite">{stage}</p>
        </div>
        <div className="fm-cabin-actions">
          <button type="button" className="btn btn-primary btn-sm" onClick={boardAll}>Board the whole cabin</button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={reset}>Reset all cabin seats</button>
        </div>
      </div>

      <div className="fm-cabin-meter" aria-hidden="true"><span style={{ width: `${pct}%` }} /></div>
      <p className="fm-cabin-count" aria-live="polite">Current stage is {stage}. {count} of {ALL_SEATS.length} seats are occupied. Cabin is {pct}% full.</p>

      <div className="fm-cabin-wrap">
        <div className="fm-cabin-fuselage">
          <div className="fm-cabin-nose" aria-hidden="true" />
          <div className="fm-cabin-grid" role="group" aria-label="Cabin seats">
            {Array.from({ length: ROWS }, (_, rowIndex) => {
              const row = rowIndex + 1;
              return (
                <div className="fm-cabin-row" key={row}>
                  <span className="fm-cabin-rowlabel" data-row={row} aria-hidden="true" />
                  {SEATS.map((seat, seatIndex) => {
                    const id = `${row}${seat}`;
                    const filled = boarded.has(id);
                    return (
                      <span key={id} className={seatIndex === 3 ? 'fm-aisle-gap' : undefined}>
                        <button
                          type="button"
                          className={`fm-seat${filled ? ' is-filled' : ''}${seatIndex === 0 || seatIndex === 5 ? ' is-window' : ''}`}
                          aria-label={`Seat ${id}${filled ? ', occupied' : ', open'}`}
                          aria-pressed={filled}
                          onClick={() => toggleSeat(id)}
                        />
                      </span>
                    );
                  })}
                  <span className="fm-cabin-rowlabel" data-row={row} aria-hidden="true" />
                </div>
              );
            })}
          </div>
          <div className="fm-cabin-tail" aria-hidden="true" />
        </div>
        <div className="fm-cabin-legend" aria-hidden="true">
          <span><i className="fm-dot fm-dot--open" />Open seat</span>
          <span><i className="fm-dot fm-dot--filled" />Passenger</span>
          <span><i className="fm-dot fm-dot--crew" />Cabin crew</span>
        </div>
      </div>
    </div>
  );
}
