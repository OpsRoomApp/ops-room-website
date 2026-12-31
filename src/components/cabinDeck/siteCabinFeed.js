/*
 * Website cabin feed: the app's cabin layout and motion payload, built in the
 * browser so the site can run the app's cabin module with no server.
 *
 * Layout data: app/data/cabin_layouts.json (A320, B777), turned into the chart
 * geometry by the same rules as app Cabin/Deck.cs BuildLayout + BuildChart.
 * Motion: the same entity payload shape as app Cabin/CabinMotion.cs Build
 * (phase, entities, trolley, door, timings). Phases run as one loop:
 * Boarding, Seated, Cruise (seated in flight), Cabin service,
 * Secure check landing, Deboarding.
 */

export const SITE_CABIN_TYPES = ['A320', 'B777'];

const PAX_STEP = 0.86;
const CREW_STEP = 0.78;
const CREW_SECURE_STEP = 0.60;

const PROFILES = {
  A320: {
    code: 'A320', rows: 30, letters: 'ABCDEF', aisles_at: [3], family: 'narrow',
    classes: { first: 3, business: 5, premium: 2, economy: 20 },
    capacity: 180, exits: [14, 16],
  },
  B777: {
    code: 'B777', rows: 42, letters: 'ABCDEFGHJK', aisles_at: [3, 7], family: 'wide',
    classes: { first: 2, business: 9, premium: 3, economy: 28 },
    capacity: 420, exits: [0, 20, 41],
  },
};

export const SITE_PHASES = [
  { key: 'boarding', phase: 'boarding', label: 'Boarding', duration: 34 },
  { key: 'seated', phase: 'seated', label: 'Seated', duration: 4 },
  { key: 'cruise', phase: 'seated', label: 'Seated · in flight', duration: 6 },
  { key: 'service', phase: 'service', label: 'Cabin service', duration: 10 },
  { key: 'landing', phase: 'secure', label: 'Secure check · landing', duration: 4 },
  { key: 'deboarding', phase: 'deboarding', label: 'Deboarding', duration: 14 },
];

export const SITE_CYCLE_SECONDS = SITE_PHASES.reduce((n, p) => n + p.duration, 0);
export const SITE_PHASE_START = SITE_PHASES.reduce((acc, p) => {
  acc[p.key] = acc.total;
  acc.total += p.duration;
  return acc;
}, { total: 0 });

function clampInt(v, a, b) { return v < a ? a : v > b ? b : v; }
function ramp(start, end) {
  const out = [];
  if (end === start) return out;
  const step = end > start ? 1 : -1;
  for (let v = start + step; step > 0 ? v <= end : v >= end; v += step) out.push(v);
  return out;
}

function classOfRow(row, plan) {
  let used = 0;
  for (const [key, count] of [['first', plan.first], ['business', plan.business], ['premium', plan.premium]]) {
    used += count;
    if (row < used) return key;
  }
  return 'economy';
}

