import { useMemo } from 'react';

/*
 * Top-down cabin deck for the home page, drawn with the same seat, aisle and
 * crew language as the OPS ROOM cabin view. Boarding passengers and crew move
 * on the aisle; reduced-motion stops the motion. No external assets.
 */

const ROWS = 9;
const SEATS = ['A', 'B', 'C', 'D', 'E', 'F'];

function seatTone(row) {
  if (row < 2) return 'business';
  if (row === 4) return 'exit';
  return 'economy';
}

export default function HomeCabinDeck() {
  const seats = useMemo(() => {
    const list = [];
    for (let r = 0; r < ROWS; r += 1) {
      for (let c = 0; c < SEATS.length; c += 1) {
        const aisleSide = c >= 3;
        const x = aisleSide ? 318 + (c - 3) * 37 : 106 + c * 37;
        list.push({ key: `${r}-${c}`, x: x + 3, y: 38 + r * 33, row: r, col: c, tone: seatTone(r) });
      }
    }
    return list;
  }, []);

  return (
    <div className="cabin-deck" role="img" aria-label="Top-down cabin deck with seats, cabin crew and boarding passengers">
      <svg viewBox="0 0 500 370" className="cabin-deck-svg" aria-hidden="true" focusable="false">
        <defs>
          <pattern id="deck-grid" width="22" height="22" patternUnits="userSpaceOnUse">
            <path d="M22 0H0V22" fill="none" stroke="rgba(160,190,225,.07)" strokeWidth="1" />
          </pattern>
        </defs>
        <rect x="0" y="0" width="500" height="370" fill="url(#deck-grid)" />
        <rect x="54" y="12" width="392" height="346" rx="62" fill="#08101a" stroke="rgba(160,190,225,.22)" strokeWidth="1.4" />
        <rect x="74" y="28" width="352" height="314" rx="46" fill="#0a131f" stroke="rgba(160,190,225,.12)" strokeWidth="1" />

        {/* Doors and exits */}
        <rect x="48" y="54" width="10" height="42" rx="3" fill="#58b7ff" opacity=".66" />
        <rect x="442" y="54" width="10" height="42" rx="3" fill="#58b7ff" opacity=".66" />
        <rect x="48" y="266" width="10" height="42" rx="3" fill="#58b7ff" opacity=".66" />
        <rect x="442" y="266" width="10" height="42" rx="3" fill="#58b7ff" opacity=".66" />
        <text x="85" y="32" fill="#7e90a8" fontSize="7.5" fontFamily="monospace" letterSpacing="1.4">COCKPIT</text>
        <text x="388" y="352" fill="#7e90a8" fontSize="7.5" fontFamily="monospace" letterSpacing="1.4">AFT GALLEY</text>

        {/* Aisle */}
        <rect x="250" y="28" width="50" height="314" fill="rgba(88,183,255,.055)" />
        <line x1="275" y1="34" x2="275" y2="336" stroke="rgba(160,190,225,.18)" strokeWidth="1" strokeDasharray="4 7" />

        {/* Exit row markers */}
        <rect x="250" y="164" width="50" height="19" rx="4" fill="rgba(63,191,133,.12)" stroke="rgba(63,191,133,.45)" />
        <text x="275" y="176.5" textAnchor="middle" fill="#7fe0b4" fontSize="7" fontFamily="monospace" letterSpacing="1">EXIT</text>

        {/* Seats */}
        {seats.map((s) => (
          <g key={s.key}>
            <rect
              x={s.x}
              y={s.y}
              width="27"
              height="24"
              rx="5"
              fill={s.tone === 'business' ? 'rgba(88,183,255,.15)' : s.tone === 'exit' ? 'rgba(63,191,133,.09)' : 'rgba(160,190,225,.075)'}
              stroke={s.tone === 'business' ? 'rgba(88,183,255,.5)' : s.tone === 'exit' ? 'rgba(63,191,133,.42)' : 'rgba(160,190,225,.23)'}
              strokeWidth="1"
            />
            <rect x={s.x + 4} y={s.y + 17} width="19" height="3.2" rx="1.5" fill={s.tone === 'business' ? '#58b7ff' : '#6d86a4'} opacity=".7" />
            <circle cx={s.x + 13.5} cy={s.y + 10} r="4.1" fill={s.tone === 'exit' ? '#7fcfae' : '#94abc8'} opacity=".42" />
          </g>
        ))}

        {/* Cabin crew at the doors and in the aisle */}
        <g className="cabin-crew cabin-crew--front">
          <circle cx="220" cy="52" r="6.4" fill="#58b7ff" />
          <circle cx="220" cy="52" r="10.5" fill="none" stroke="rgba(88,183,255,.45)" strokeWidth="1" />
        </g>
        <g className="cabin-crew cabin-crew--aft">
          <circle cx="282" cy="318" r="6.4" fill="#58b7ff" />
          <circle cx="282" cy="318" r="10.5" fill="none" stroke="rgba(88,183,255,.45)" strokeWidth="1" />
        </g>

        {/* Boarding passengers moving up the aisle */}
        <g className="cabin-pax cabin-pax--1">
          <circle cx="267" cy="326" r="4.8" fill="#d7e3f4" />
          <circle cx="267" cy="326" r="8" fill="none" stroke="rgba(215,227,244,.35)" strokeWidth=".9" />
        </g>
        <g className="cabin-pax cabin-pax--2">
          <circle cx="285" cy="332" r="4.4" fill="#9ec9ec" />
        </g>
        <g className="cabin-pax cabin-pax--3">
          <circle cx="274" cy="336" r="4.2" fill="#bfd5ea" />
        </g>

        {/* Crew walking aft */}
        <g className="cabin-pax cabin-pax--4">
          <circle cx="276" cy="230" r="4.6" fill="#58b7ff" />
        </g>
      </svg>
      <div className="cabin-deck-legend" aria-hidden="true">
        <span><i className="key key--pax" /> Passenger</span>
        <span><i className="key key--crew" /> Cabin crew</span>
        <span><i className="key key--exit" /> Exit row</span>
        <span className="cabin-deck-live"><i /> Boarding</span>
      </div>
    </div>
  );
}
