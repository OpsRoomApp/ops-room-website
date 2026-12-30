import { useEffect, useMemo, useRef, useState } from 'react';

/*
 * Top-down cabin deck for the home page, drawn to match the OPS ROOM Pro
 * cabin view. A320 3-3 (30 rows) and B777 3-4-3 (42 rows), from the app
 * layout data. Boarding walk 0.86 s per step, crew 0.78 s, trolley service
 * at cruise. 12 fps cap, paused off screen and under reduced motion.
 */

const PAX_STEP = 0.86;
const CREW_STEP = 0.78;
const FRAME_MS = 84;

const LAYOUTS = {
  A320: {
    code: 'A320', rows: 30, letters: 'ABCDEF', aislesAt: [3],
    classes: { first: 3, business: 5, premium: 2, economy: 20 }, capacity: 180,
  },
  B777: {
    code: 'B777', rows: 42, letters: 'ABCDEFGHJK', aislesAt: [3, 7],
    classes: { first: 2, business: 9, premium: 3, economy: 28 }, capacity: 420,
  },
};

const TYPES = ['A320', 'B777'];

export function buildModel(code) {
  const L = LAYOUTS[code];
  const letters = L.letters.split('');
  const bands = [];
  let li = 0;
  for (let b = 0; b < letters.length + L.aislesAt.length; b += 1) {
    if (L.aislesAt.includes(b)) bands.push({ kind: 'aisle' });
    else { bands.push({ kind: 'letter', letter: letters[li] }); li += 1; }
  }
  const aisleBands = bands.map((b, i) => (b.kind === 'aisle' ? i : -1)).filter((i) => i >= 0);
  const letterBand = {};
  bands.forEach((b, i) => { if (b.kind === 'letter') letterBand[b.letter] = i; });
  const clsOf = {};
  let rr = 0;
  ['first', 'business', 'premium', 'economy'].forEach((c) => {
    for (let i = 0; i < L.classes[c]; i += 1) { clsOf[rr] = c; rr += 1; }
  });
  const nB = bands.length;
  const noseRows = 6;
  const tailRows = 9;
  const cols = noseRows + L.rows + tailRows;
  const W = 960;
  const padX = 34;
  const sx = (W - padX * 2) / cols;
  const xOf = (c) => padX + (c + 0.5) * sx;
  const colOfRow = (row) => noseRows - 1 + row;
  // Owner reference a320-outline.svg: viewBox 0 0 2000 700, centreline y=350,
  // straight sides x=200..1560 at y=290/410, nose tip x=20, tail end x=1908,
  // stub tips y=120/580. One uniform scale maps the straight hull onto the
  // cabin rows, so the outline keeps the exact reference shape.
  const rowLeft = xOf(noseRows - 1) - sx / 2;
  const rowRight = xOf(noseRows + L.rows - 1) + sx / 2;
  const k = (rowRight - rowLeft) / 1360;
  const fusH = 120 * k;
  const half = fusH / 2;
  const bandH = Math.max(2.6, (fusH - 8) / nB);
  const bayH = nB * bandH;
  const cy = Math.ceil(230 * k + 16);
  const H = cy * 2;
  const y0 = cy - bayH / 2;
  const yOf = (b) => y0 + (b + 0.5) * bandH;
  const x0 = padX;
  const x1 = W - padX;
  const top = cy - half;
  const bot = cy + half;
  const noseX = x0 + sx * noseRows;
  const tailX = x1 - sx * tailRows;
  const tx = (x) => +(rowLeft + (x - 200) * k).toFixed(2);
  const ty = (y) => +(cy + (y - 350) * k).toFixed(2);

  // Fuselage path from the owner's reference, straight sides x=200..1560,
  // long elliptical nose to x=20, tapered tail cone to the blunt end x=1908.
  const hull = [
    `M ${tx(200)},${ty(290)}`,
    `C ${tx(150)},${ty(292)} ${tx(90)},${ty(300)} ${tx(60)},${ty(320)}`,
    `C ${tx(34)},${ty(337)} ${tx(26)},${ty(345)} ${tx(20)},${ty(350)}`,
    `C ${tx(26)},${ty(355)} ${tx(34)},${ty(363)} ${tx(60)},${ty(380)}`,
    `C ${tx(90)},${ty(400)} ${tx(150)},${ty(408)} ${tx(200)},${ty(410)}`,
    `L ${tx(1560)},${ty(410)}`,
    `C ${tx(1650)},${ty(412)} ${tx(1740)},${ty(388)} ${tx(1840)},${ty(362)}`,
    `L ${tx(1908)},${ty(350)}`,
    `L ${tx(1840)},${ty(338)}`,
    `C ${tx(1740)},${ty(312)} ${tx(1650)},${ty(288)} ${tx(1560)},${ty(290)}`,
    'Z',
  ].join(' ');
  const tailTop = [[1660, 350], [1800, 238], [1870, 238], [1790, 350]].map((q) => `${tx(q[0])},${ty(q[1])}`).join(' ');
  const tailBot = [[1660, 350], [1800, 462], [1870, 462], [1790, 350]].map((q) => `${tx(q[0])},${ty(q[1])}`).join(' ');
  const stubTop = [[760, 292], [880, 120], [1010, 120], [1010, 132], [940, 292]].map((q) => `${tx(q[0])},${ty(q[1])}`).join(' ');
  const stubBot = [[760, 408], [880, 580], [1010, 580], [1010, 568], [940, 408]].map((q) => `${tx(q[0])},${ty(q[1])}`).join(' ');
  const pods = [[890, 176], [890, 494]].map((q) => ({
    x: tx(q[0]), y: ty(q[1]), w: +(86 * k).toFixed(2), h: +(30 * k).toFixed(2), rx: +(15 * k).toFixed(2),
  }));
  const stroke = +(6 * k).toFixed(2);

  const seats = [];
  for (let row = 0; row < L.rows; row += 1) {
    letters.forEach((lt) => {
      seats.push({
        id: `${row + 1}${lt}`, row, letter: lt, band: letterBand[lt], col: colOfRow(row),
        cls: clsOf[row] || 'economy', x: xOf(colOfRow(row)), y: yOf(letterBand[lt]),
      });
    });
  }

  const crossCol = code === 'A320' ? noseRows - 2 : noseRows - 2;
  const galleys = [
    { x: xOf(crossCol), y: top + 13 }, { x: xOf(noseRows + L.rows + 1), y: bot - 13 },
  ];

  function paxPath(seat, index) {
    const pts = [];
    const aisleB = aisleBands[0];
    const startCol = Math.min(noseRows - 1 + index * 2.2, seat.col);
    for (let c = Math.floor(startCol); c <= seat.col; c += 1) pts.push([c, aisleB]);
    const dir = seat.band > aisleB ? 1 : -1;
    for (let b = aisleB + dir; b !== seat.band + dir; b += dir) pts.push([seat.col, b]);
    return pts;
  }

  const paxSeats = code === 'A320'
    ? ['1A', '2C', '3D', '3F', '6A', '8E', '11C', '15A', '19F', '24D']
    : ['1A', '3F', '6C', '8J', '12D', '16G', '21A', '27F', '33K', '38D'];
  const boarders = paxSeats.map((id, i) => {
    const s = seats.find((q) => q.id === id) || seats[i * 6];
    const path = paxPath(s, i);
    return { id: `p${i}`, seat: s, path, delay: i * 0.55, total: (path.length - 1) * PAX_STEP };
  });
  const boardEnd = Math.max(...boarders.map((p) => p.delay + p.total)) + 1.2;
  const cruiseEnd = boardEnd + 15;

  return {
    L, W, H, cy, top, bot, fusH, hull, tailTop, tailBot, stubTop, stubBot, pods, stroke, k, galleys,
    seats, bands, aisleBands, sx, bandH, xOf, yOf, noseX, tailX, boarders, boardEnd, cruiseEnd,
    seatFill(cls) {
      if (cls === 'first') return 'rgba(88,183,255,.34)';
      if (cls === 'business') return 'rgba(88,183,255,.18)';
      if (cls === 'premium') return 'rgba(160,190,225,.11)';
      return 'rgba(160,190,225,.065)';
    },
    seatStroke(cls) {
      if (cls === 'first') return 'rgba(88,183,255,.8)';
      if (cls === 'business') return 'rgba(88,183,255,.46)';
      if (cls === 'premium') return 'rgba(160,190,225,.28)';
      return 'rgba(160,190,225,.2)';
    },
  };
}