function buildChart(p) {
  const letters = p.letters.split('');
  const aislesAt = new Set(p.aisles_at);
  const bands = [{ kind: 'wall' }];
  const aisleBands = [];
  for (let i = 0; i < letters.length; i += 1) {
    if (aislesAt.has(i)) { aisleBands.push(bands.length); bands.push({ kind: 'aisle' }); }
    bands.push({ kind: 'letter', letter: letters[i] });
  }
  if (aisleBands.length === 0) {
    const middle = Math.floor(bands.length / 2);
    aisleBands.push(middle);
    bands.splice(middle, 0, { kind: 'aisle' });
  }
  aisleBands.sort((a, b) => a - b);
  bands.push({ kind: 'wall' });
  const nBands = bands.length;
  const rows = p.rows;
  const cols = rows + 6;
  const cells = [];
  const put = (r, c, t, door) => {
    const cell = { r, c, t };
    if (door) cell.door = door;
    cells.push(cell);
  };

  // walls: doors and emergency exit plates
  for (const r of [0, nBands - 1]) {
    put(r, 2, 'Door', r === 0 ? '1R' : '1L');
    put(r, cols - 3, 'Door', r === 0 ? '2R' : '2L');
  }
  const exitCols = [...new Set(p.exits.map((c) => c + 3))].sort((a, b) => a - b);
  for (const col of exitCols) {
    for (const r of [0, nBands - 1]) put(r, col, 'Emergency Exit');
  }

  const firstBand = 1;
  const lastBand = nBands - 2;
  const center = aisleBands.reduce((a, b) => a + b, 0) / Math.max(1, aisleBands.length);
  const floor = Math.floor(center);
  const cockpitBands = new Set([floor - 1, floor, floor + 1]);
  cockpitBands.delete(0);
  cockpitBands.delete(nBands - 1);

  for (let r = 1; r < nBands - 1; r += 1) {
    // front bowl
    if (r === firstBand) { put(r, 0, 'Intercom'); put(r, 1, 'Galley'); put(r, 2, 'Aisle'); }
    else if (r === firstBand + 1) { put(r, 0, 'Aisle'); put(r, 1, 'Kitchen'); put(r, 2, 'Aisle'); }
    else if (cockpitBands.has(r)) { put(r, 0, 'Cockpit'); put(r, 1, 'Aisle'); put(r, 2, 'Aisle'); }
    else if (r === lastBand) { put(r, 0, 'Aisle'); put(r, 1, 'Galley'); put(r, 2, 'Aisle'); }
    else { put(r, 0, 'Aisle'); put(r, 1, 'Aisle'); put(r, 2, 'Aisle'); }
    // tail bowl
    if (r === firstBand) { put(r, cols - 3, 'Aisle'); put(r, cols - 2, 'Galley'); put(r, cols - 1, 'Toilet'); }
    else if (r === firstBand + 1) { put(r, cols - 3, 'Aisle'); put(r, cols - 2, 'Kitchen'); put(r, cols - 1, 'Aisle'); }
    else if (r === firstBand + 2) { put(r, cols - 3, 'Aisle'); put(r, cols - 2, 'Aisle'); put(r, cols - 1, 'Intercom'); }
    else if (r === lastBand) { put(r, cols - 3, 'Aisle'); put(r, cols - 2, 'Galley'); put(r, cols - 1, 'Aisle'); }
    else { put(r, cols - 3, 'Aisle'); put(r, cols - 2, 'Aisle'); put(r, cols - 1, 'Aisle'); }
  }

  return { bands, aisleBands, nBands, cols, cells };
}

export function buildSiteGeometry(code) {
  const p = PROFILES[code] || PROFILES.A320;
  const chart = buildChart(p);
  const letters = p.letters.split('');
  const letterBand = {};
  chart.bands.forEach((b, i) => { if (b.kind === 'letter') letterBand[b.letter] = i; });
  const seatBands = chart.bands.map((b) => (b.kind === 'letter' ? b.letter : b.kind));
  const rowCol = (row) => Math.max(3, Math.min(chart.cols - 4, 3 + row));

  const seats = [];
  for (let row = 0; row < p.rows; row += 1) {
    const cls = classOfRow(row, p.classes);
    for (const letter of letters) {
      seats.push({
        id: `${row + 1}${letter}`, row, letter, cls,
        band: letterBand[letter], col: rowCol(row),
      });
    }
  }

  // Band 0 is the top wall (aircraft right side), the last band is the bottom
  // wall (aircraft left side), so bottom doors are 1L and 2L, top doors 1R and 2R.
  const doors = [
    { id: '1R', at: [0, 2] },
    { id: '1L', at: [chart.nBands - 1, 2] },
    { id: '2R', at: [0, chart.cols - 3] },
    { id: '2L', at: [chart.nBands - 1, chart.cols - 3] },
  ];
  const toilet = chart.cells
    .filter((c) => c.t === 'Toilet')
    .sort((a, b) => (a.r - b.r) || (a.c - b.c))[0];

  return {
    rows: p.rows, cols: chart.cols, bands: chart.nBands,
    aisle_band: chart.aisleBands[0], aisle_bands: chart.aisleBands.slice(),
    family: p.family, band_kinds: seatBands,
    cells: chart.cells, seats, doors,
    lav_cell: toilet ? [toilet.r, toilet.c] : [Math.max(1, chart.nBands - 2), chart.cols - 1],
  };
}

