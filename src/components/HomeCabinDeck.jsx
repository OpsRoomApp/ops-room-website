import { useEffect, useMemo, useRef, useState } from 'react';

/*
 * Top-down cabin deck for the home page. Same geometry, layout data and walk
 * timings as the OPS ROOM Pro cabin view: A320 3-3 (30 rows, 180 seats) and
 * B777 3-4-3 (42 rows, 420 seats). Passengers walk the aisle at 0.86 s per
 * row, turn into their row and sit; crew walk at 0.78 s per row and the
 * trolley works the aisle at cruise. The loop is capped to 12 frames per
 * second and stops when the section is off screen or the tab is hidden.
 */

const PAX_STEP = 0.86;
const CREW_STEP = 0.78;
const FRAME_MS = 84;

const SHAPES = {
  A320: { nose: 7, tail: 10, root0: 0.38, root1: 0.55, span: 78, sweep: 0.6, engines: 'jet' },
  B777: { nose: 9, tail: 12, root0: 0.36, root1: 0.52, span: 112, sweep: 0.58, engines: 'jet' },
};

const LAYOUTS = {
  A320: {
    code: 'A320', rows: 30, letters: 'ABCDEF', aislesAt: [3],
    classes: { first: 3, business: 5, premium: 2, economy: 20 }, capacity: 180,
    galleys: [{ row: 0, side: 1 }, { row: 29, side: -1 }],
    lavs: [{ row: 1, side: 1 }, { row: 14, side: -1 }, { row: 28, side: -1 }],
  },
  B777: {
    code: 'B777', rows: 42, letters: 'ABCDEFGHJK', aislesAt: [3, 7],
    classes: { first: 2, business: 9, premium: 3, economy: 28 }, capacity: 420,
    galleys: [{ row: 0, side: 1 }, { row: 41, side: -1 }],
    lavs: [{ row: 1, side: 1 }, { row: 20, side: -1 }, { row: 40, side: -1 }],
  },
};

const TYPES = ['A320', 'B777'];