function posOnPath(model, path, t) {
  const u = Math.max(0, Math.min(t / PAX_STEP, path.length - 1));
  const i = Math.floor(u);
  const f = u - i;
  const a = path[Math.min(i, path.length - 1)];
  const b = path[Math.min(i + 1, path.length - 1)];
  return {
    x: model.xOf(a[0] + (b[0] - a[0]) * f),
    y: model.yOf(a[1] + (b[1] - a[1]) * f),
    done: u >= path.length - 1,
  };
}

function sceneAt(model, t) {
  const boarding = t < model.boardEnd;
  const ct = boarding ? 0 : t - model.boardEnd;
  const aisleB = model.aisleBands[0];
  const pax = [];
  model.boarders.forEach((p) => {
    const pt = t - p.delay;
    if (pt < 0) { pax.push({ id: p.id, x: model.xOf(p.path[0][0]), y: model.yOf(p.path[0][1]), state: 'wait' }); return; }
    const pos = posOnPath(model, p.path, pt);
    if (pos.done) pax.push({ id: p.id, x: model.xOf(p.seat.col), y: model.yOf(p.seat.band), state: 'seated', seat: p.seat });
    else pax.push({ id: p.id, x: pos.x, y: pos.y, state: 'walk' });
  });
  const crew = [];
  let trolley = null;
  let phase = 'Boarding';
  if (boarding) {
    crew.push({ id: 'c0', x: model.xOf(0.6), y: model.yOf(aisleB) + 7, task: 'door' });
  } else {
    phase = 'Cruise service';
    const rowStart = 2;
    const rowAft = model.L.rows - 4;
    const span = (rowAft - rowStart) * CREW_STEP;
    const ct2 = Math.min(ct, span);
    const colPos = model.noseX ? model.L.rows * 0 + 5 + rowStart + ct2 / CREW_STEP : 5;
    const tx = model.xOf(colPos);
    const ty = model.yOf(aisleB);
    trolley = { x: tx, y: ty, state: 'serve' };
    crew.push({ id: 'c1', x: tx - model.sx * 1.5, y: ty + 3, task: 'serve' });
    crew.push({ id: 'c2', x: tx + model.sx * 1.5, y: ty - 3, task: 'serve' });
    model.boarders.forEach((p) => pax.push({ id: p.id, x: model.xOf(p.seat.col), y: model.yOf(p.seat.band), state: 'seated', seat: p.seat }));
  }
  return { boarding, pax, crew, trolley, phase };
}