function geoInfo(geometry) {
  const aisleBands = geometry.aisle_bands && geometry.aisle_bands.length
    ? geometry.aisle_bands.slice().sort((a, b) => a - b)
    : [geometry.aisle_band];
  const doorCells = {};
  (geometry.cells || []).forEach((c) => {
    if (c.t === 'Door' && c.door) doorCells[c.door] = [c.r, c.c];
  });
  const nBands = geometry.bands;
  const cols = geometry.cols;
  // Stand cell: one band inboard of each door cell, in the aisle entry column.
  const standOf = (r, c) => [r >= nBands - 1 ? Math.max(1, nBands - 2) : Math.min(nBands - 2, 1), c];
  const doorStands = {};
  Object.keys(doorCells).forEach((id) => { doorStands[id] = standOf(doorCells[id][0], doorCells[id][1]); });
  if (!doorStands['1L']) doorStands['1L'] = [Math.max(1, nBands - 2), 2];
  if (!doorStands['1R']) doorStands['1R'] = [1, 2];
  if (!doorStands['2L']) doorStands['2L'] = [Math.max(1, nBands - 2), Math.max(2, cols - 3)];
  if (!doorStands['2R']) doorStands['2R'] = [1, Math.max(2, cols - 3)];
  const nearestAisle = (band) => {
    let best = aisleBands[0];
    let gap = Math.abs(band - best);
    for (let i = 1; i < aisleBands.length; i += 1) {
      const g = Math.abs(band - aisleBands[i]);
      if (g < gap) { best = aisleBands[i]; gap = g; }
    }
    return best;
  };
  const seen = new Set();
  const safeCells = [];
  (geometry.cells || []).forEach((c) => {
    if (!['Galley', 'Kitchen', 'Intercom'].includes(c.t)) return;
    if (aisleBands.includes(c.r)) return;
    const k = `${c.r},${c.c}`;
    if (seen.has(k)) return;
    seen.add(k);
    safeCells.push([c.r, c.c]);
  });
  safeCells.sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]));
  return { aisleBands, aisle: aisleBands[0], doorCells, doorStands, nearestAisle, nBands, cols, safeCells };
}

function rowCol(geometry, row) { return Math.max(3, Math.min(geometry.cols - 4, 3 + row)); }

// App CabinSim.PathOf (single aisle).
function pathOfSingle(start, end, geometry, info) {
  const aisle = info.aisle;
  const cols = geometry.cols;
  const nB = geometry.bands;
  const s = [clampInt(start[0], 0, nB - 1), clampInt(start[1], 0, cols - 1)];
  const e = [clampInt(end[0], 0, nB - 1), clampInt(end[1], 0, cols - 1)];
  const path = [];
  const step = (r, c) => {
    const last = path[path.length - 1];
    if (!last || last[0] !== r || last[1] !== c) path.push([r, c]);
  };
  if (s[0] === e[0] && (e[1] <= 2 || e[1] >= cols - 3)) {
    for (const col of ramp(s[1], e[1])) step(s[0], col);
    return path;
  }
  s[1] = Math.max(2, s[1]);
  e[1] = Math.max(2, e[1]);
  const cur = [s[0], s[1]];
  if (cur[0] !== aisle) { for (const band of ramp(cur[0], aisle)) step(band, cur[1]); cur[0] = aisle; }
  if (cur[1] !== e[1]) { for (const col of ramp(cur[1], e[1])) step(aisle, col); cur[1] = e[1]; }
  if (cur[0] !== e[0]) { for (const band of ramp(cur[0], e[0])) step(band, e[1]); }
  return path;
}