function buildModel(code) {
  const L = LAYOUTS[code];
  const sh = SHAPES[code];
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
  let r = 0;
  ['first', 'business', 'premium', 'economy'].forEach((c) => {
    for (let i = 0; i < L.classes[c]; i += 1) { clsOf[r] = c; r += 1; }
  });
  const nB = bands.length;
  const cols = sh.nose + L.rows + sh.tail;
  const W = 720;
  const H = 440;
  const padX = 26;
  const fusH = 54;
  const cy = H / 2;
  const sx = (W - padX * 2) / cols;       // px per grid column
  const bandH = 24;
  const bayH = nB * bandH;
  const y0 = cy - bayH / 2;
  const xOf = (c) => padX + (c + 0.5) * sx;
  const yOf = (b) => y0 + (b + 0.5) * bandH;
  const colOfRow = (row) => sh.nose - 1 + row;
  const xNose = padX;
  const xTail = W - padX;
  const fusTop = cy - fusH / 2;
  const fusBot = cy + fusH / 2;
  const gw = (x) => x;

  // seats: every band cell with a letter
  const seats = [];
  for (let row = 0; row < L.rows; row += 1) {
    letters.forEach((lt) => {
      seats.push({
        id: `${row + 1}${lt}`, row, letter: lt, band: letterBand[lt], col: colOfRow(row),
        cls: clsOf[row] || 'economy', x: xOf(colOfRow(row)), y: yOf(letterBand[lt]),
      });
    });
  }
  // hull outline: tapered nose and tail
  const noseX = xNose + sx * sh.nose * 0.55;
  const tailX = xTail - sx * sh.tail * 0.55;
  const hull = [
    [xNose, cy],
    [xNose + sx * sh.nose * 0.22, fusTop + 6],
    [noseX, fusTop],
    [tailX, fusTop],
    [xTail - sx * sh.tail * 0.22, fusTop + 8],
    [xTail, cy],
    [xTail - sx * sh.tail * 0.22, fusBot - 8],
    [tailX, fusBot],
    [noseX, fusBot],
    [xNose + sx * sh.nose * 0.22, fusBot - 6],
  ].map((p) => p.join(',')).join(' ');

  // wings: root over the wing box, swept tips
  const rootA = sh.nose + L.rows * sh.root0;
  const rootB = sh.nose + L.rows * sh.root1;
  const wSpan = Math.min(sh.span, H / 2 - 26);
  const rAx = xOf(rootA), rBx = xOf(rootB);
  const tipShift = sx * 7 * sh.sweep;
  const wingTop = [[rAx, fusTop + 2], [rAx + tipShift, cy - wSpan], [rAx + tipShift + sx * 3.2, cy - wSpan], [rBx, fusTop + 2]];
  const wingBot = wingTop.map((p) => [p[0], H - p[1]]);
  // tailplane: one shape across the tail cone
  const tMid = xOf(sh.nose + L.rows + sh.tail * 0.58);
  const tExt = Math.min(30, sx * (sh.nose + L.rows > 40 ? 3.0 : 3.4) + 18);
  const tHalf = sx * 2.6;
  const tLead = [], tTrail = [];
  for (let i = 0; i <= 8; i += 1) {
    const ty = (cy - fusH / 2 - tExt) + ((fusH + tExt * 2) * i) / 8;
    const lx = tMid - Math.abs(ty - cy) * 0.55;
    tLead.push([lx, ty]); tTrail.push([lx + tHalf, ty]);
  }
  const tailplane = tLead.concat(tTrail.reverse());
  // engine pods
  const podF = 0.42;
  const pux = rAx + (rBx - rAx) * podF;
  const puyTop = cy - wSpan * podF - 4;
  const pods = [
    [pux, puyTop, 9, 16], [pux, H - puyTop, 9, 16],
  ];

  const galleyCells = [];
  L.galleys.forEach((g) => {
    const c = g.row < L.rows / 2 ? sh.nose - 2 : cols - sh.tail + 1;
    galleyCells.push({ x: xOf(c), y: y0 + 10, w: sx * 1.7, h: 18, label: 'GALLEY' });
  });

  // path cells for a passenger to a seat: enter door at front aisle, walk
  // columns along the aisle, then step across bands into the row.
  const aisleB = aisleBands[0];
  function paxPath(seat, index) {
    const pts = [];
    const startCol = Math.min(sh.nose - 1 + index * 2, seat.col);
    for (let c = startCol; c <= seat.col; c += 1) pts.push([c, aisleB]);
    const dir = seat.band > aisleB ? 1 : -1;
    for (let b = aisleB + dir; b !== seat.band + dir; b += dir) pts.push([seat.col, b]);
    return pts;
  }

  // a believable boarding set: spread rows, first rows plus mid and aft
  const paxSeats = ['1A', '2C', '3D', '3F', '6A', '8E', '11C', '15A', '19F', '24D'];
  const boarders = paxSeats.map((id, i) => {
    const s = seats.find((q) => q.id === id) || seats[i * 6];
    const path = paxPath(s, i);
    return {
      id: `p${i}`, seat: s, path,
      delay: i * 0.55,
      total: (path.length - 1) * PAX_STEP,
    };
  });

  const boardEnd = Math.max(...boarders.map((p) => p.delay + p.total)) + 1.2;
  const cruiseEnd = boardEnd + 15;

  // class colours, two-tone only: accent for premium cabins, neutral for economy
  const seatFill = (cls) => {
    if (cls === 'first') return 'rgba(88,183,255,.32)';
    if (cls === 'business') return 'rgba(88,183,255,.18)';
    if (cls === 'premium') return 'rgba(160,190,225,.12)';
    return 'rgba(160,190,225,.07)';
  };
  const seatStroke = (cls) => {
    if (cls === 'first') return 'rgba(88,183,255,.75)';
    if (cls === 'business') return 'rgba(88,183,255,.45)';
    if (cls === 'premium') return 'rgba(160,190,225,.3)';
    return 'rgba(160,190,225,.2)';
  };

  return {
    L, sh, W, H, cy, fusTop, fusBot, hull, wingTop, wingBot, tailplane, pods, seats, galleyCells, bands, letters,
    aisleB, aisleBands, xOf, yOf, sx, bandH, colOfRow, boarders, boardEnd, cruiseEnd,
    seatFill, seatStroke, fusH, fusBotY: fusBot, fusLen: xTail - xNose,
  };
}

