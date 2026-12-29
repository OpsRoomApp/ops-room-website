import { useState } from 'react';
import './career-ladder.css';

/*
 * Round 3: career ladder you can climb.
 * Every figure below is copied from the app source
 * (opsroom-app/source-dotnet/src/OpsRoom/Services/CareerService.cs, Ranks array,
 * round 0.85.0). Do not add, round or invent values here.
 */
const RANKS = [
  { id: 'cadet', name: 'Cadet', seat: 'First officer seat', stripes: 1, training: false, hours: 0, sectors: 0, rate: 60, band: 1, gate: false },
  { id: 'second_officer', name: 'Second Officer', seat: 'First officer seat', stripes: 2, training: false, hours: 10, sectors: 5, rate: 110, band: 2, gate: false },
  { id: 'first_officer', name: 'First Officer', seat: 'First officer seat', stripes: 3, training: false, hours: 40, sectors: 20, rate: 160, band: 3, gate: false },
  { id: 'senior_first_officer', name: 'Senior First Officer', seat: 'First officer seat', stripes: 3, training: false, hours: 120, sectors: 60, rate: 220, band: 4, gate: false },
  { id: 'captain', name: 'Captain', seat: 'Captain seat', stripes: 4, training: false, hours: 300, sectors: 150, rate: 300, band: 5, gate: true },
  { id: 'training_captain', name: 'Training Captain', seat: 'Captain seat', stripes: 4, training: true, hours: 500, sectors: 250, rate: 360, band: 6, gate: true },
  { id: 'check_captain', name: 'Check Captain', seat: 'Captain seat', stripes: 4, training: true, hours: 700, sectors: 350, rate: 420, band: 7, gate: true },
];

const MAX_HOURS = 700;
const QUALITY_GATE = 'Median landing under 300 fpm and no more than 1 unstable approach in the last 20 landings.';

function listNames(names) {
  if (names.length === 1) return names[0];
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

function Insignia({ stripes, training, large = false }) {
  return (
    <span className={`cl-insignia${large ? ' cl-insignia--lg' : ''}`} aria-hidden="true">
      <span className="cl-stripes">
        {Array.from({ length: stripes }, (_, i) => (
          <span key={i} className="cl-stripe" />
        ))}
      </span>
      {training ? <span className="cl-mark" /> : null}
    </span>
  );
}

export default function CareerLadder() {
  const [selectedId, setSelectedId] = useState(RANKS[0].id);
  const [hours, setHours] = useState(0);

  const selected = RANKS.find((r) => r.id === selectedId) || RANKS[0];
  const met = RANKS.filter((r) => hours >= r.hours);
  const nextLocked = RANKS.find((r) => hours < r.hours) || null;
  const metNames = listNames(met.map((r) => r.name));
  const statusLine = `At ${hours} h: ${metNames} ${met.length === 1 ? 'meets' : 'meet'} the hours gate.`;

  return (
    <section className="section home-career career-ladder" id="career-ladder" aria-labelledby="career-title">
      <div className="container">
        <div className="cl-head">
          <h2 id="career-title">Climb the career ladder.</h2>
          <p>Seven ranks, from Cadet to Check Captain. Every gate is a real app value.</p>
        </div>

        <div className="cl-panel">
          <ol className="cl-ladder" aria-label="Career ranks">
            {RANKS.map((rank) => {
              const isSelected = rank.id === selected.id;
              const isMet = hours >= rank.hours;
              const isNext = nextLocked !== null && rank.id === nextLocked.id;
              const badge = isMet ? 'Hours met' : isNext ? `${rank.hours - hours} h to go` : '';
              return (
                <li key={rank.id}>
                  <button
                    type="button"
                    className={`cl-step${isSelected ? ' is-selected' : ''}${isMet ? ' is-met' : ''}`}
                    aria-pressed={isSelected}
                    onClick={() => setSelectedId(rank.id)}
                  >
                    <Insignia stripes={rank.stripes} training={rank.training} />
                    <span className="cl-rank">
                      <span className="cl-rank-name">{rank.name}</span>
                      <span className="cl-rank-meta">
                        <span>{rank.hours} h gate</span>
                        <span className="cl-dot" aria-hidden="true">·</span>
                        <span>EUR {rank.rate} / block hour</span>
                      </span>
                    </span>
                    {badge ? (
                      <span className={`cl-badge${isMet ? ' cl-badge--met' : ' cl-badge--next'}`}>{badge}</span>
                    ) : null}
                  </button>
                </li>
              );
            })}
          </ol>

          <div className="cl-side">
            <div className="cl-detail" aria-live="polite">
              <div className="cl-detail-head">
                <Insignia stripes={selected.stripes} training={selected.training} large />
                <div>
                  <span className="cl-seat">{selected.seat}</span>
                  <h3>{selected.name}</h3>
                </div>
              </div>
              <dl className="cl-stats">
                <div>
                  <dt>Hours gate</dt>
                  <dd>{selected.hours} h</dd>
                </div>
                <div>
                  <dt>Sectors gate</dt>
                  <dd>{selected.sectors} sectors</dd>
                </div>
                <div>
                  <dt>Pay rate</dt>
                  <dd>EUR {selected.rate} <span className="cl-unit">/ block hour</span></dd>
                </div>
                <div>
                  <dt>Pay band</dt>
                  <dd>{selected.band} of 7</dd>
                </div>
                {selected.training ? (
                  <div className="cl-wide">
                    <dt>Insignia</dt>
                    <dd>4 stripes and training mark</dd>
                  </div>
                ) : null}
                {selected.gate ? (
                  <div className="cl-wide">
                    <dt>Command quality gate</dt>
                    <dd>{QUALITY_GATE}</dd>
                  </div>
                ) : null}
              </dl>
              <p className="cl-formula">
                Sector pay = block hours x rank rate x aircraft factor (0.90 to 1.20) x airline factor (0.95 to 1.15).
                Annual equivalent at 800 block hours.
              </p>
            </div>

            <div className="cl-climb">
              <div className="cl-climb-head">
                <label htmlFor="career-hours">Hours flown</label>
                <output htmlFor="career-hours" className="cl-hours">{hours} h</output>
              </div>
              <input
                id="career-hours"
                className="cl-range"
                type="range"
                min="0"
                max={MAX_HOURS}
                step="10"
                value={hours}
                aria-valuetext={`${hours} block hours`}
                onChange={(e) => setHours(Number(e.target.value))}
              />
              <div className="cl-rail" aria-hidden="true">
                {RANKS.map((rank) => (
                  <span
                    key={rank.id}
                    className={`cl-gate-tick${hours >= rank.hours ? ' is-met' : ''}`}
                    style={{ left: `${(rank.hours / MAX_HOURS) * 100}%` }}
                  />
                ))}
              </div>
              <div className="cl-rail-ends" aria-hidden="true">
                <span>0 h</span>
                <span>{MAX_HOURS} h</span>
              </div>
              <p className="cl-status" aria-live="polite">{statusLine}</p>
              <p className="cl-small">Hours gate only. Sectors and landing quality are checked in the app.</p>
            </div>
          </div>
        </div>

        <p className="cl-source">Sim-scale ladder from the app. Not real-world airline pay data.</p>
      </div>
    </section>
  );
}