// App CabinSim.PathOfMulti (two aisles, wide body).
function pathOfMulti(start, end, geometry, info) {
  const cols = geometry.cols;
  const nB = geometry.bands;
  const s = [clampInt(start[0], 0, nB - 1), clampInt(start[1], 0, cols - 1)];
  const e = [clampInt(end[0], 0, nB - 1), clampInt(end[1], 0, cols - 1)];
  const path = [];
  const step = (r, c) => {
    const last = path[path.length - 1];
    if (!last || last[0] !== r || last[1] !== c) path.push([r, c]);
  };
  const isAisle = (band) => info.aisleBands.includes(band);
  const entryColumn = (col) => col <= 2 || col >= cols - 3;
  const sAisle = isAisle(s[0]);
  const eAisle = isAisle(e[0]);
  const sEntry = entryColumn(s[1]);
  const eEntry = entryColumn(e[1]);
  const aS = info.nearestAisle(s[0]);
  const aE = info.nearestAisle(e[0]);
  let cur = [s[0], s[1]];
  if (!sAisle) {
    if (sEntry) { for (const band of ramp(s[0], aS)) step(band, s[1]); }
    else step(aS, s[1]);
    cur = [aS, s[1]];
  }
  const targetAisle = eAisle ? e[0] : aE;
  if (cur[0] !== targetAisle) {
    let crossCol = sEntry && !eEntry ? s[1] : eEntry ? e[1] : ((s[1] + e[1]) / 2 < cols / 2 ? 2 : cols - 3);
    if (crossCol <= 2) crossCol = 2;
    else if (crossCol >= cols - 3) crossCol = cols - 3;
    for (const col of ramp(cur[1], crossCol)) step(cur[0], col);
    for (const band of ramp(cur[0], targetAisle)) step(band, crossCol);
    cur = [targetAisle, crossCol];
  }
  for (const col of ramp(cur[1], e[1])) step(cur[0], col);
  if (!eAisle && eEntry) { for (const band of ramp(cur[0], e[0])) step(band, e[1]); }
  return path;
}

function pathOf(start, end, geometry, info) {
  if (info.aisleBands.length > 1) return pathOfMulti(start, end, geometry, info);
  return pathOfSingle(start, end, geometry, info);
}

function crewStations(geometry, info) {
  const wide = geometry.family === 'wide';
  const count = wide ? 8 : 4;
  const rows = geometry.rows;
  const cols = geometry.cols;
  const stations = [];
  for (let i = 0; i < count; i += 1) {
    let station;
    let role;
    if (i === 0) { station = [1, 2]; role = 'Purser'; }
    else if (i === 1) { station = [Math.max(1, geometry.bands - 2), Math.max(2, cols - 3)]; role = 'Cabin crew'; }
    else {
      const mids = count - 2;
      const j = i - 2;
      const frac = (j + 1) / (mids + 1);
      const col = rowCol(geometry, Math.round(frac * (rows - 1)));
      const bands = info.aisleBands.length ? info.aisleBands : [info.aisle];
      station = [bands[j % bands.length], col];
      role = 'Cabin crew';
    }
    stations.push({
      id: `C${i + 1}`, name: `Crew ${i + 1}`, role, station,
      stationIndex: i,
    });
  }
  return stations;
}

function seatsByRow(geometry) {
  const map = {};
  geometry.seats.forEach((s) => { map[`${s.row}-${s.letter}`] = s; });
  return map;
}

