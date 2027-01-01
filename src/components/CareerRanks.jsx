import { useState } from 'react';
import './feature-moments.css';

const RANKS = [
  { id: 'cadet', name: 'Cadet', hours: 0, sectors: 0, rate: 60, stripes: 1 },
  { id: 'second_officer', name: 'Second Officer', hours: 10, sectors: 5, rate: 110, stripes: 2 },
  { id: 'first_officer', name: 'First Officer', hours: 40, sectors: 20, rate: 160, stripes: 3 },
  { id: 'senior_first_officer', name: 'Senior First Officer', hours: 120, sectors: 60, rate: 220, stripes: 3 },
  { id: 'captain', name: 'Captain', hours: 300, sectors: 150, rate: 300, stripes: 4 },
  { id: 'training_captain', name: 'Training Captain', hours: 500, sectors: 250, rate: 360, stripes: 4 },
  { id: 'check_captain', name: 'Check Captain', hours: 700, sectors: 350, rate: 420, stripes: 4 },
];

const MAX_HOURS = 700;

export default function CareerRanks() {
  const [hours, setHours] = useState(120);
  const [selectedId, setSelectedId] = useState('first_officer');
  const selected = RANKS.find((rank) => rank.id === selectedId) || RANKS[0];
  const current = [...RANKS].reverse().find((rank) => hours >= rank.hours) || RANKS[0];

  return (
    <div className="fm-card fm-career" aria-label="Career rank demo">
      <div className="fm-career-top">
        <div className="fm-career-stripes" aria-hidden="true">
          {Array.from({ length: current.stripes }, (_, index) => <i key={index} />)}
        </div>
        <div>
          <p className="fm-kicker">Current career rank level</p>
          <p className="fm-career-rank" aria-live="polite">{current.name}</p>
        </div>
        <span className="fm-career-pill">Sector count {current.sectors}</span>
      </div>

      <ol className="fm-rank-list" aria-label="Career ranks">
        {RANKS.map((rank) => {
          const met = hours >= rank.hours;
          return (
            <li key={rank.id}>
              <button
                type="button"
                className={`fm-rank-row${rank.id === selectedId ? ' is-selected' : ''}${met ? ' is-met' : ''}`}
                aria-pressed={rank.id === selectedId}
                onClick={() => setSelectedId(rank.id)}
              >
                <span className="fm-rank-name">{rank.name}</span>
                <span className="fm-rank-gate">{rank.hours} h gate, EUR {rank.rate} per block hour</span>
                <span className="fm-rank-state">{met ? 'Unlocked' : `${rank.hours - hours} h to go`}</span>
              </button>
            </li>
          );
        })}
      </ol>

      <div className="fm-career-slider">
        <div className="fm-career-slider-head">
          <label htmlFor="fm-career-hours">Hours flown</label>
          <output htmlFor="fm-career-hours">{hours} h</output>
        </div>
        <input
          id="fm-career-hours"
          type="range"
          min="0"
          max={MAX_HOURS}
          step="10"
          value={hours}
          onChange={(event) => {
            const nextHours = Number(event.target.value);
            setHours(nextHours);
            const nextRank = [...RANKS].reverse().find((rank) => nextHours >= rank.hours) || RANKS[0];
            setSelectedId(nextRank.id);
          }}
        />
      </div>

      <p className="fm-career-detail" aria-live="polite">
        You are viewing {selected.name}. Hours gate is {selected.hours} hours. Sector gate is {selected.sectors} sectors. Pay is EUR {selected.rate} per block hour.
      </p>
    </div>
  );
}
