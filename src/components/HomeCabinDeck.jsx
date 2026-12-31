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
  const padX = 24;
  // The seat map sets the size: real 3-3 row pitch, seat cells and aisle in
  // viewBox units. The hull is drawn around this width with a small wall margin.
  const sx = 36;
  const bandH = 22;
  const rowLeft = padX + (noseRows - 1) * sx;
  const rowRight = rowLeft + L.rows * sx;
  const kx = (rowRight - rowLeft) / 1360;
  const bayH = nB * bandH;
  const wallMargin = 8;
  const fusH = bayH + wallMargin * 2;
  const half = fusH / 2;
  const sy = half / 60;
  const cy = Math.ceil(146 * sy + 20);
  const H = cy * 2;
  const W = Math.ceil(rowRight + 348 * kx + padX + 1);
  const x0 = padX;
  const x1 = W - padX;
  const y0 = cy - bayH / 2;
  const xOf = (c) => padX + (c + 0.5) * sx;
  const yOf = (b) => y0 + (b + 0.5) * bandH;
  const colOfRow = (row) => noseRows - 1 + row;
  const top = cy - half;
  const bot = cy + half;
  const noseX = rowLeft;
  const tailX = rowRight + sx;
  const tx = (x) => +(rowLeft + (x - 200) * kx).toFixed(2);
  const ty = (y) => +(cy + (y - 350) * sy).toFixed(2);

  // Fuselage path around the seat map: straight sides, long elliptical nose,
  // tapered tail cone to the blunt end. Owner a320-outline.svg shape.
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
  // Wing stubs and pods scaled by one factor about the hull wall so the stub
  // reaches 1.43 x half hull height (reference: 172 out from 120 hull edge).
  // Same small tip taper, pod pill stays inside the stub. Tailplane keeps its
  // reference proportion to the hull.
  const wingF = (1.43 * 60) / 170;
  const wy = (y) => (y <= 290 ? 290 - (290 - y) * wingF : y >= 410 ? 410 + (y - 410) * wingF : y);
  const stubTop = [[760, 292], [880, 120], [1010, 120], [1010, 132], [940, 292]].map((q) => `${tx(q[0])},${ty(wy(q[1]))}`).join(' ');
  const stubBot = [[760, 408], [880, 580], [1010, 580], [1010, 568], [940, 408]].map((q) => `${tx(q[0])},${ty(wy(q[1]))}`).join(' ');
  const podW = 86 * wingF;
  const podH = 30 * wingF;
  const podCX = 933;
  const podOut = 99 * wingF;
  const pods = [[290 - podOut, 410 + podOut]].flat().map((cyPod) => ({
    x: tx(podCX - podW / 2), y: ty(cyPod - podH / 2),
    w: +(podW * kx).toFixed(2), h: +(podH * sy).toFixed(2), rx: +(podH * sy / 2).toFixed(2),
  }));
  const stroke = +(3.6 * kx).toFixed(2);
  const cockpit = `M ${tx(96)},${ty(350 - 17)} L ${tx(170)},${ty(350 - 26)} L ${tx(170)},${ty(350 + 26)} L ${tx(96)},${ty(350 + 17)} Z`;

  const seats = [];
  for (let row = 0; row < L.rows; row += 1) {
    letters.forEach((lt) => {
      seats.push({
        id: `${row + 1}${lt}`, row, letter: lt, band: letterBand[lt], col: colOfRow(row),
        cls: clsOf[row] || 'economy', x: xOf(colOfRow(row)), y: yOf(letterBand[lt]),
      });
    });
  }

  const classGroups = [];
  let gr = 0;
  [['first', 'FIRST'], ['business', 'BUSINESS'], ['premium', 'PREMIUM'], ['economy', 'ECONOMY']].forEach(([cls, label]) => {
    const n = L.classes[cls] || 0;
    if (!n) return;
    classGroups.push({
      cls, label, r0: gr, r1: gr + n - 1,
      x0: xOf(colOfRow(gr)) - sx / 2,
      x1: xOf(colOfRow(gr + n - 1)) + sx / 2,
    });
    gr += n;
  });
  const yourSeat = code === 'A320' ? '12A' : '14A';
  const doorCol = noseRows - 1 - 0.6;

  // Forward and aft galleys and lavatories, placed in the nose and tail cone
  // clear of the seat map. Reference coordinates mapped with the hull.
  const galleys = [
    { x: tx(149), y: ty(318) }, { x: tx(1631), y: ty(344) },
  ];
  const stations = [
    { kind: 'galley', label: 'GALLEY', x: tx(110), y: ty(306), w: +(78 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
    { kind: 'lav', label: 'LAV', x: tx(112), y: ty(366), w: +(30 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
    { kind: 'lav', label: 'LAV', x: tx(148), y: ty(366), w: +(30 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
    { kind: 'lav', label: 'LAV', x: tx(1586), y: ty(306), w: +(30 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
    { kind: 'lav', label: 'LAV', x: tx(1626), y: ty(306), w: +(30 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
    { kind: 'galley', label: 'GALLEY', x: tx(1582), y: ty(332), w: +(84 * kx).toFixed(2), h: +(24 * sy).toFixed(2) },
  ];

  function paxPath(seat, index) {
    const pts = [];
    const aisleB = aisleBands[0];
    const startCol = Math.min(doorCol + index * 2.2, seat.col);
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
    L, W, H, cy, top, bot, fusH, hull, tailTop, tailBot, stubTop, stubBot, pods, stroke, cockpit, galleys,
    seats, bands, aisleBands, sx, bandH, bayH, rowLeft, rowRight, xOf, yOf, noseX, tailX, boarders, boardEnd, cruiseEnd, stations,
    classGroups, yourSeat, doorCol, wingF, podW, podH, wingReach: +(146 * sy).toFixed(2), halfHull: half,
    seatFill(cls, state) {
      if (state === 'yours') return 'rgba(88,183,255,.62)';
      if (state === 'occupied') {
        if (cls === 'first') return 'rgba(88,183,255,.46)';
        if (cls === 'business') return 'rgba(88,183,255,.32)';
        if (cls === 'premium') return 'rgba(150,190,235,.28)';
        return 'rgba(118,158,198,.28)';
      }
      if (cls === 'first') return 'rgba(88,183,255,.13)';
      if (cls === 'business') return 'rgba(88,183,255,.10)';
      if (cls === 'premium') return 'rgba(160,190,225,.07)';
      return 'rgba(120,150,185,.045)';
    },
    seatStroke(cls, state) {
      if (state === 'yours') return '#d8ecff';
      if (state === 'occupied') {
        if (cls === 'first') return 'rgba(88,183,255,.88)';
        if (cls === 'business') return 'rgba(88,183,255,.62)';
        if (cls === 'premium') return 'rgba(170,205,240,.55)';
        return 'rgba(150,185,220,.45)';
      }
      if (cls === 'first') return 'rgba(88,183,255,.38)';
      if (cls === 'business') return 'rgba(88,183,255,.28)';
      if (cls === 'premium') return 'rgba(160,190,225,.24)';
      return 'rgba(140,170,200,.20)';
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
    crew.push({ id: 'c0', x: model.xOf(model.doorCol), y: model.yOf(aisleB) + 7, task: 'door' });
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
  const seatW = m.sx * 0.66;
  const seatH = m.bandH * 0.66;
  const personR = Math.max(3.6, Math.min(7.2, m.bandH * 0.30));
  const crewR = m.bandH * 0.36;
  const crewRing = m.bandH * 0.60;
  const walkR = m.bandH * 0.30;
  const walkRing = m.bandH * 0.54;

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
      <div className="cabin-deck-scroll">
      <svg viewBox={`0 0 ${m.W} ${m.H}`} className="cabin-deck-svg" aria-hidden="true" focusable="false">
        <defs>
          <pattern id="deck-grid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M24 0H0V24" fill="none" stroke="rgba(160,190,225,.026)" strokeWidth="1" />
          </pattern>
          <linearGradient id="hull-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#121a24" />
            <stop offset="0.5" stopColor="#0c131b" />
            <stop offset="1" stopColor="#121a24" />
          </linearGradient>
        </defs>
        <rect x="0" y="0" width={m.W} height={m.H} fill="url(#deck-grid)" />

        {/* fuselage, tailplane crossing the tail cone, slanted wing root stubs and pods (owner reference geometry) */}
        <path d={m.hull} fill="url(#hull-fill)" stroke="#384c62" strokeWidth={m.stroke} />
        <polygon points={m.tailTop} fill="#0e1620" stroke="#30435a" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.tailBot} fill="#0e1620" stroke="#30435a" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.stubTop} fill="#0e1620" stroke="#30435a" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        <polygon points={m.stubBot} fill="#0e1620" stroke="#30435a" strokeWidth={+(m.stroke * 5 / 6).toFixed(2)} />
        {m.pods.map((q, i) => (
          <rect key={i} x={q.x} y={q.y} width={q.w} height={q.h} rx={q.rx} fill="#0e1620" stroke="#354b63" strokeWidth={+(m.stroke * 4 / 6).toFixed(2)} />
        ))}
        {/* cabin floor */}
        <rect x={m.rowLeft} y={m.cy - m.bayH / 2 + 1} width={m.rowRight - m.rowLeft} height={m.bayH - 2} rx="6" fill="#121a22" stroke="rgba(160,190,225,.10)" />
        {m.stations.map((q, i) => (
          <g key={`st${i}`}>
            <rect x={q.x} y={q.y} width={q.w} height={q.h} rx="2.5" fill={q.kind === 'galley' ? 'rgba(160,190,225,.11)' : 'rgba(88,183,255,.09)'} stroke={q.kind === 'galley' ? 'rgba(170,200,232,.42)' : 'rgba(140,185,225,.40)'} strokeWidth="1.2" />
            <text x={q.x + q.w / 2} y={q.y + q.h / 2} textAnchor="middle" dominantBaseline="central" fill="rgba(196,220,245,.88)" fontFamily="var(--font-mono), monospace" fontSize={q.kind === 'galley' ? +(q.h * 0.42).toFixed(1) : +Math.min(q.h * 0.42, q.w / 2.1).toFixed(1)} letterSpacing="0.5">{q.label}</text>
          </g>
        ))}

        {/* class bands, tinted and labelled in the aisle */}
        {m.classGroups.map((q) => (
          <rect key={`cb${q.cls}`} x={q.x0} y={m.cy - m.bayH / 2 + 1} width={q.x1 - q.x0} height={m.bayH - 2} fill={q.cls === 'first' ? 'rgba(88,183,255,.07)' : q.cls === 'business' ? 'rgba(88,183,255,.042)' : q.cls === 'premium' ? 'rgba(160,190,225,.035)' : 'rgba(160,190,225,.016)'} />
        ))}

        {/* aisles, with the used aisle clearly marked during service */}
        {m.aisleBands.map((ab, i) => (
          <g key={`a${i}`}>
            <rect x={m.rowLeft} y={m.yOf(ab) - m.bandH * 0.5} width={m.rowRight - m.rowLeft} height={m.bandH} fill={i === 0 ? 'rgba(88,183,255,.08)' : 'rgba(88,183,255,.04)'} />
            <line x1={m.rowLeft} y1={m.yOf(ab)} x2={m.rowRight} y2={m.yOf(ab)} stroke="rgba(140,180,215,.30)" strokeWidth="1" strokeDasharray="5 7" />
          </g>
        ))}
        {m.classGroups.map((q) => (
          <text key={`cl${q.cls}`} x={q.x0 + m.bandH * 0.35} y={m.yOf(m.aisleBands[0]) + m.bandH * 0.18} fill="rgba(170,205,235,.82)" fontFamily="var(--font-mono), monospace" fontSize={m.bandH * 0.48} letterSpacing="0.8">{q.label}</text>
        ))}

        {/* doors */}
        {[m.noseX - m.sx * 0.6, m.tailX - m.sx * 1.2].map((x, i) => (
          <g key={`d${i}`}>
            <rect x={x - 3} y={m.top - 1} width="6" height="12" rx="2" fill="#58b7ff" opacity=".8" />
            <rect x={x - 3} y={m.bot - 11} width="6" height="12" rx="2" fill="#58b7ff" opacity=".8" />
          </g>
        ))}

        {/* seats with state colours: free dim, occupied bright with a person, your seat in light blue */}
        {m.seats.map((s) => {
          const yours = s.id === m.yourSeat;
          const occ = seated.has(`${s.row}-${s.letter}`) || (cruiseOcc && (s.row + s.letter.charCodeAt(0)) % 3 !== 0);
          const state = yours ? 'yours' : (occ ? 'occupied' : 'free');
          return (
            <g key={s.id}>
              <rect x={s.x - seatW / 2} y={s.y - seatH / 2} width={seatW} height={seatH} rx="3" fill={m.seatFill(s.cls, state)} stroke={m.seatStroke(s.cls, state)} strokeWidth={yours ? 1.8 : 1} />
              {yours ? (
                <circle cx={s.x} cy={s.y - personR * 0.15} r={personR * 0.55} fill="#0b111a" stroke="#d8ecff" strokeWidth="1.4" />
              ) : occ ? (
                <g>
                  <circle cx={s.x} cy={s.y - personR * 0.28} r={personR} fill="#eef5fd" opacity=".96" />
                  <path d={`M ${s.x - personR * 1.22} ${s.y + personR * 1.12} Q ${s.x} ${s.y + personR * 0.22} ${s.x + personR * 1.22} ${s.y + personR * 1.12}`} fill="none" stroke="#b9d0e6" strokeWidth={Math.max(1.1, personR * 0.55)} strokeLinecap="round" />
                </g>
              ) : null}
            </g>
          );
        })}

        {/* service trolley in the active aisle */}
        {trolley ? (
          <g>
            <rect x={trolley.x - m.sx * 1.3} y={trolley.y - m.bandH * 0.46} width={m.sx * 2.6} height={m.bandH * 0.92} rx="5" fill="#26536f" stroke="#cfeaff" strokeWidth="2.2" />
            <line x1={trolley.x - m.sx * 1.02} y1={trolley.y - m.bandH * 0.18} x2={trolley.x + m.sx * 1.02} y2={trolley.y - m.bandH * 0.18} stroke="#cfeaff" strokeWidth="1.3" />
            <line x1={trolley.x - m.sx * 1.02} y1={trolley.y + m.bandH * 0.18} x2={trolley.x + m.sx * 1.02} y2={trolley.y + m.bandH * 0.18} stroke="#cfeaff" strokeWidth="1.3" />
            <line x1={trolley.x} y1={trolley.y - m.bandH * 0.36} x2={trolley.x} y2={trolley.y + m.bandH * 0.36} stroke="#cfeaff" strokeWidth="1" opacity=".7" />
            <circle cx={trolley.x - m.sx * 0.82} cy={trolley.y + m.bandH * 0.46} r={m.bandH * 0.11} fill="#cfeaff" />
            <circle cx={trolley.x + m.sx * 0.82} cy={trolley.y + m.bandH * 0.46} r={m.bandH * 0.11} fill="#cfeaff" />
          </g>
        ) : null}

        {crew.map((c) => (
          <g key={c.id}>
            <circle cx={c.x} cy={c.y} r={crewR} fill="#58b7ff" stroke="#e3f2ff" strokeWidth="1.3" />
            <circle cx={c.x} cy={c.y} r={crewRing} fill="none" stroke="rgba(88,183,255,.55)" strokeWidth="1.2" />
          </g>
        ))}

        {pax.map((p) => (p.state === 'seated' ? null : (
          <g key={p.id}>
            <circle cx={p.x} cy={p.y} r={walkR} fill={p.state === 'wait' ? '#a9c9e8' : '#eef5fd'} stroke="#0f1720" strokeWidth="0.8" />
            {p.state === 'walk' ? <circle cx={p.x} cy={p.y} r={walkRing} fill="none" stroke="rgba(215,227,244,.45)" strokeWidth="1" /> : null}
          </g>
        )))}

        {/* cockpit glazing in the rounded nose */}
        <path d={m.cockpit} fill="#1a252e" stroke="#3b4c5a" strokeWidth="1.2" />
      </svg>
      </div>
      <div className="cabin-deck-legend" aria-hidden="true">
        <span><i className="key key--pax" /> Passenger</span>
        <span><i className="key key--crew" /> Cabin crew</span>
        <span><i className="key key--trolley" /> Service trolley</span>
        <span className="cabin-deck-live"><i /> {phase}</span>
      </div>
    </div>
  );
}