// Walkers sit in aisle-adjacent seats, so their sideways step crosses no
// other seat cell. Walking passengers never pass through seated passengers.
function pickAisleWalkers(geometry, count, rowLimit) {
  const aisles = geometry.aisle_bands && geometry.aisle_bands.length ? geometry.aisle_bands : [geometry.aisle_band];
  const adjacent = new Set();
  aisles.forEach((ab) => { adjacent.add(ab - 1); adjacent.add(ab + 1); });
  const letters = [];
  geometry.seats.forEach((s) => { if (!letters.includes(s.letter)) letters.push(s.letter); });
  letters.sort((a, b) => {
    const sa = geometry.seats.find((s) => s.letter === a);
    const sb = geometry.seats.find((s) => s.letter === b);
    return sa.band - sb.band;
  });
  const byKey = seatsByRow(geometry);
  const rows = Math.min(geometry.rows, rowLimit);
  const candidates = [];
  for (let row = 0; row < rows; row += 1) {
    for (const letter of letters) {
      const seat = byKey[`${row}-${letter}`];
      if (seat && adjacent.has(seat.band)) candidates.push(seat);
    }
  }
  const out = [];
  if (!candidates.length) return out;
  for (let i = 0; i < count; i += 1) {
    const seat = candidates[Math.floor((i * candidates.length) / count)];
    if (seat && !out.some((o) => o.seat.id === seat.id)) out.push({ seat, index: out.length });
  }
  return out;
}

function seatActivity(index) {
  if (index % 11 === 0) return 'Drinking';
  if (index % 13 === 0) return 'Eating';
  if (index % 17 === 0) return 'Watching a movie';
  return '';
}

function makePax(seat, index, pose, at, extra) {
  return Object.assign({
    id: `P-${seat.id}`, kind: 'pax', name: seat.id, seat: seat.id,
    seat_cell: [seat.band, seat.col], cls: seat.cls, type: 'standard',
    luggage: '', activity: '', belted: pose === 'sit', ill: false,
    state: pose === 'sit' ? 'seated' : 'boarding',
    pose, mode: pose === 'sit' ? 'seated' : 'boarding',
    at, start: pose === 'sit' ? null : at, path: [], index: 0, total: 0,
    face: pose === 'sit' ? [0, -1] : [0, 0],
  }, extra || {});
}

function sittingPax(geometry) {
  return geometry.seats.map((s, i) => makePax(s, i, 'sit', [s.band, s.col], { activity: seatActivity(i) }));
}

function makeCrew(c, pose, at, face, extra) {
  const path = extra && extra.path ? extra.path : [];
  return {
    id: c.id, kind: 'crew', name: c.name, role: c.role,
    task: (extra && extra.task) || 'stand', task_label: (extra && extra.task_label) || 'Standby',
    door: (extra && extra.door) || null, pose, mode: (extra && extra.mode) || 'stand',
    at, start: at, path, index: 0, total: path.length,
    step_s: (extra && extra.step_s) || CREW_STEP,
    station: c.station, target: (extra && extra.target) || at,
    face: face || [0, -1], lead: !!(extra && extra.lead), tray: !!(extra && extra.tray),
  };
}

// Crew who are not walking rest at galley / intercom stations, off the aisle
// and off the seat cells, so they never block walkers.
function restPositions(info, crews) {
  const used = new Set();
  return crews.map((c) => {
    let best = c.station;
    let bestD = 1e9;
    for (const cell of info.safeCells) {
      const k = `${cell[0]},${cell[1]}`;
      if (used.has(k)) continue;
      const d = Math.abs(cell[0] - c.station[0]) + Math.abs(cell[1] - c.station[1]);
      if (d < bestD) { bestD = d; best = cell; }
    }
    used.add(`${best[0]},${best[1]}`);
    return best;
  });
}

function doorPayload(g, open, welcome, farewell) {
  const bottom = g.bands - 1;
  return {
    id: '1L', open, welcome, farewell,
    at: [bottom, 2], stand: [Math.max(1, bottom - 1), 2], dir: [-1, 0],
  };
}

// Small deterministic hash so each passenger keeps their own pace and delay.
function seedHash(str) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i += 1) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
// Own walking pace per passenger: 0.78 to 1.00 seconds per cabin cell.
function paxStep(id) {
  return 0.78 + ((seedHash('step|' + id) % 1000) / 1000) * 0.22;
}
function jitter(id, span) {
  return ((seedHash('delay|' + id) % 1000) / 1000) * span;
}
// Deboarding pace: a brisk walk out, 0.52 to 0.62 seconds per cell.
function deboardStep(id) {
  return 0.52 + ((seedHash('dstep|' + id) % 1000) / 1000) * 0.10;
}