export default function HomeCabinDeck() {
  const [type, setType] = useState('A320');
  const model = useMemo(() => buildModel(type), [type]);
  const [frame, setFrame] = useState(() => sceneAt(model, 4.4));
  const wrapRef = useRef(null);
  const modelRef = useRef(model);
  modelRef.current = model;

  useEffect(() => {
    setFrame(sceneAt(model, 4.4));
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    let visible = true;
    let raf = 0;
    const start = performance.now();
    let last = 0;
    const total = model.cruiseEnd;
    const io = typeof IntersectionObserver !== 'undefined'
      ? new IntersectionObserver((entries) => { entries.forEach((e) => { if (e.target === wrapRef.current) visible = e.isIntersecting; }); }, { threshold: 0.05 })
      : null;
    if (io && wrapRef.current) io.observe(wrapRef.current);
    const tick = (now) => {
      raf = requestAnimationFrame(tick);
      if (!visible || document.hidden) return;
      if (now - last < FRAME_MS) return;
      last = now;
      setFrame(sceneAt(modelRef.current, ((now - start) / 1000) % total));
    };
    raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); if (io) io.disconnect(); };
  }, [model]);

  const m = model;
  const { pax, crew, trolley, phase } = frame;
  const seated = new Set(pax.filter((p) => p.state === 'seated').map((p) => `${p.seat.row}-${p.seat.letter}`));
  const cruiseOcc = !frame.boarding;
  const seatW = Math.max(4, m.sx * 0.64);
  const seatH = m.bandH * 0.62;
  const personR = Math.max(2.2, Math.min(3.4, m.bandH * 0.24));

  return (
    <div className="cabin-deck" role="img" aria-label={`Top-down ${m.L.code} cabin deck: ${m.L.rows} rows, ${m.L.capacity} seats, ${phase.toLowerCase()}`} ref={wrapRef}>
      <div className="cabin-deck-bar">
        <span className="cabin-deck-type">{m.L.code} · {m.L.rows} rows · {m.L.capacity} seats</span>
        <div className="cabin-deck-switch" role="group" aria-label="Aircraft type">
          {TYPES.map((t) => (
            <button key={t} type="button" className={t === type ? 'is-on' : ''} aria-pressed={t === type} onClick={() => setType(t)}>{t}</button>
          ))}
        </div>
      </div>
      <svg viewBox={`0 0 ${m.W} ${m.H}`} className="cabin-deck-svg" aria-hidden="true" focusable="false">
        <defs>
          <pattern id="deck-grid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M24 0H0V24" fill="none" stroke="rgba(160,190,225,.05)" strokeWidth="1" />
          </pattern>
          <linearGradient id="hull-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#18232e" />
            <stop offset="0.5" stopColor="#0f1720" />
            <stop offset="1" stopColor="#18232e" />
          </linearGradient>
        </defs>
        <rect x="0" y="0" width={m.W} height={m.H} fill="url(#deck-grid)" />

        {/* fuselage, tailplane crossing the tail cone, slanted wing root stubs and pods (owner reference geometry) */}
        <path d={m.hull} fill="url(#hull-fill)" stroke="#5D7FA8" strokeWidth={m.stroke} />
        <polygon points={m.tailTop} fill="#16222F" stroke="#5D7FA8" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.tailBot} fill="#16222F" stroke="#5D7FA8" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.stubTop} fill="#16222F" stroke="#5D7FA8" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.stubBot} fill="#16222F" stroke="#5D7FA8" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        {m.pods.map((q, i) => (
          <rect key={i} x={q.x} y={q.y} width={q.w} height={q.h} rx={q.rx} fill="#16222F" stroke="#5D7FA8" strokeWidth={+(m.stroke * 4 / 6).toFixed(2)} />
        ))}
        {/* cabin floor */}
        <rect x={m.xOf(0.8)} y={m.yOf(0) - 8} width={m.xOf(m.L.rows + 5) - m.xOf(0.8)} height={m.bandH * m.bands.length + 16} rx="7" fill="#121a22" stroke="rgba(160,190,225,.08)" />
        {m.galleys.map((g, i) => (
          <g key={`g${i}`}>
            <rect x={g.x - m.sx * 1.1} y={g.y - 7} width={m.sx * 2.2} height="14" rx="2" fill="rgba(160,190,225,.07)" stroke="rgba(160,190,225,.22)" />
            <line x1={g.x - m.sx * 0.7} y1={g.y} x2={g.x + m.sx * 0.7} y2={g.y} stroke="rgba(160,190,225,.35)" strokeWidth="1" />
          </g>
        ))}

        {/* aisles, with the used aisle clearly marked during service */}
        {m.aisleBands.map((ab, i) => (
          <g key={`a${i}`}>
            <rect x={m.xOf(0.4)} y={m.yOf(ab) - m.bandH * 0.5} width={m.xOf(6 + m.L.rows + 1) - m.xOf(0.4)} height={m.bandH} fill={i === 0 ? 'rgba(88,183,255,.075)' : 'rgba(88,183,255,.035)'} />
            <line x1={m.xOf(0.6)} y1={m.yOf(ab)} x2={m.xOf(6 + m.L.rows + 1)} y2={m.yOf(ab)} stroke="rgba(140,180,215,.28)" strokeWidth="1" strokeDasharray="5 7" />
          </g>
        ))}

        {/* doors */}
        {[m.noseX - m.sx * 0.6, m.tailX - m.sx * 1.2].map((x, i) => (
          <g key={`d${i}`}>
            <rect x={x - 2.5} y={m.top - 2} width="5" height="11" rx="2" fill="#58b7ff" opacity=".75" />
            <rect x={x - 2.5} y={m.bot - 9} width="5" height="11" rx="2" fill="#58b7ff" opacity=".75" />
          </g>
        ))}

        {/* seats and seated people */}
        {m.seats.map((s) => {
          const occ = seated.has(`${s.row}-${s.letter}`) || (cruiseOcc && (s.row + s.letter.charCodeAt(0)) % 3 !== 0);
          return (
            <g key={s.id}>
              <rect x={s.x - seatW / 2} y={s.y - seatH / 2} width={seatW} height={seatH} rx="2" fill={m.seatFill(s.cls)} stroke={m.seatStroke(s.cls)} strokeWidth="0.7" />
              {occ ? (
                <g>
                  <circle cx={s.x} cy={s.y - personR * 0.25} r={personR} fill="#e2ecf8" opacity=".9" />
                  <path d={`M ${s.x - personR * 1.25} ${s.y + personR * 1.15} Q ${s.x} ${s.y + personR * 0.25} ${s.x + personR * 1.25} ${s.y + personR * 1.15}`} fill="none" stroke="#a9c2da" strokeWidth={Math.max(0.9, personR * 0.55)} strokeLinecap="round" />
                </g>
              ) : null}
            </g>
          );
        })}

        {/* service trolley in the active aisle */}
        {trolley ? (
          <g>
            <rect x={trolley.x - m.sx * 1.35} y={trolley.y - m.bandH * 0.42} width={m.sx * 2.7} height={m.bandH * 0.84} rx="3.5" fill="#1e3244" stroke="#9fd0ff" strokeWidth="1.4" />
            <line x1={trolley.x - m.sx * 1.05} y1={trolley.y - m.bandH * 0.16} x2={trolley.x + m.sx * 1.05} y2={trolley.y - m.bandH * 0.16} stroke="#9fd0ff" strokeWidth="0.9" />
            <line x1={trolley.x - m.sx * 1.05} y1={trolley.y + m.bandH * 0.16} x2={trolley.x + m.sx * 1.05} y2={trolley.y + m.bandH * 0.16} stroke="#9fd0ff" strokeWidth="0.9" />
            <circle cx={trolley.x - m.sx * 0.85} cy={trolley.y + m.bandH * 0.44} r="2" fill="#9fd0ff" />
            <circle cx={trolley.x + m.sx * 0.85} cy={trolley.y + m.bandH * 0.44} r="2" fill="#9fd0ff" />
          </g>
        ) : null}

        {crew.map((c) => (
          <g key={c.id}>
            <circle cx={c.x} cy={c.y} r="5" fill="#58b7ff" stroke="#cfe8ff" strokeWidth="0.8" />
            <circle cx={c.x} cy={c.y} r="8.4" fill="none" stroke="rgba(88,183,255,.45)" strokeWidth="1" />
          </g>
        ))}

        {pax.map((p) => (p.state === 'seated' ? null : (
          <g key={p.id}>
            <circle cx={p.x} cy={p.y} r="4.3" fill={p.state === 'wait' ? '#a9c9e8' : '#e2ecf8'} />
            {p.state === 'walk' ? <circle cx={p.x} cy={p.y} r="7" fill="none" stroke="rgba(215,227,244,.3)" strokeWidth="0.8" /> : null}
          </g>
        )))}

        {/* cockpit glazing in the rounded nose */}
        <path d={`M ${m.xOf(0.6)} ${m.cy - 6} L ${m.xOf(3.2)} ${m.cy - 9} L ${m.xOf(3.2)} ${m.cy + 9} L ${m.xOf(0.6)} ${m.cy + 6} Z`} fill="#1a252e" stroke="#3b4c5a" strokeWidth="0.9" />
      </svg>
      <div className="cabin-deck-legend" aria-hidden="true">
        <span><i className="key key--pax" /> Passenger</span>
        <span><i className="key key--crew" /> Cabin crew</span>
        <span><i className="key key--trolley" /> Service trolley</span>
        <span className="cabin-deck-live"><i /> {phase}</span>
      </div>
    </div>
  );
}