function posOnPath(model, path, t) {
  // continuous position in grid space: t seconds along the path at PAX_STEP per cell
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
  const pax = [];
  model.boarders.forEach((p) => {
    const pt = t - p.delay;
    if (pt < 0) {
      // waiting at the door, just inside the cabin
      pax.push({ id: p.id, x: model.xOf(p.path[0][0]), y: model.yOf(p.path[0][1]), state: 'wait' });
      return;
    }
    const pos = posOnPath(model, p.path, pt);
    if (pos.done) pax.push({ id: p.id, x: model.xOf(p.seat.col), y: model.yOf(p.seat.band), state: 'seated', seat: p.seat });
    else pax.push({ id: p.id, x: pos.x, y: pos.y, state: 'walk' });
  });

  const crew = [];
  let trolley = null;
  if (boarding) {
    crew.push({ id: 'c0', x: model.xOf(0.4), y: model.yOf(model.aisleB) + 4, task: 'door' });
  } else {
    // cruise: all boarders seated; trolley and two crew work aft along the aisle
    const rowStart = 2;
    const rowAft = model.L.rows - 4;
    const span = (rowAft - rowStart) * CREW_STEP;
    const ct2 = Math.min(ct, span);
    const colPos = model.sh.nose - 1 + rowStart + ct2 / CREW_STEP;
    const tx = model.xOf(colPos);
    const ty = model.yOf(model.aisleB);
    trolley = { x: tx, y: ty, state: ct2 >= span ? 'done' : 'serve' };
    crew.push({ id: 'c1', x: tx - model.sx * 1.3, y: ty + 2, task: 'serve' });
    crew.push({ id: 'c2', x: tx + model.sx * 1.3, y: ty - 2, task: 'serve' });
    model.boarders.forEach((p) => {
      pax.push({ id: p.id, x: model.xOf(p.seat.col), y: model.yOf(p.seat.band), state: 'seated', seat: p.seat });
    });
  }
  return { boarding, pax, crew, trolley, phase: boarding ? 'Boarding' : ct >= model.cruiseEnd - model.boardEnd - 1 ? 'Boarding' : 'Cruise service' };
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
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) return undefined;
    let visible = true;
    let raf = 0;
    let start = performance.now();
    let last = 0;
    const total = model.cruiseEnd;
    const io = typeof IntersectionObserver !== 'undefined'
      ? new IntersectionObserver((entries) => {
        entries.forEach((e) => { visible = e.isIntersecting; });
      }, { threshold: 0.05 })
      : null;
    if (io && wrapRef.current) io.observe(wrapRef.current);
    const onVis = () => { visible = !document.hidden && visible !== false; start = performance.now() - (last % total) * 1000; };
    const tick = (now) => {
      raf = requestAnimationFrame(tick);
      if (!visible || document.hidden) return;
      if (now - last < FRAME_MS) return;
      last = now;
      const t = ((now - start) / 1000) % total;
      setFrame(sceneAt(modelRef.current, t));
    };
    raf = requestAnimationFrame(tick);
    document.addEventListener('visibilitychange', onVis);
    return () => {
      cancelAnimationFrame(raf);
      if (io) io.disconnect();
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [model]);

  const m = model;
  const { pax, crew, trolley, phase } = frame;
  const seatedIds = new Set(pax.filter((p) => p.state === 'seated').map((p) => `${p.seat.row}-${p.seat.letter}`));

  return (
    <div className="cabin-deck" role="img" aria-label={`Top-down ${m.L.code} cabin deck: ${m.L.rows} rows, ${m.L.capacity} seats, ${phase.toLowerCase()}`} ref={wrapRef}>
      <div className="cabin-deck-bar">
        <span className="cabin-deck-type">{m.L.code} · {m.L.rows} rows · {m.L.capacity} seats</span>
        <div className="cabin-deck-switch" role="group" aria-label="Aircraft type">
          {TYPES.map((t) => (
            <button key={t} type="button" className={t === type ? 'is-on' : ''} aria-pressed={t === type} onClick={() => setType(t)}>{t === 'A320' ? 'A320' : 'B777'}</button>
          ))}
        </div>
      </div>
      <svg viewBox={`0 0 ${m.W} ${m.H}`} className="cabin-deck-svg" aria-hidden="true" focusable="false">
        <defs>
          <pattern id="deck-grid" width="22" height="22" patternUnits="userSpaceOnUse">
            <path d="M22 0H0V22" fill="none" stroke="rgba(160,190,225,.06)" strokeWidth="1" />
          </pattern>
          <linearGradient id="hull-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#17212c" />
            <stop offset="0.5" stopColor="#101821" />
            <stop offset="1" stopColor="#17212c" />
          </linearGradient>
        </defs>
        <rect x="0" y="0" width={m.W} height={m.H} fill="url(#deck-grid)" />

        {/* wings, engines and tailplane */}
        <polygon points={m.wingTop.map((p) => p.join(',')).join(' ')} fill="#1c2a35" stroke="#40576a" strokeWidth="1.1" />
        <polygon points={m.wingBot.map((p) => p.join(',')).join(' ')} fill="#1c2a35" stroke="#40576a" strokeWidth="1.1" />
        {m.pods.map((p, i) => (
          <rect key={i} x={p[0] - p[2] / 2} y={i === 0 ? p[1] - p[3] : p[1] - 2} width={p[2]} height={p[3]} rx="3" fill="#1c262f" stroke="#4c6274" strokeWidth="0.9" />
        ))}
        <polygon points={m.tailplane.map((p) => p.join(',')).join(' ')} fill="#1c2a35" stroke="#40576a" strokeWidth="1" />

        {/* fuselage */}
        <polygon points={m.hull} fill="url(#hull-fill)" stroke="#4a5560" strokeWidth="1.6" />
        {/* cabin floor between the doors */}
        <rect x={m.xOf(m.sh.nose - 1.6)} y={m.yOf(0) - 8} width={m.sx * (m.L.rows + 0.2)} height={m.bandH * m.bands.length + 16} rx="5" fill="#191d22" stroke="rgba(160,190,225,.1)" />

        {/* galleys and lavatories */}
        {m.galleyCells.map((g, i) => (
          <g key={i}>
            <rect x={g.x - g.w / 2} y={g.y - 9} width={g.w} height={g.h} rx="2" fill="rgba(160,190,225,.08)" stroke="rgba(160,190,225,.22)" />
            <text x={g.x} y={g.y + 3} textAnchor="middle" fill="#7e90a8" fontSize="6.5" fontFamily="monospace" letterSpacing="1">{g.label}</text>
          </g>
        ))}

        {/* aisle */}
        <rect x={m.xOf(0)} y={m.yOf(m.aisleB) - m.bandH * 0.42} width={m.xOf(m.L.rows + m.sh.nose - 1) - m.xOf(0)} height={m.bandH * 0.84} fill="rgba(88,183,255,.05)" />
        <line x1={m.xOf(0.3)} y1={m.yOf(m.aisleB)} x2={m.xOf(m.L.rows + m.sh.nose - 1)} y2={m.yOf(m.aisleB)} stroke="rgba(160,190,225,.18)" strokeWidth="1" strokeDasharray="4 7" />

        {/* doors */}
        {[m.sh.nose - 1.2, m.sh.nose + m.L.rows - 0.4].map((c, i) => (
          <g key={i}>
            <rect x={m.xOf(c) - 2.5} y={m.fusTop - 2} width="5" height="10" rx="2" fill="#58b7ff" opacity=".7" />
            <rect x={m.xOf(c) - 2.5} y={m.fusBot - 8} width="5" height="10" rx="2" fill="#58b7ff" opacity=".7" />
          </g>
        ))}

        {/* seats */}
        {m.seats.map((s) => {
          const w = Math.max(7, m.sx * 0.72);
          const h = m.bandH * 0.68;
          const occ = seatedIds.has(`${s.row}-${s.letter}`) || (!frame.boarding && s.cls === 'economy' && (s.row + s.letter.charCodeAt(0)) % 3 === 0);
          return (
            <g key={s.id}>
              <rect x={s.x - w / 2} y={s.y - h / 2} width={w} height={h} rx="2" fill={m.seatFill(s.cls)} stroke={m.seatStroke(s.cls)} strokeWidth="0.8" />
              {occ ? <circle cx={s.x} cy={s.y} r={Math.min(3.2, w * 0.3)} fill={s.cls === 'first' || s.cls === 'business' ? '#9ed2ff' : '#b9cbe0'} opacity=".62" /> : null}
            </g>
          );
        })}

        {/* trolley in the aisle at cruise */}
        {trolley ? (
          <g>
            <rect x={trolley.x - 9} y={trolley.y - 6} width="18" height="12" rx="2.5" fill="#1b2a38" stroke="#7fb6e6" strokeWidth="1.1" />
            <line x1={trolley.x - 5} y1={trolley.y - 3} x2={trolley.x + 5} y2={trolley.y - 3} stroke="#7fb6e6" strokeWidth="0.8" />
            <line x1={trolley.x - 5} y1={trolley.y} x2={trolley.x + 5} y2={trolley.y} stroke="#7fb6e6" strokeWidth="0.8" />
          </g>
        ) : null}

        {/* cabin crew */}
        {crew.map((c) => (
          <g key={c.id}>
            <circle cx={c.x} cy={c.y} r="4.8" fill="#58b7ff" />
            <circle cx={c.x} cy={c.y} r="8" fill="none" stroke="rgba(88,183,255,.45)" strokeWidth="1" />
          </g>
        ))}

        {/* passengers */}
        {pax.map((p) => p.state === 'seated' ? null : (
          <g key={p.id}>
            <circle cx={p.x} cy={p.y} r="3.9" fill={p.state === 'wait' ? '#9ec9ec' : '#d7e3f4'} />
            {p.state === 'walk' ? <circle cx={p.x} cy={p.y} r="6.6" fill="none" stroke="rgba(215,227,244,.3)" strokeWidth="0.8" /> : null}
          </g>
        ))}

        {/* cockpit glazing */}
        <path d={`M ${m.xOf(0.1)} ${m.cy - 7} L ${m.xOf(m.sh.nose * 0.42)} ${m.cy - 11} L ${m.xOf(m.sh.nose * 0.42)} ${m.cy + 11} L ${m.xOf(0.1)} ${m.cy + 7} Z`} fill="#1a252e" stroke="#3b4c5a" strokeWidth="0.9" />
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