function phaseFor(t) {
  let acc = 0;
  for (const p of SITE_PHASES) {
    if (t < acc + p.duration) return { def: p, local: t - acc };
    acc += p.duration;
  }
  const last = SITE_PHASES[SITE_PHASES.length - 1];
  return { def: last, local: last.duration - 0.001 };
}

export function buildSiteMotion(code, geometry, t) {
  const g = geometry; // geometry payload from buildSiteGeometry
  const info = geoInfo(g);
  const { def, local } = phaseFor(((t % SITE_CYCLE_SECONDS) + SITE_CYCLE_SECONDS) % SITE_CYCLE_SECONDS);
  const crews = crewStations(g, info);
  const rests = restPositions(info, crews);
  const count = (n) => ({ aboard: n, planned: g.seats.length, seated: n, walking: 0, crew: crews.length });
  const base = {
    ok: true, model: true, demo: true, type: code,
    phase: def.phase, phase_label: def.label, phase_detail: '',
    timings: {
      pax_step_s: PAX_STEP, crew_step_s: CREW_STEP, crew_secure_s: CREW_SECURE_STEP,
      sit_glide_ms: 650, sit_settle_ms: 260, source: 'site cabin feed',
    },
    geometry: g,
    entities: [], trolley: null, requests: [], events: [], stages: [], doors: [],
    cabin_secure: def.key !== 'boarding',
    landing_secure: def.key === 'landing' || def.key === 'deboarding',
    airborne: def.key === 'service' || def.key === 'cruise',
    seatbelt: def.key !== 'service' && def.key !== 'cruise',
  };

  const seats = g.seats;
  const byId = {};
  seats.forEach((s) => { byId[s.id] = s; });

  if (def.key === 'boarding') {
    const stand = [Math.max(1, g.bands - 2), 2];
    // Row range kept front to mid cabin so every walker is seated inside the
    // 34 s Boarding phase with margin for their own pace and pauses.
    // Start delays about one second apart: each new passenger reaches the door
    // after the one ahead has moved on, so nobody appears on top of anybody.
    const walkers = pickAisleWalkers(g, 9, Math.max(10, g.rows - (g.family === 'wide' ? 32 : 16)));
    const walkerBySeat = {};
    walkers.forEach((w, i) => {
      walkerBySeat[w.seat.id] = {
        index: i,
        delay: 0.15 + i * 1.35 + jitter(w.seat.id, 0.12),
        stepS: paxStep(w.seat.id),
        path: pathOf(stand, [w.seat.band, w.seat.col], g, info),
      };
    });
    let walking = 0;
    let seated = 0;
    seats.forEach((seat, i) => {
      const w = walkerBySeat[seat.id];
      if (!w) {
        seated += 1;
        base.entities.push(makePax(seat, i, 'sit', [seat.band, seat.col], { activity: seatActivity(i) }));
        return;
      }
      const age = local - w.delay;
      // Not yet started: still airside, so no entity is shown at all.
      if (age < 0) return;
      const step = Math.floor(age / w.stepS);
      if (step >= w.path.length) {
        seated += 1;
        base.entities.push(makePax(seat, i, 'sit', [seat.band, seat.col], { activity: seatActivity(i) }));
        return;
      }
      walking += 1;
      base.entities.push(makePax(seat, i, 'walk', [stand[0], stand[1]], {
        mode: 'boarding', start: [stand[0], stand[1]], path: w.path, index: step, total: w.path.length,
        step_s: w.stepS, luggage: w.index % 3 === 0 ? 'carry-on' : '', state: 'boarding',
      }));
    });
    crews.forEach((c) => {
      if (c.stationIndex === 0) {
        base.entities.push(makeCrew(c, 'welcome', [stand[0], stand[1]], [1, 0], {
          task: 'boarding', task_label: 'Welcome at door', door: '1L', mode: 'boarding', target: [stand[0], stand[1]],
        }));
      } else {
        const rest = rests[c.stationIndex];
        base.entities.push(makeCrew(c, 'stow', rest, [0, -1], {
          task: 'boarding', task_label: 'Stowing cabin', mode: 'boarding', target: rest,
        }));
      }
    });
    base.door = doorPayload(g, true, true, false);
    base.phase_detail = `Welcome at door 1L · ${walking} walking to seats · ${g.seats.length - walking} aboard`;
    base.counts = { ...count(g.seats.length - walking), seated, walking };
  } else if (def.key === 'seated' || def.key === 'cruise') {
    base.entities = sittingPax(g);
    const cruise = def.key === 'cruise';
    crews.forEach((c) => {
      const rest = rests[c.stationIndex];
      if (c.stationIndex === 0) {
        base.entities.push(makeCrew(c, 'sit', rest, [0, -1], { task: 'seated', task_label: 'Seated', mode: 'seated', target: rest }));
      } else if (cruise) {
        base.entities.push(makeCrew(c, 'monitor', rest, [0, -1], { task: 'monitoring', task_label: 'Monitoring the cabin', mode: 'monitoring', target: rest }));
      } else {
        base.entities.push(makeCrew(c, 'stand', rest, [0, -1], { task: 'monitoring', task_label: 'Cabin secure', mode: 'monitoring', target: rest }));
      }
    });
    base.door = doorPayload(g, false, false, false);
    base.phase_detail = cruise ? 'Crew monitoring the cabin · cruise' : `${g.seats.length} of ${g.seats.length} aboard · all seated`;
    base.counts = count(g.seats.length);
  } else if (def.key === 'service') {
    base.entities = sittingPax(g);
    const leadCrew = crews[2];
    const trayCrew = crews[3] || crews[crews.length - 1];
    const leadBand = info.aisleBands[0];
    const trayBand = info.aisleBands.length > 1 ? info.aisleBands[info.aisleBands.length - 1] : info.aisleBands[0];
    const leadStart = [leadBand, 4];
    const leadPath = [];
    for (let col = 5; col <= g.cols - 4; col += 1) leadPath.push([leadBand, col]);
    const trayStart = [trayBand, 2];
    const trayPath = [];
    for (let col = 3; col <= g.cols - 4; col += 1) trayPath.push([trayBand, col]);
    const leadCol = Math.min(g.cols - 4, 4 + Math.floor(local / CREW_STEP));
    const rowNow = Math.max(1, Math.min(g.rows, 3 + (leadCol - 3) + 1));
    crews.forEach((c) => {
      if (c.id === leadCrew.id) {
        base.entities.push(makeCrew(c, 'walk', leadStart, [0, 0], {
          task: 'service', task_label: 'Service trolley', mode: 'service',
          path: leadPath, lead: true, step_s: CREW_STEP,
        }));
      } else if (c.id === trayCrew.id) {
        base.entities.push(makeCrew(c, 'walk', trayStart, [0, 0], {
          task: 'service', task_label: 'Tray service', mode: 'service',
          path: trayPath, tray: true, step_s: CREW_STEP,
        }));
      } else {
        const rest = rests[c.stationIndex];
        base.entities.push(makeCrew(c, 'serve', rest, [0, 1], {
          task: 'service', task_label: 'Serving the cabin', mode: 'service', target: rest,
        }));
      }
    });
    base.trolley = {
      active: true, service: 'meal', label: 'Meal', row: rowNow, rows: g.rows,
      progress: Math.min(1, local / def.duration), served: Math.max(0, rowNow - 1), total: g.rows,
      hold: false, crew: leadCrew.id, second: trayCrew.id, at: [leadBand, leadCol],
    };
    base.door = doorPayload(g, false, false, false);
    base.phase_detail = `Meal service · row ${rowNow} of ${g.rows}, trolley along the aisle`;
    base.counts = { ...count(g.seats.length), walking: 2 };
  } else if (def.key === 'landing') {
    base.entities = sittingPax(g);
    const walker = crews[1];
    const band = info.aisleBands.length > 1 ? info.aisleBands[info.aisleBands.length - 1] : info.aisleBands[0];
    const start = [band, g.cols - 4];
    const path = [];
    for (let col = g.cols - 5; col >= 4; col -= 1) path.push([band, col]);
    crews.forEach((c) => {
      if (c.id === walker.id) {
        base.entities.push(makeCrew(c, 'walk', start, [0, 0], {
          task: 'landing', task_label: 'Landing secure', mode: 'landing',
          path, step_s: CREW_SECURE_STEP,
        }));
      } else {
        const rest = rests[c.stationIndex];
        base.entities.push(makeCrew(c, 'secure', rest, [0, -1], {
          task: 'landing', task_label: 'Landing secure', mode: 'landing',
          step_s: CREW_SECURE_STEP, target: rest,
        }));
      }
    });
    base.door = doorPayload(g, false, false, false);
    base.phase_detail = 'Cabin crew walking the aisle · Landing secure';
    base.counts = { ...count(g.seats.length), walking: 1 };
  } else if (def.key === 'deboarding') {
    const stand = [Math.max(1, g.bands - 2), 2];
    const exitCell = info.doorCells['1L'] || [g.bands - 1, 2];
    // Front rows only and a brisk pace, so every deboarder is out inside the
    // 14 s Deboarding phase.
    const walkers = pickAisleWalkers(g, 10, Math.max(4, g.family === 'wide' ? 6 : 10));
    const walkerBySeat = {};
    walkers.forEach((w, i) => {
      walkerBySeat[w.seat.id] = {
        index: i,
        delay: i * 0.25 + jitter(w.seat.id, 0.12),
        stepS: deboardStep(w.seat.id),
        path: pathOf([w.seat.band, w.seat.col], exitCell, g, info),
      };
    });
    let walking = 0;
    let gone = 0;
    seats.forEach((seat, i) => {
      const w = walkerBySeat[seat.id];
      if (!w) {
        base.entities.push(makePax(seat, i, 'sit', [seat.band, seat.col], { activity: seatActivity(i) }));
        return;
      }
      const age = local - w.delay;
      // Before their turn they stay in their seat: the walk starts at the seat
      // cell, so nobody pops from seat to aisle.
      if (age < 0) {
        base.entities.push(makePax(seat, i, 'sit', [seat.band, seat.col], { activity: seatActivity(i) }));
        return;
      }
      // Small grace window so the view can finish the last steps out of the door.
      if (age >= (w.path.length + 2.5) * w.stepS) { gone += 1; return; }
      const step = Math.min(w.path.length - 1, Math.floor(age / w.stepS));
      walking += 1;
      base.entities.push(makePax(seat, i, 'walk', [seat.band, seat.col], {
        mode: 'deboarding', start: [seat.band, seat.col], path: w.path, index: step, total: w.path.length,
        step_s: w.stepS, luggage: '', state: 'deboarding', activity: 'Deboarding', belted: false,
      }));
    });
    crews.forEach((c) => {
      if (c.stationIndex === 0) {
        base.entities.push(makeCrew(c, 'farewell', [stand[0], stand[1]], [1, 0], {
          task: 'farewell', task_label: 'Farewell at door', door: '1L', mode: 'deboarding',
        }));
      } else {
        const rest = rests[c.stationIndex];
        base.entities.push(makeCrew(c, 'sit', rest, [0, -1], {
          task: 'seated', task_label: 'Seated', mode: 'seated', target: rest,
        }));
      }
    });
    base.door = doorPayload(g, true, false, true);
    const still = g.seats.length - walking - gone;
    base.phase_detail = `Leaving at door 1L · ${walking > 0 ? `${walking} walking out · ` : ''}${still} still aboard`;
    base.counts = { ...count(still), walking };
  }

  return base;
}

export function buildSitePayloadAtTime(code, t, geometry) {
  return buildSiteMotion(code, geometry || buildSiteGeometry(code), t);
}
