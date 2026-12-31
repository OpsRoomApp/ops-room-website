/* OPS ROOM · Cabin motion view (/cabin)
   Canvas 2D top-down cabin plan in the visual language of a professional airline
   seat map (see docs/CABIN_ART.md): a dark graphite chart, flat seat tiles in
   class colours with a backrest bar and headrest notch, a recessed aisle strip,
   wall rails with door and exit plates, and small, correctly proportioned
   top-down people (flat tiles, hair and a small face crescent, no outlines) sitting in the seats and walking the
   aisle. A service trolley moves with the crew. All motion follows
   GET /api/cockpit/cabin/motion, built from the live cabin model. */
export function createAppCabin(options) {
  'use strict';
  var opts = options || {};

  // ---------- small helpers -------------------------------------------------
  function hash32(str) {
    var h = 2166136261 >>> 0;
    for (var i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function hexToRgb(hex) {
    var s = hex.replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    var n = parseInt(s, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function shade(hex, f) {
    var c = hexToRgb(hex);
    var r = Math.max(0, Math.min(255, Math.round(c[0] * f)));
    var g = Math.max(0, Math.min(255, Math.round(c[1] * f)));
    var b = Math.max(0, Math.min(255, Math.round(c[2] * f)));
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerpAngle(a, b, t) {
    var d = b - a;
    while (d > Math.PI) d -= Math.PI * 2;
    while (d < -Math.PI) d += Math.PI * 2;
    return a + d * t;
  }
  function sameCell(a, b) { return a && b && a[0] === b[0] && a[1] === b[1]; }
  function roundRect(c, x, y, w, h, r) {
    var rr = typeof r === 'number' ? [r, r, r, r] : r;
    var tl = Math.min(rr[0], w / 2, h / 2), tr = Math.min(rr[1], w / 2, h / 2);
    var br = Math.min(rr[2], w / 2, h / 2), bl = Math.min(rr[3], w / 2, h / 2);
    c.beginPath();
    c.moveTo(x + tl, y);
    c.lineTo(x + w - tr, y); c.quadraticCurveTo(x + w, y, x + w, y + tr);
    c.lineTo(x + w, y + h - br); c.quadraticCurveTo(x + w, y + h, x + w - br, y + h);
    c.lineTo(x + bl, y + h); c.quadraticCurveTo(x, y + h, x, y + h - bl);
    c.lineTo(x, y + tl); c.quadraticCurveTo(x, y, x + tl, y);
    c.closePath();
  }

  // ---------- palette (OPS ROOM cabin plan) ----------------------------------
  // Seat tile tones: rim = outer frame edge, body = cushion, bar = backrest,
  // glint = thin light line along the leading edge of the cushion.
  // All classes share one neutral graphite tile so seat colour never competes
  // with passenger colour. Class is shown only by the subtle band tint.
  var SEAT_TILE = { rim: '#4d5359', body: '#2f3337', bar: '#1f2225', glint: '#8d959d' };
  var SEAT = {
    first: SEAT_TILE, business: SEAT_TILE, premium: SEAT_TILE, economy: SEAT_TILE,
  };
  var CLASS_TINT = '#58b7ff';
  function classTintAlpha(cls) {
    return cls === 'first' ? 0.20 : cls === 'business' ? 0.14 : cls === 'premium' ? 0.09 : 0.04;
  }
  var CLASS_ORDER = ['first', 'business', 'premium', 'economy'];
  var CLASS_LABEL = { first: 'FIRST', business: 'BUSINESS', premium: 'PREMIUM', economy: 'ECONOMY' };
  var INK = {
    title: '#c9c9c9', dim: '#8a8a8a', label: '#b3b3b3', plateText: '#b9e4cc',
    accent: '#9cc9f9', accentHi: '#d8e8fb',
    hull: '#0e1318', hullLine: '#4a5560', floor: '#191d22', floorLine: '#232323',
    rail: '#3a3a3a', aisle: '#0f0f0f', aisleLine: '#272727',
    galley: '#2a2a2a', galleyLine: '#3d3d3d', galleyRidge: '#1f1f1f',
    kitchen: '#262626', toilet: '#2e2e2e', plate: '#1b1b1b', plateLine: '#444444',
    door: '#1c1c1c', doorLine: '#454545', exitBg: '#1b3a2c', exitLine: '#559e77',
  };
  // Site option: Round 2 dim airframe (hull, wings, tailplane, pods) so the seat
  // plan and class bands stay the brightest layer. App palette is the default.
  var DIM_AIR = {
    hull: '#0c131b', hullLine: '#384c62', part: '#0e1620', partLine: '#2c3f55', podLine: '#324861',
    cockpit: '#121b24', cockpitLine: '#2b3a48', glare: '#3f566c',
  };
  var SANS = '"Segoe UI","Inter","Helvetica Neue",Arial,sans-serif';
  var MONO = '"Cascadia Mono","Consolas","SFMono-Regular",monospace';

  // People: restrained, low-saturation clothing; natural skin and hair tones.
  var SKIN = ['#e3bd9b', '#d4a983', '#bd8d68', '#a1714f', '#7f5a41', '#ecd0b6'];
  var HAIR = ['#17130f', '#221a14', '#31231a', '#40301f', '#5b4128', '#7a5c3a', '#96876f', '#b9b3a8', '#2a2228', '#4a3527'];
  // Passengers wear neutral cool greys only, never a class colour.
  var CLOTHES = ['#5d636b', '#6a7078', '#565c64', '#737a82', '#4d535b', '#626870', '#585f66', '#7a8088'];
  var TROUSERS = ['#242424', '#2b2b2b', '#323232', '#2e2b28', '#26282b'];
  var CREW_CLOTH = '#223449', CREW_BAR = '#9cc9f9';
  // Airline crew uniforms: the jacket takes the calm airline accent sampled from
  // the active background (/api/interface/theme), darkened so it reads as cloth.
  // The shoulder bars use the cool app accent unless an active airline accent
  // sits in the warm band itself.
  var CREW_CLOTH_FACTOR = 0.52;
  var CREW_BAR_HUE_MIN = 25, CREW_BAR_HUE_MAX = 65;
  var crewColours = { cloth: CREW_CLOTH, bar: CREW_BAR };
  var crewThemeBusy = false;

  function isHex6(s) { return typeof s === 'string' && /^#[0-9a-fA-F]{6}$/.test(s); }
  function hexMix(hex, f) {
    var c = hexToRgb(hex);
    return '#' + [c[0], c[1], c[2]].map(function (v) {
      return ('0' + clamp(Math.round(v * f), 0, 255).toString(16)).slice(-2);
    }).join('');
  }
  function hueDeg(hex) {
    var c = hexToRgb(hex), r = c[0] / 255, g = c[1] / 255, b = c[2] / 255;
    var max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
    if (d === 0) return 0;
    var h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    h *= 60;
    return h < 0 ? h + 360 : h;
  }
  function crewPalette(theme) {
    if (theme && theme.active && isHex6(theme.accent)) {
      var cloth = hexMix(theme.accent, CREW_CLOTH_FACTOR), h = hueDeg(theme.accent);
      if (h >= CREW_BAR_HUE_MIN && h <= CREW_BAR_HUE_MAX)
        return { cloth: cloth, bar: isHex6(theme.accent_pale) ? theme.accent_pale : hexMix(theme.accent, 1.45) };
      return { cloth: cloth, bar: CREW_BAR };
    }
    return { cloth: CREW_CLOTH, bar: CREW_BAR };
  }
  function paintCrewLook(look) {
    look.cloth = crewColours.cloth;
    look.clothLite = shade(look.cloth, 1.20);
    look.clothDark = shade(look.cloth, 0.62);
  }
  if (opts.theme && typeof opts.theme.crewCloth === 'string') crewColours.cloth = opts.theme.crewCloth;
  if (opts.theme && typeof opts.theme.crewBar === 'string') crewColours.bar = opts.theme.crewBar;

  function lookOf(e) {
    var h = hash32(e.kind + '|' + (e.id || '') + '|' + (e.cls || ''));
    var look = {
      seed: h,
      skin: SKIN[(h >>> 2) % SKIN.length],
      hair: HAIR[(h >>> 5) % HAIR.length],
      longHair: ((h >>> 9) % 100) < 34,
      cloth: CLOTHES[(h >>> 12) % CLOTHES.length],
      trousers: TROUSERS[(h >>> 17) % TROUSERS.length],
    };
    if (e.kind === 'crew') {
      look.cloth = crewColours.cloth; look.trousers = '#1f1c17';
      look.hair = HAIR[(h >>> 5) % 4]; look.longHair = ((h >>> 9) % 100) < 20;
    }
    look.clothLite = shade(look.cloth, 1.20);
    look.clothDark = shade(look.cloth, 0.62);
    look.face = shade(look.skin, 0.80);
    look.trousersDark = shade(look.trousers, 0.75);
    look.shoe = '#12161d';
    return look;
  }

  // ---------- canvas / options ----------------------------------------------
  var canvas = opts.canvas;
  var ctx = canvas.getContext('2d');
  var host = opts.host || canvas.parentElement;

  // ---------- state ----------------------------------------------------------
  var motion = null;          // last good payload
  var geometry = null;
  var previewGeometryCache = null;
  var geoKey = '';
  var proj = null;
  var view = { w: 0, h: 0, dpr: 1 };
  var ents = {};              // id -> runtime figure state
  // Round 0.99.2: realistic human walking pace. The server still ticks its own model;
  // the view walks each figure at about 1 m/s (0.8 s per cabin cell) and lets a
  // passenger finish the last steps to the seat before sitting, so nobody jumps.
  // One source of truth: the server sends timings in the motion payload; these
  // values are only the fallback and match CabinSim.TIMINGS_PAX_STEP etc.
  var WALK_PAX_SECONDS = 0.86, WALK_CREW_SECONDS = 0.78, WALK_CREW_SECURE_SECONDS = 0.60;
  var SIT_GLIDE_MS = 650, SIT_SETTLE_MS = 260;
  var tr = { x: 0, y: 0, ang: 0, init: false };
  var bg = document.createElement('canvas');
  var seatedLayer = document.createElement('canvas');
  var seatedSig = '';
  var lastOk = 0;
  var lastFrame = 0;
  var stagesBuilt = '';
  var ordered = [];           // draw order ids (pax then crew)
  var docsInfo = null;        // last /api/dispatch-docs/status reply
  var docsIssueTried = false; // one automatic archive per page load
  var docsBusy = false;

  // ---------- projection -----------------------------------------------------
  // One frame for both orientations: the cabin runs along the "along" axis (u) and
  // the across-cabin bands (walls, seat letters, aisle) run along "across" (v).
  // Wide screens: fuselage runs left to right (nose left, port side up).
  // Narrow screens: fuselage runs top to bottom (nose up, port side left).
  function figMetrics(p) {
    var sw = clamp(p.ch * 0.55, 12, 18);                 // shoulder width (px), slimmer top-down body
    var d = clamp(p.ch * 0.34, 7, 13);                   // chest depth, front to back
    var hr = clamp(sw * 0.21, 2.8, 4.4);                 // head radius
    return { sw: sw, d: d, hr: hr };
  }
  // Round 8 cabin fix: per-type airliner deck shape. Nose and tail cone lengths,
  // wing root rows, span, sweep, engine style and high/low wing follow the type.
  // Row counts, seat letters, aisles and galleys come from the type layout.
  var TYPE_SHAPES = {
    ATR:    { nose: 5.0, tail: 8.0, root0: 0.40, root1: 0.60, span: 12.5, sweep: 0.55, high: true,  engines: 'prop' },
    A320:   { nose: 6.5, tail: 9.5, root0: 0.38, root1: 0.55, span: 11.0, sweep: 0.60, high: false, engines: 'jet' },
    B737:   { nose: 5.5, tail: 8.5, root0: 0.40, root1: 0.57, span: 10.5, sweep: 0.65, high: false, engines: 'jet' },
    A220:   { nose: 6.0, tail: 9.0, root0: 0.40, root1: 0.57, span: 10.5, sweep: 0.60, high: false, engines: 'jet' },
    E190:   { nose: 5.5, tail: 8.5, root0: 0.42, root1: 0.58, span: 9.0,  sweep: 0.62, high: false, engines: 'jet' },
    B77W:   { nose: 8.0, tail: 11.0, root0: 0.36, root1: 0.52, span: 16.0, sweep: 0.58, high: false, engines: 'jet' },
    B787:   { nose: 8.0, tail: 11.0, root0: 0.37, root1: 0.53, span: 16.0, sweep: 0.62, high: false, engines: 'jet' },
    A330:   { nose: 7.5, tail: 10.5, root0: 0.37, root1: 0.53, span: 16.0, sweep: 0.58, high: false, engines: 'jet' },
    A350:   { nose: 8.0, tail: 11.0, root0: 0.37, root1: 0.53, span: 17.0, sweep: 0.62, high: false, engines: 'jet' },
    A380:   { nose: 8.5, tail: 11.5, root0: 0.36, root1: 0.52, span: 18.0, sweep: 0.58, high: false, engines: 'quad' }
  };
  function shapeFor(type, bands) {
    var t = String(type || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    var key = '';
    if (t.indexOf('ATR') >= 0) key = 'ATR';
    else if (t.indexOf('A380') >= 0) key = 'A380';
    else if (t.indexOf('A350') >= 0) key = 'A350';
    else if (t.indexOf('A330') >= 0) key = 'A330';
    else if (t.indexOf('B78') >= 0 || t.indexOf('787') >= 0) key = 'B787';
    else if (t.indexOf('B77') >= 0 || t.indexOf('777') >= 0) key = 'B77W';
    else if (t.indexOf('A22') >= 0 || t.indexOf('BCS') >= 0) key = 'A220';
    else if (t.indexOf('E19') >= 0 || t.indexOf('E29') >= 0 || t.indexOf('190') >= 0) key = 'E190';
    else if (t.indexOf('B73') >= 0 || t.indexOf('737') >= 0) key = 'B737';
    else if (t.indexOf('A31') >= 0 || t.indexOf('A32') >= 0 || t.indexOf('A20') >= 0 || t.indexOf('A21') >= 0) key = 'A320';
    var sh = key ? TYPE_SHAPES[key] : (bands >= 11 ? TYPE_SHAPES.B77W : TYPE_SHAPES.A320);
    return { key: key || (bands >= 11 ? 'WIDE' : 'A320'), nose: sh.nose, tail: sh.tail, root0: sh.root0, root1: sh.root1,
      span: sh.span, sweep: sh.sweep, high: !!sh.high, engines: sh.engines };
  }
  function currentShape() {
    var t = (motion && motion.type) || (geometry && geometry.type) || '';
    return shapeFor(t, proj ? proj.bands : 9);
  }

  function makeProj() {
    if (!geometry) return null;
    var W = view.w, H = view.h;
    if (W < 40 || H < 40) return null;
    var rows = geometry.rows, cols = geometry.cols, bands = geometry.bands;
    var vertical = W < 640 && H > W * 0.85;
    var aisles = (geometry.aisle_bands && geometry.aisle_bands.length ? geometry.aisle_bands.slice() : [geometry.aisle_band]);
    aisles.sort(function (a, b) { return a - b; });
    var p = { vertical: vertical, rows: rows, cols: cols, bands: bands, aisle: geometry.aisle_band, aisles: aisles, midAisle: (aisles[0] + aisles[aisles.length - 1]) / 2, W: W, H: H };
    if (!vertical) {
      // A long chart strip: cells run along the fuselage and stay slightly wider
      // along than across. The stage is sized to the plan so no huge dead field
      // opens around the cabin.
      p.topPad = 16; p.botPad = 16; p.sidePad = 12;
      // Round 5: tight framing and true plan proportions. Row pitch 0.76 m,
      // seat band 0.42 m -> cw/ch = 0.52.
      var sh = shapeFor((motion && motion.type) || (geometry && geometry.type) || '', bands);
      p.shape = sh;
      // Owner outline: fuselage length 1888 ref units over the 1360 straight
      // section. Only the short wing root is drawn, 210 ref units across
      // (hull 120 wide), so the deck no longer reserves height for a full span.
      var lenF = 1888 / 1360, acrossF = 210 / 120;
      var availW = W - p.sidePad * 2, availH = H - p.topPad - p.botPad;
      var hBudget = (bands + 0.48) * 0.52 * acrossF;
      p.ch = Math.min(46, availW / (cols * lenF), availH / hBudget);
      p.cw = Math.min(p.ch * 0.55, p.ch * 0.52, availW / ((bands + 0.48) * acrossF), 30);
      p.ch = Math.max(10, p.ch); p.cw = Math.max(8, p.cw);
    } else {
      // Header band holds the title and class key; the straight cabin fits
      // below it to the row cell, with compact nose and tail caps.
      p.topPad = 46; p.botPad = 10; p.sidePad = 12;
      var acrossFv = 210 / 120;
      var refCwv = (120 / 1360) * cols / (bands + 0.48);
      p.ch = Math.min(26, (H - p.topPad - p.botPad) / cols);
      p.cw = Math.min(30, p.ch * 0.55, p.ch * refCwv, (W - p.sidePad * 2) / ((bands + 0.48) * acrossFv * 1.02));
      p.ch = Math.max(4.5, p.ch); p.cw = Math.max(8, p.cw);
    }
    // gw is the cabin length along the fuselage, gh the width across the bands.
    p.gw = cols * p.ch; p.gh = bands * p.cw;
    if (!vertical) {
      p.gx = Math.round((W - p.gw) / 2);
      p.gy = Math.round(p.topPad + (H - p.topPad - p.botPad - p.gh) / 2);
    } else {
      p.gx = Math.round((W - p.gh) / 2);
      p.gy = Math.round(p.topPad + (H - p.topPad - p.botPad - p.gw) / 2);
    }
    p.gap = Math.max(1.2, Math.min(2.4, p.ch * 0.05));
    p.fig = figMetrics(p);
    return p;
  }
  function ctr(b, c) {
    // Vertical layout is mirrored so port (left) stays on screen left when the nose points up.
    return proj.vertical
      ? [proj.gx + proj.gh - (b + 0.5) * proj.cw, proj.gy + (c + 0.5) * proj.ch]
      : [proj.gx + (c + 0.5) * proj.ch, proj.gy + (b + 0.5) * proj.cw];
  }
  function vec(db, dc) {
    return proj.vertical ? [-db * proj.cw, dc * proj.ch] : [dc * proj.ch, db * proj.cw];
  }
  function nearestAisle(band) {
    var list = (proj && proj.aisles && proj.aisles.length) ? proj.aisles : [proj.aisle];
    var best = list[0], gap = Math.abs(band - best);
    for (var i = 1; i < list.length; i++) {
      var g = Math.abs(band - list[i]);
      if (g < gap) { best = list[i]; gap = g; }
    }
    return best;
  }
  // Point in (along, across) pixels -> screen pixels.
  function pt(u, v) {
    return proj.vertical ? [proj.gx + proj.gh - v, proj.gy + u] : [proj.gx + u, proj.gy + v];
  }
  function cellRect(b, c) {
    return proj.vertical
      ? { x: proj.gx + proj.gh - (b + 1) * proj.cw, y: proj.gy + c * proj.ch, w: proj.cw, h: proj.ch }
      : { x: proj.gx + c * proj.ch, y: proj.gy + b * proj.cw, w: proj.ch, h: proj.cw };
  }
  function forwardAngle() {
    var f = vec(0, -1);
    return Math.atan2(f[1], f[0]);
  }
  // Axis-aligned screen rect for an (along, across) rectangle.
  function uvRect(u0, v0, u1, v1) {
    var a = pt(u0, v0), b = pt(u1, v1);
    return { x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(b[0] - a[0]), h: Math.abs(b[1] - a[1]) };
  }

  // ---------- static cabin (background layer) --------------------------------
  function rebuildBg() {
    var dpr = view.dpr, W = view.w, H = view.h;
    bg.width = Math.max(1, Math.round(W * dpr)); bg.height = Math.max(1, Math.round(H * dpr));
    var c = bg.getContext('2d');
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, W, H);
    if (!geometry || !proj) return;
    drawHull(c);
    drawFloor(c);
    drawFloorGrid(c);
    drawClassBands(c);
    drawCells(c);
    drawDoors(c);
    drawSeats(c);
    drawLabels(c);
    rebuildSeated();
  }

  // Geometry from the owner's a320-outline.svg (viewBox 0 0 2000 700,
  // centreline y=350, hull half-width 60, straight sides x=200..1560, nose tip
  // x=20, tail cone to blunt end x=1908, stub tips y=120/580).
  var REF_LEN = 1360, REF_HALF = 60;
  function hullGeom() {
    var padV = proj.cw * 0.24, gh = proj.gh, gw = proj.gw;
    var sx = gw / REF_LEN;
    var half = gh / 2 + padV;
    var sy = half / REF_HALF;
    return {
      sx: sx, sy: sy, half: half, mid: gh / 2, gw: gw,
      u0: -180 * sx, u1: gw + 348 * sx,
      nose: 180 * sx, tail: 348 * sx,
      noseV: 7, tailV: 8,
      v0: -padV, v1: gh + padV
    };
  }
  function hullPath(c) {
    var h = hullGeom();
    function P(x, y) {
      var u = (x - 200) * h.sx;
      // Vertical layout: compact nose and tail caps so the whole hull sits
      // between the label header and the bottom of the stage.
      if (proj.vertical) {
        if (x < 200) u = -h.noseV * ((200 - x) / 180);
        else if (x > 1560) u = h.gw + h.tailV * ((x - 1560) / 348);
      }
      return pt(u, h.mid + (y - 350) * h.sy);
    }
    function move(x, y) { var p = P(x, y); c.moveTo(p[0], p[1]); }
    function line(x, y) { var p = P(x, y); c.lineTo(p[0], p[1]); }
    function curve(x1, y1, x2, y2, x, y) {
      var a = P(x1, y1), b = P(x2, y2), p = P(x, y);
      c.bezierCurveTo(a[0], a[1], b[0], b[1], p[0], p[1]);
    }
    move(200, 290);
    curve(150, 292, 90, 300, 60, 320);
    curve(34, 337, 26, 345, 20, 350);
    curve(26, 355, 34, 363, 60, 380);
    curve(90, 400, 150, 408, 200, 410);
    line(1560, 410);
    curve(1650, 412, 1740, 388, 1840, 362);
    line(1908, 350);
    line(1840, 338);
    curve(1740, 312, 1650, 288, 1560, 290);
    c.closePath();
  }
  function drawHull(c) {
    var h = hullGeom(), gh = proj.gh, cw = proj.cw, ch = proj.ch;
    var k = Math.min(h.sx, h.sy);
    var dim = !!opts.dimAirframe;
    var air = dim ? DIM_AIR : { hull: INK.hull, hullLine: INK.hullLine, part: '#16222f', partLine: INK.hullLine, podLine: INK.hullLine, cockpit: '#1a252e', cockpitLine: '#3b4c5a', glare: '#668096' };
    var lwHull = dim ? Math.max(1.2, Math.min(2.5, 5 * k)) : Math.max(1.4, Math.min(3.0, 6 * k));
    var lwMid = dim ? Math.max(1.0, Math.min(2.2, 4 * k)) : Math.max(1.1, Math.min(2.6, 5 * k));
    function RP(x, y) { return pt((x - 200) * h.sx, h.mid + (y - 350) * h.sy); }
    function polyRef(pts, fill, stroke, lw) {
      c.beginPath();
      for (var i = 0; i < pts.length; i++) { var q = RP(pts[i][0], pts[i][1]); if (i) c.lineTo(q[0], q[1]); else c.moveTo(q[0], q[1]); }
      c.closePath(); c.fillStyle = fill; c.fill();
      if (stroke) { c.strokeStyle = stroke; c.lineWidth = lw || 1; c.stroke(); }
    }
    var sh2 = proj.shape || currentShape();
    var partFill = air.part, partLine = air.partLine;
    // Fuselage: parallel sides, long elliptical nose, tapered tail, blunt end.
    c.save();
    hullPath(c);
    c.fillStyle = air.hull; c.fill();
    c.lineWidth = lwHull; c.strokeStyle = air.hullLine; c.stroke();
    // Tailplane: a small pair of trapezoids on the tail cone, in proportion to
    // the short wing root (outboard about 46 ref units).
    polyRef([[1670, 350], [1795, 304], [1860, 304], [1800, 350]], partFill, partLine, lwMid);
    polyRef([[1670, 350], [1795, 396], [1860, 396], [1800, 350]], partFill, partLine, lwMid);
    // Round 5: only the wing root attached to the fuselage. Root chord about
    // 160 ref units along the fuselage, outboard about 40 ref units each side
    // (hull half width is 60). The full wing is not drawn.
    if (sh2.key === 'ATR' || sh2.high) {
      polyRef([[770, 291], [770, 250], [930, 250], [930, 291]], partFill, partLine, lwMid);
      polyRef([[770, 409], [770, 450], [930, 450], [930, 409]], partFill, partLine, lwMid);
    } else {
      polyRef([[770, 291], [812, 250], [930, 250], [930, 260], [900, 291]], partFill, partLine, lwMid);
      polyRef([[770, 409], [812, 450], [930, 450], [930, 440], [900, 409]], partFill, partLine, lwMid);
    }
    // Nose flight deck and windscreen inside the tapered nose.
    c.save();
    if (!proj.vertical) {
      var hg = hullGeom();
      var f0 = pt(-hg.nose * 0.58, gh * 0.5 - cw * 0.30), f1 = pt(-hg.nose * 0.58, gh * 0.5 + cw * 0.30);
      var f2 = pt(ch * 0.04, gh * 0.5 + cw * 0.86), f3 = pt(ch * 0.04, gh * 0.5 - cw * 0.86);
      c.beginPath(); c.moveTo(f0[0], f0[1]); c.lineTo(f1[0], f1[1]); c.lineTo(f2[0], f2[1]); c.lineTo(f3[0], f3[1]); c.closePath();
      c.fillStyle = air.cockpit; c.fill(); c.strokeStyle = air.cockpitLine; c.lineWidth = 1; c.stroke();
      var w0 = pt(-hg.nose * 0.42, gh * 0.5 - cw * 0.42), w1 = pt(-hg.nose * 0.42, gh * 0.5 + cw * 0.42);
      c.beginPath(); c.moveTo(w0[0], w0[1]); c.lineTo(w1[0], w1[1]); c.strokeStyle = air.glare; c.lineWidth = 1.6; c.stroke();
    }
    // soft inner shade along the hull edge
    c.restore();
    // cabin floor between the wall rails
    var wall = proj.cw * 0.72;
    var fr = uvRect(-2, wall, proj.gw + 2, proj.gh - wall);
    roundRect(c, fr.x, fr.y, fr.w, fr.h, 3);
    c.fillStyle = INK.floor; c.fill();
    // inner wall rails: they frame the floor and carry the door and exit plates
    c.save();
    c.strokeStyle = INK.rail; c.lineWidth = 1.2;
    var a0 = pt(0, wall), a1 = pt(proj.gw, wall), b0 = pt(0, proj.gh - wall), b1 = pt(proj.gw, proj.gh - wall);
    c.beginPath(); c.moveTo(a0[0], a0[1]); c.lineTo(a1[0], a1[1]); c.moveTo(b0[0], b0[1]); c.lineTo(b1[0], b1[1]); c.stroke();
    c.restore();
  }

  // Site option: very faint airframe grid over the cabin floor (Round 2 look).
  function drawFloorGrid(c) {
    if (!opts.dimAirframe || !proj) return;
    var top = proj.cw * 0.74, bot = proj.gh - proj.cw * 0.74;
    c.save();
    var fr = uvRect(0, top, proj.gw, bot);
    c.beginPath(); c.rect(fr.x, fr.y, fr.w, fr.h); c.clip();
    c.strokeStyle = 'rgba(160,190,225,.03)'; c.lineWidth = 1;
    for (var u = 0; u <= proj.gw + 0.5; u += proj.ch) {
      var a = pt(u, top), b = pt(u, bot);
      c.beginPath(); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]); c.stroke();
    }
    for (var v = top; v <= bot + 0.5; v += proj.cw) {
      var a2 = pt(0, v), b2 = pt(proj.gw, v);
      c.beginPath(); c.moveTo(a2[0], a2[1]); c.lineTo(b2[0], b2[1]); c.stroke();
    }
    c.restore();
  }

  // Site option: subtle class band tints under the seats, in the class palette.
  function drawClassBands(c) {
    if (!opts.classBands) return;
    var clsByRow = {};
    (geometry.seats || []).forEach(function (s) { clsByRow[s.row] = s.cls || 'economy'; });
    var rows = geometry.rows || 0;
    var aisles = proj.aisles || [proj.aisle];
    var topRail = proj.cw * 0.74, botRail = proj.gh - proj.cw * 0.74;
    var start = 0;
    while (start < rows) {
      var cls = clsByRow[start] || 'economy', end = start;
      while (end + 1 < rows && (clsByRow[end + 1] || 'economy') === cls) end++;
      var u0 = (3 + start) * proj.ch, u1 = (3 + end + 1) * proj.ch;
      var blocks = [], prevEdge = topRail;
      aisles.forEach(function (aisleBand) {
        blocks.push([prevEdge, aisleBand * proj.cw + proj.cw * 0.16 - proj.cw * 0.04]);
        prevEdge = (aisleBand + 1) * proj.cw - proj.cw * 0.16 + proj.cw * 0.04;
      });
      blocks.push([prevEdge, botRail]);
      c.save();
      c.fillStyle = CLASS_TINT;
      c.globalAlpha = classTintAlpha(cls);
      blocks.forEach(function (bl) {
        if (bl[1] <= bl[0]) return;
        var r = uvRect(u0, bl[0], u1, bl[1]);
        roundRect(c, r.x, r.y, r.w, r.h, 3);
        c.fill();
      });
      c.restore();
      start = end + 1;
    }
  }
  function presentClasses() {
    var seen = {};
    (geometry.seats || []).forEach(function (s) { seen[s.cls || 'economy'] = true; });
    return CLASS_ORDER.filter(function (k) { return seen[k]; });
  }
  function drawSeatSwatch(c, x, y, cls, w, h) {
    var pal = SEAT.economy;
    var top = y - h / 2;
    roundRect(c, x, top, w, h, 1.6); c.fillStyle = pal.rim; c.fill();
    roundRect(c, x + 1.2, top + 1.2, w - 1.2 - Math.max(2.6, w * 0.24), h - 2.4, 1.0); c.fillStyle = pal.body; c.fill();
    roundRect(c, x + w - Math.max(2.6, w * 0.24), top + 1.0, Math.max(2.6, w * 0.24) - 0.6, h - 2.0, 1.0); c.fillStyle = pal.bar; c.fill();
    // same accent tint as the class band, so the key matches the plan
    c.save();
    c.globalAlpha = classTintAlpha(cls);
    roundRect(c, x, top, w, h, 1.6); c.fillStyle = CLASS_TINT; c.fill();
    c.restore();
  }

  function drawFloor(c) {
    var cw = proj.cw, ch = proj.ch, gw = proj.gw, gh = proj.gh;
    // seat row dividers: a thin tick between columns so long rows stay countable
    var topRail = cw * 0.74, botRail = gh - cw * 0.74;
    // aisle strips: one recessed strip per real aisle band of the layout (wide bodies have two)
    var aisles = proj.aisles || [proj.aisle];
    c.save();
    aisles.forEach(function (aisleBand) {
      var av0 = aisleBand * cw + cw * 0.16, av1 = (aisleBand + 1) * cw - cw * 0.16;
      var ar = uvRect(0.5 * ch, av0, gw - 0.5 * ch, av1);
      roundRect(c, ar.x, ar.y, ar.w, ar.h, Math.min(ar.w, ar.h) * 0.16);
      c.fillStyle = INK.aisle; c.fill();
      c.strokeStyle = INK.aisleLine; c.lineWidth = 1;
      var e0 = pt(0.5 * ch, av0), e1 = pt(gw - 0.5 * ch, av0), e2 = pt(0.5 * ch, av1), e3 = pt(gw - 0.5 * ch, av1);
      c.beginPath(); c.moveTo(e0[0], e0[1]); c.lineTo(e1[0], e1[1]); c.moveTo(e2[0], e2[1]); c.lineTo(e3[0], e3[1]); c.stroke();
      c.strokeStyle = 'rgba(160,160,160,.18)'; c.lineWidth = 1; c.setLineDash([3, 7]);
      var m0 = pt(0.6 * ch, (av0 + av1) / 2), m1 = pt(gw - 0.6 * ch, (av0 + av1) / 2);
      c.beginPath(); c.moveTo(m0[0], m0[1]); c.lineTo(m1[0], m1[1]); c.stroke();
      c.setLineDash([]);
    });
    c.restore();

    // class dividers: thin lines across both seat blocks where the class changes
    var cls = [];
    (geometry.seats || []).forEach(function (s) { cls[s.row] = s.cls || 'economy'; });
    var rows = geometry.rows || 0;
    c.save();
    c.strokeStyle = '#333333'; c.lineWidth = 1;
    for (var ri = 1; ri < rows; ri++) {
      var prev = cls[ri - 1] || 'economy', cur = cls[ri] || 'economy';
      if (prev === cur) continue;
      var u = (3 + ri) * ch;
      var blocks = [], prevEdge = topRail;
      aisles.forEach(function (aisleBand) {
        blocks.push([prevEdge, aisleBand * cw + cw * 0.16 - cw * 0.04]);
        prevEdge = (aisleBand + 1) * cw - cw * 0.16 + cw * 0.04;
      });
      blocks.push([prevEdge, botRail]);
      c.beginPath();
      blocks.forEach(function (bl) {
        if (bl[1] <= bl[0]) return;
        var s0 = pt(u, bl[0]), s1 = pt(u, bl[1]);
        c.moveTo(s0[0], s0[1]); c.lineTo(s1[0], s1[1]);
      });
      c.stroke();
    }
    c.restore();

    // cockpit: a darker flight-deck block across the cockpit cells
    var cp = null;
    (geometry.cells || []).forEach(function (cell) {
      if (cell.t !== 'Cockpit') return;
      cp = cp ? { r0: Math.min(cp.r0, cell.r), r1: Math.max(cp.r1, cell.r), c0: Math.min(cp.c0, cell.c), c1: Math.max(cp.c1, cell.c) }
        : { r0: cell.r, r1: cell.r, c0: cell.c, c1: cell.c };
    });
    if (cp) {
      var gap = proj.gap * 0.8;
      var cr = uvRect(cp.c0 * ch + gap, cp.r0 * cw + gap, (cp.c1 + 1) * ch - gap, (cp.r1 + 1) * cw - gap);
      roundRect(c, cr.x, cr.y, cr.w, cr.h, 3);
      c.fillStyle = '#1d1d1d'; c.fill();
      c.lineWidth = 1; c.strokeStyle = '#3a3a3a'; c.stroke();
      // windscreen line at the nose end and two pilot seats
      c.save();
      c.strokeStyle = '#5a5a5a'; c.lineWidth = 1.3; c.lineCap = 'round';
      var wm = pt((cp.c0 + 0.34) * ch, (cp.r0 + 0.5) * cw), wm2 = pt((cp.c0 + 0.34) * ch, (cp.r1 + 0.5) * cw);
      c.beginPath(); c.moveTo(wm[0], wm[1]); c.lineTo(wm2[0], wm2[1]); c.stroke();
      c.restore();
      var midR = (cp.r0 + cp.r1 + 1) / 2;
      [(cp.r0 + midR) / 2 + 0.02, (midR + cp.r1 + 1) / 2 - 0.02].forEach(function (rb) {
        var q = ctr(rb, cp.c0 + 0.58);
        var sw2 = ch * 0.22, sh2 = cw * 0.30;
        c.save(); c.translate(q[0], q[1]); c.rotate(forwardAngle());
        roundRect(c, -sw2 / 2, -sh2 / 2, sw2, sh2, 2); c.fillStyle = '#111111'; c.fill();
        c.restore();
      });
    }
  }

  function drawCells(c) {
    var ch = proj.ch, cw = proj.cw, gap = proj.gap;
    (geometry.cells || []).forEach(function (cell) {
      var t = cell.t;
      if (t === 'Cockpit' || t === 'Aisle' || t === 'Door') return;
      if (t === 'Emergency Exit') { drawExitPlate(c, cell.r, cell.c); return; }
      var r0 = cell.r * cw + gap, r1 = (cell.r + 1) * cw - gap;
      var c0 = cell.c * ch + gap, c1 = (cell.c + 1) * ch - gap;
      var rr = uvRect(c0, r0, c1, r1);
      if (t === 'Galley' || t === 'Kitchen') {
        roundRect(c, rr.x, rr.y, rr.w, rr.h, 3);
        c.fillStyle = t === 'Kitchen' ? INK.kitchen : INK.galley; c.fill();
        c.lineWidth = 1; c.strokeStyle = INK.galleyLine; c.stroke();
        // counter ridges (run across the fuselage)
        c.save(); roundRect(c, rr.x, rr.y, rr.w, rr.h, 3); c.clip();
        c.strokeStyle = INK.galleyRidge; c.lineWidth = 1;
        var step = cw * 0.24;
        for (var v = cw * 0.5; v < rr.h; v += step) {
          if (proj.vertical) { c.beginPath(); c.moveTo(rr.x + v, rr.y); c.lineTo(rr.x + v, rr.y + rr.h); c.stroke(); }
          else { c.beginPath(); c.moveTo(rr.x, rr.y + v); c.lineTo(rr.x + rr.w, rr.y + v); c.stroke(); }
        }
        c.restore();
      } else if (t === 'Toilet') {
        roundRect(c, rr.x, rr.y, rr.w, rr.h, 3);
        c.fillStyle = INK.toilet; c.fill();
        c.lineWidth = 1; c.strokeStyle = INK.galleyLine; c.stroke();
        c.save();
        c.fillStyle = '#bdbdbd'; c.textAlign = 'center'; c.textBaseline = 'middle';
        c.font = '700 ' + Math.max(6, Math.round(Math.min(ch * 0.40, cw * 0.34))) + 'px ' + MONO;
        c.fillText('WC', rr.x + rr.w / 2, rr.y + rr.h / 2 + 0.5);
        c.restore();
      } else if (t === 'Intercom') {
        roundRect(c, rr.x, rr.y, rr.w, rr.h, 3);
        c.fillStyle = '#222222'; c.fill();
        c.lineWidth = 1; c.strokeStyle = '#3c3c3c'; c.stroke();
        // small handset glyph: two dots and a curved bar
        var hc = uvRect(c0, r0, c1, r1);
        var mx = hc.x + hc.w / 2, my = hc.y + hc.h / 2, s = Math.min(ch, cw) * 0.24;
        c.save(); c.translate(mx, my); c.rotate(forwardAngle());
        c.strokeStyle = '#b5b5b5'; c.lineWidth = Math.max(1.4, s * 0.42); c.lineCap = 'round';
        c.beginPath(); c.arc(0, 0, s * 0.72, 0.5, Math.PI - 0.5); c.stroke();
        c.fillStyle = '#b5b5b5';
        c.beginPath(); c.arc(s * 0.66, s * 0.44, s * 0.36, 0, Math.PI * 2); c.fill();
        c.beginPath(); c.arc(-s * 0.66, s * 0.44, s * 0.36, 0, Math.PI * 2); c.fill();
        c.restore();
      } else if (t === 'Stairs' || t === 'Bar' || t === 'Unavailable') {
        roundRect(c, rr.x, rr.y, rr.w, rr.h, 3);
        c.fillStyle = '#1b1b1b'; c.fill();
        c.lineWidth = 1; c.strokeStyle = '#2e2e2e'; c.stroke();
      }
    });
  }

  function wallCentre(r) {
    // across position of the wall plate centre for wall band r (0 = first band, last = last band)
    return r < proj.midAisle ? proj.cw * 0.34 : proj.gh - proj.cw * 0.34;
  }
  function isTopWall(r) { return r < proj.midAisle; }

  function exitPlateGeom(r, col) {
    var vc = wallCentre(r);
    var along = proj.ch * 0.46, thick = proj.cw * 0.21;
    return uvRect((col + 0.5) * proj.ch - along, vc - thick, (col + 0.5) * proj.ch + along, vc + thick);
  }
  function drawExitPlate(c, r, col) {
    var er = exitPlateGeom(r, col);
    roundRect(c, er.x, er.y, er.w, er.h, 2);
    c.fillStyle = INK.exitBg; c.fill();
    c.lineWidth = 1; c.strokeStyle = INK.exitLine; c.stroke();
    c.save();
    c.fillStyle = INK.plateText; c.textAlign = 'center'; c.textBaseline = 'middle';
    var fs = Math.max(6.0, Math.min(8.4, Math.min(proj.ch * (proj.vertical ? 0.50 : 0.20), proj.cw * (proj.vertical ? 0.20 : 0.52))));
    c.font = '700 ' + fs.toFixed(1) + 'px ' + SANS;
    try { c.letterSpacing = '1px'; } catch (e) { }
    if (proj.vertical) {
      c.translate(er.x + er.w / 2, er.y + er.h / 2); c.rotate(-Math.PI / 2);
      c.fillText('EXIT', 0, 0.5);
    } else c.fillText('EXIT', er.x + er.w / 2, er.y + er.h / 2 + 0.5);
    c.restore();
  }

  function drawDoors(c) {
    var ch = proj.ch, cw = proj.cw;
    (geometry.doors || []).forEach(function (door) {
      door._uv = null;
      var along = ch * 0.58, thick = cw * 0.22;
      var vc = wallCentre(door.at[0]);
      var dr = uvRect((door.at[1] + 0.5) * ch - along, vc - thick, (door.at[1] + 0.5) * ch + along, vc + thick);
      roundRect(c, dr.x, dr.y, dr.w, dr.h, 2);
      c.fillStyle = INK.door; c.fill();
      c.lineWidth = 1; c.strokeStyle = INK.doorLine; c.stroke();
      // slide line along the door centre
      c.save();
      c.strokeStyle = 'rgba(0,0,0,.8)'; c.lineWidth = Math.max(1, cw * 0.045); c.lineCap = 'round';
      var a = pt((door.at[1] + 0.5) * ch - along * 0.60, vc), b = pt((door.at[1] + 0.5) * ch + along * 0.60, vc);
      c.beginPath(); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]); c.stroke();
      c.restore();
    });
  }

  function seatLook(cls) { return SEAT[cls] || SEAT.economy; }
  function drawSeatTile(c, cx, cy, cls, ang) {
    var pal = seatLook(cls), ch = proj.ch, cw = proj.cw, gap = proj.gap;
    var tw = ch - gap * 2, th = cw - gap * 2;
    var rad = Math.max(2.0, Math.min(4.6, th * 0.17, tw * 0.17));
    c.save();
    c.translate(cx, cy); c.rotate(ang);
    var x = -tw / 2, y = -th / 2;
    // frame
    roundRect(c, x, y, tw, th, rad); c.fillStyle = pal.rim; c.fill();
    // backrest bar at the aft end (local +x)
    var bar = Math.max(2.6, tw * 0.235);
    var ins = Math.max(1.0, Math.min(tw, th) * 0.062);
    var cushW = tw - bar - ins * 1.15, cushH = th - ins * 2;
    roundRect(c, x + ins, y + ins, cushW, cushH, Math.max(1.2, rad * 0.62)); c.fillStyle = pal.body; c.fill();
    // headrest notch centred in the bar
    var nw = Math.max(2.0, bar * 0.46), nh = Math.max(4.0, th * 0.36);
    roundRect(c, x + tw - bar - nw * 0.42, -nh / 2, nw, nh, nw * 0.42); c.fillStyle = pal.rim; c.fill();
    roundRect(c, x + tw - bar + ins * 0.55, y + ins, bar - ins * 1.55, cushH, Math.max(1.0, rad * 0.50)); c.fillStyle = pal.bar; c.fill();
    // leading-edge glint on the cushion
    var gl = Math.max(0.9, tw * 0.032);
    c.globalAlpha = 0.36;
    roundRect(c, x + ins + gl * 0.8, y + ins + cushH * 0.12, gl, cushH * 0.76, gl / 2); c.fillStyle = pal.glint; c.fill();
    c.globalAlpha = 1;
    c.restore();
  }
  function drawSeats(c) {
    var fa = forwardAngle();
    (geometry.seats || []).forEach(function (s) {
      var p = ctr(s.band, s.col);
      drawSeatTile(c, p[0], p[1], s.cls, fa);
    });
  }

  function drawLabels(c) {
    c.save();
    c.textBaseline = 'middle';
    var nSeats = (geometry.seats || []).length, rows = geometry.rows || 0;
    var oldLS = c.letterSpacing;
    var keys = presentClasses();
    if (!proj.vertical) {
      var top = 17;
      c.textAlign = 'left'; c.font = '600 10px ' + SANS;
      try { c.letterSpacing = '1.4px'; } catch (e) { }
      c.fillStyle = INK.title;
      c.fillText('CABIN PLAN', proj.gx + 2, top);
      var w1 = c.measureText('CABIN PLAN').width;
      try { c.letterSpacing = '0.8px'; } catch (e) { }
      c.font = '500 10px ' + SANS; c.fillStyle = INK.dim;
      c.fillText(rows + ' ROWS  ·  ' + nSeats + ' SEATS', proj.gx + 2 + w1 + 14, top);
      // class key, right aligned
      var kx = proj.gx + proj.gw;
      c.textAlign = 'left'; c.font = '600 9.5px ' + SANS;
      try { c.letterSpacing = '1px'; } catch (e) { }
      for (var i = keys.length - 1; i >= 0; i--) {
        var cls = keys[i], lab = CLASS_LABEL[cls] || cls.toUpperCase();
        var lw = c.measureText(lab).width;
        var sx = kx - lw - 6 - 12;
        drawSeatSwatch(c, sx, top, cls, 12, 8);
        c.fillStyle = INK.label; c.fillText(lab, sx + 12 + 5, top + 0.5);
        kx = sx - 14;
      }
      try { c.letterSpacing = '0px'; } catch (e) { }
      // door labels outside the walls
      c.font = '600 9.5px ' + MONO; c.textAlign = 'center'; c.fillStyle = INK.label;
      (geometry.doors || []).forEach(function (d) {
        var cx = proj.gx + (d.at[1] + 0.5) * proj.ch;
        var ly = isTopWall(d.at[0]) ? proj.gy - 10 : proj.gy + proj.gh + 11;
        c.fillText(d.id, cx, ly);
      });
      // row numbers every 5 rows, above the top wall, where no door label sits
      c.font = '500 9px ' + MONO; c.fillStyle = INK.dim;
      for (var r = 0; r < rows; r++) {
        if ((r + 1) % 5 !== 0) continue;
        var col = 3 + r;
        var clash = (geometry.doors || []).some(function (d) { return d.at[1] === col; });
        if (clash) continue;
        c.fillText(String(r + 1), proj.gx + (col + 0.5) * proj.ch, proj.gy - 10);
      }
    } else {
      var ty = 14;
      try { c.letterSpacing = '1px'; } catch (e) { }
      c.textAlign = 'left'; c.font = '600 9.5px ' + SANS; c.fillStyle = INK.title;
      c.fillText('CABIN PLAN', 12, ty);
      try { c.letterSpacing = '0px'; } catch (e) { }
      c.textAlign = 'right'; c.font = '500 9.5px ' + SANS; c.fillStyle = INK.dim;
      c.fillText(rows + ' ROWS  ·  ' + nSeats + ' SEATS', proj.W - 12, ty);
      // class key on a second line at the left, compact
      var kx2 = 12;
      c.textAlign = 'left'; c.font = '600 9px ' + SANS;
      keys.forEach(function (clsKey) {
        var lab2 = CLASS_LABEL[clsKey] || clsKey.toUpperCase();
        drawSeatSwatch(c, kx2, 30, clsKey, 11, 7);
        c.fillStyle = INK.label; c.fillText(lab2, kx2 + 15, 30);
        kx2 += 15 + c.measureText(lab2).width + 10;
      });
      // door labels beside the walls, rotated
      c.font = '600 9px ' + MONO; c.textAlign = 'center';
      (geometry.doors || []).forEach(function (d) {
        var cy = proj.gy + (d.at[1] + 0.5) * proj.ch;
        // Vertical layout is mirrored: the top wall (band 0) sits on the right.
        var left = !isTopWall(d.at[0]);
        c.save();
        c.translate(left ? 9 : proj.W - 9, cy);
        c.rotate(left ? -Math.PI / 2 : Math.PI / 2);
        c.fillStyle = INK.label;
        c.fillText(d.id, 0, 0);
        c.restore();
      });
    }
    try { c.letterSpacing = oldLS || '0px'; } catch (e) { }
    c.restore();
  }

  // ---------- people ----------------------------------------------------------
  // Round 0.99.2: a proper top-down person, in the clean readable style of a
  // cabin simulation view. Shoulders, arms, thighs and shoes read as a body;
  // the head sits above the shoulders with hair and a face crescent showing
  // which way the person faces. Walkers swing arms and legs in opposite phase;
  // the body turns smoothly toward the path; seated people fold into the seat
  // with thighs forward under the tray and hands on their lap. Forward is +x.
  function drawPerson(c, x, y, ang, o) {
    var look = o.look, m = proj.fig, sit = !!o.sit, sc = o.scale || 1;
    var sw = (sit ? m.sw * 0.88 : m.sw) * sc, d = (sit ? m.d * 0.88 : m.d) * sc, hr = m.hr * sc;
    var walking = typeof o.walk === 'number';
    var swing = walking ? Math.sin(o.walk) : 0;

    c.save();
    c.translate(x, y); c.rotate(ang);
    // flat contact shadow under the whole body
    c.fillStyle = 'rgba(0,0,0,.40)';
    c.beginPath(); c.ellipse(-0.8, 1.9, d * 0.74 + 1.8, sw * 0.58 + 1.2, 0, 0, Math.PI * 2); c.fill();

    if (o.baggage) {
      // small flat carry-on trailing behind (behind is -x)
      var bw = Math.max(8, sw * 0.42), bl = Math.max(10, d * 0.78);
      var bx = -d * 0.58 - bl, by = sw * 0.42 - bw / 2;
      roundRect(c, bx + 1.6, by + 1.8, bl, bw, 2.4); c.fillStyle = 'rgba(0,0,0,.30)'; c.fill();
      roundRect(c, bx, by, bl, bw, 2.4); c.fillStyle = '#3a3d40'; c.fill();
      roundRect(c, bx + 2, by + 2, bl - 4, bw - 4, 1.6); c.fillStyle = '#4a4d50'; c.fill();
      roundRect(c, -d * 0.58 + 1.4, sw * 0.42 - 1.5, 4.2, 3.0, 1.0); c.fillStyle = '#8d9195'; c.fill();
    }

    if (!sit) {
      // legs: thighs behind the torso, shoes peeking out; walkers stride in turn
      var stride = walking ? swing * d * 0.34 : 0;
      var legW = Math.max(2.8, sw * 0.235);
      [1, -1].forEach(function (side, i) {
        var off = i === 0 ? stride : -stride;
        var ly = side * sw * 0.245;
        roundRect(c, -d * 0.58 - off, ly - legW / 2, d * 0.62, legW, legW * 0.46);
        c.fillStyle = i === 0 ? look.trousers : look.trousersDark; c.fill();
        roundRect(c, -d * 0.90 - off, ly - legW * 0.46, d * 0.36, legW * 0.92, legW * 0.42);
        c.fillStyle = look.shoe; c.fill();
      });
      // arms: sleeve from the shoulder, hand at the end; counter-swing when walking
      var armW = Math.max(2.7, sw * 0.19), armL = d * (o.lead ? 0.96 : 0.74);
      [1, -1].forEach(function (side, i) {
        c.save();
        var ay = side * (sw * 0.5 - armW * 0.28);
        if (o.lead) {
          c.translate(d * 0.10, ay * 0.80);
          c.rotate(-side * 0.15);
          roundRect(c, 0, -armW / 2, armL, armW, armW / 2); c.fillStyle = i === 0 ? look.cloth : look.clothDark; c.fill();
          c.beginPath(); c.arc(armL, 0, armW * 0.52, 0, Math.PI * 2); c.fillStyle = look.skin; c.fill();
        } else {
          c.translate(-d * 0.04, ay); c.rotate(side * swing * 0.42);
          roundRect(c, -armL * 0.52, -armW / 2, armL * 0.74, armW, armW / 2);
          c.fillStyle = i === 0 ? look.cloth : look.clothDark; c.fill();
          c.beginPath(); c.arc(-armL * 0.52 + armL * 0.62, 0, armW * 0.42, 0, Math.PI * 2); c.fillStyle = look.skin; c.fill();
        }
        c.restore();
      });
    } else {
      // seated: thighs forward under the tray table, hands resting on the lap
      var sitLegW = Math.max(2.8, sw * 0.235);
      [1, -1].forEach(function (side, i) {
        roundRect(c, d * 0.02, side * sw * 0.22 - sitLegW / 2, d * 0.64, sitLegW, sitLegW * 0.46);
        c.fillStyle = i === 0 ? look.trousers : look.trousersDark; c.fill();
      });
      [1, -1].forEach(function (side) {
        c.beginPath(); c.arc(d * 0.46, side * sw * 0.27, Math.max(1.5, sw * 0.085), 0, Math.PI * 2);
        c.fillStyle = look.skin; c.fill();
      });
    }

    // torso: rounded shoulder capsule, with a lighter front plane for depth
    var rf = Math.min(sw * 0.46, d * 0.80), rr = Math.min(sw * 0.24, d * 0.42);
    roundRect(c, -d * 0.50, -sw * 0.50, d, sw, [rf, rr, rr, rf]); c.fillStyle = look.cloth; c.fill();
    c.save();
    c.globalAlpha = 0.22;
    roundRect(c, -d * 0.36, -sw * 0.43, d * 0.56, sw * 0.86, [rf * 0.7, rr * 0.7, rr * 0.7, rf * 0.7]);
    c.fillStyle = look.clothLite; c.fill();
    c.restore();
    if (o.crew) {
      // accent epaulettes on the shoulders and a darker collar: the crew read at a glance
      var barL = Math.max(3.2, d * 0.34), barT = Math.max(1.5, sw * 0.075);
      c.fillStyle = crewColours.bar;
      [-1, 1].forEach(function (side) {
        roundRect(c, -d * 0.04, side * (sw * 0.5 - sw * 0.13) - barT / 2, barL, barT, barT / 2); c.fill();
      });
      c.beginPath(); c.arc(d * 0.10, 0, hr * 0.84, 0, Math.PI * 2); c.fillStyle = shade(crewColours.cloth, 0.72); c.fill();
    }

    // head: neck shadow, hair cap and a face crescent toward the front (+x)
    var hx = d * 0.16;
    c.beginPath(); c.arc(hx - 0.6, 0.7, hr * 1.04, 0, Math.PI * 2); c.fillStyle = 'rgba(0,0,0,.26)'; c.fill();
    if (look.longHair) {
      c.beginPath(); c.ellipse(hx - hr * 0.48, 0, hr * 1.28, hr * 1.05, 0, 0, Math.PI * 2);
      c.fillStyle = look.hair; c.fill();
    }
    c.beginPath(); c.arc(hx, 0, hr, 0, Math.PI * 2); c.fillStyle = look.hair; c.fill();
    c.save();
    c.beginPath(); c.arc(hx, 0, hr, 0, Math.PI * 2); c.clip();
    c.beginPath(); c.ellipse(hx + hr * 0.98, 0, hr * 0.62, hr * 0.78, 0, 0, Math.PI * 2);
    c.fillStyle = look.face; c.fill();
    c.beginPath(); c.ellipse(hx + hr * 1.16, 0, hr * 0.20, hr * 0.24, 0, 0, Math.PI * 2);
    c.fillStyle = shade(look.skin, 0.72); c.fill();
    c.restore();
    c.restore();
  }

  // ---------- trolley ---------------------------------------------------------
  // A slim top-down service cart: steel body, inset top, a few muted cups, an
  // accent bumper at the front and a dark handle bar at the rear.
  function drawTrolley(c, x, y, ang) {
    var L = proj.ch * 1.26, Wd = Math.max(11, proj.cw * 0.50);
    c.save();
    c.translate(x, y); c.rotate(ang);
    c.fillStyle = 'rgba(0,0,0,.35)';
    roundRect(c, -L / 2 + 1.6, -Wd / 2 + 2.6, L, Wd, 3); c.fill();
    roundRect(c, -L / 2, -Wd / 2, L, Wd, 3);
    c.fillStyle = '#8c9196'; c.fill();
    c.lineWidth = 1; c.strokeStyle = '#34383b'; c.stroke();
    // inset top tray
    var ix = 3.2, iy = 2.6;
    roundRect(c, -L / 2 + ix + 1.6, -Wd / 2 + iy, L - ix * 2 - 5.6, Wd - iy * 2, 2.0);
    c.fillStyle = '#aeb3b8'; c.fill();
    c.lineWidth = 0.8; c.strokeStyle = 'rgba(0,0,0,.35)'; c.stroke();
    // cups in two rows, muted
    c.fillStyle = '#4c5054';
    var dots = 3, stepX = (L - ix * 2 - 5.6) / (dots + 0.6), x0 = -L / 2 + ix + 1.6 + stepX * 0.55;
    for (var i = 0; i < dots; i++) {
      c.beginPath(); c.arc(x0 + i * stepX, -Wd * 0.17, Math.max(1.2, Wd * 0.075), 0, Math.PI * 2); c.fill();
      c.beginPath(); c.arc(x0 + i * stepX, Wd * 0.17, Math.max(1.2, Wd * 0.075), 0, Math.PI * 2); c.fill();
    }
    // accent bumper at the front, dark handle at the rear
    roundRect(c, L / 2 - 4.4, -Wd / 2 + 2.2, 2.0, Wd - 4.4, 1.0); c.fillStyle = INK.accent; c.fill();
    roundRect(c, -L / 2 - 2.8, -Wd * 0.30, 2.8, Wd * 0.60, 1.4); c.fillStyle = '#3a3d40'; c.fill();
    c.restore();
  }

  // ---------- runtime motion helpers -------------------------------------------
  function newEnt(e) {
    return {
      id: e.id, kind: e.kind, pose: e.pose, mode: e.mode, task: e.task, label: e.task_label, name: e.name,
      seat: e.seat, role: e.role, at: e.at, start: e.start, face: e.face, luggage: e.luggage, activity: e.activity,
      cls: e.cls, lead: !!e.lead, tray: !!e.tray, door: e.door,
      wp: [[e.at[0], e.at[1]]], s: 0, total: 0, speed: 1 / WALK_PAX_SECONDS,
      x: 0, y: 0, cx: 0, cy: 0, init: false, ang: 0, moving: false, walkPhase: (hash32('walk|' + e.id) % 628) / 100,
      poseAt: -1, look: lookOf(e), lastCell: -1, pauseUntil: 0,
      glide: null, glideAt: -1, glideMs: SIT_GLIDE_MS, finishing: false,
      lane: e.kind === 'pax' ? (((hash32('lane|' + e.id) % 3) - 1) * 0.085) : 0,
    };
  }
  function wpEqual(a, b) {
    if (a.length !== b.length) return false;
    for (var i = 0; i < a.length; i++) if (a[i][0] !== b[i][0] || a[i][1] !== b[i][1]) return false;
    return true;
  }
  function suffixIndex(oldWp, newWp) {
    // For a crew walk whose position moved along the same path: find k with oldWp[k] == newWp[0]
    // and the rest of the new path equal to the old suffix.
    for (var k = 1; k < oldWp.length; k++) {
      if (!sameCell(oldWp[k], newWp[0])) continue;
      var ok = true;
      for (var j = 0; j < newWp.length && k + j < oldWp.length; j++) {
        if (!sameCell(oldWp[k + j], newWp[j])) { ok = false; break; }
      }
      if (ok && k + newWp.length >= oldWp.length) return k;
    }
    return -1;
  }

  function applyMotion(m, now) {
    motion = m;
    var g = m.geometry;
    if (g) {
      var key = [g.rows, g.cols, g.bands, g.aisle_band, (g.aisle_bands || []).join(','), (g.seats || []).length, (g.cells || []).length,
        m.flight_key || '', (g.seats && g.seats[0] ? g.seats[0].id + ':' + g.seats[0].cls : '')].join('|');
      if (key !== geoKey) {
        geoKey = key; geometry = g; proj = makeProj(); rebuildBg(); window.__cabinGeom = g;
      }
    }
    var seen = {};
    var order = [];
    (m.entities || []).forEach(function (e) {
      seen[e.id] = true;
      var st = ents[e.id] || (ents[e.id] = newEnt(e));
      var stepS = Number(e.step_s) > 0 ? Number(e.step_s) : (e.kind === 'crew' ? WALK_CREW_SECONDS : WALK_PAX_SECONDS);
      st.stepS = stepS;
      st.speed = 1 / stepS;
      var wasWalk = st.pose === 'walk';
      if (e.pose === 'walk') {
        var wp = [e.start].concat(e.path && e.path.length ? e.path : [e.start]);
        if (wp.length < 2) wp = [e.start, e.start];
        if (st.pose !== 'walk') {
          st.wp = wp; st.total = wp.length - 1;
          st.s = e.kind === 'pax' ? clamp(e.index || 0, 0, st.total) : 0;
          st.pose = 'walk'; st.poseAt = now; st.finishing = false;
          st.pauseUntil = 0; st.lastCell = -1;
        } else if (!wpEqual(st.wp, wp)) {
          var k = e.kind === 'crew' ? suffixIndex(st.wp, wp) : -1;
          st.wp = wp; st.total = wp.length - 1;
          if (k >= 0) st.s = Math.max(0, st.s - k);
          else if (e.kind === 'pax') st.s = st.init ? clamp(st.s, 0, st.total) : clamp(e.index || 0, 0, st.total);
          else st.s = 0;
          st.pose = 'walk';
        }
        st.finishing = false;
        st.glide = null; st.glideAt = -1;
        if (e.mode === 'deboarding') st.finishing = false;
      } else {
        // The server has this person seated / standing. A passenger who is still a
        // few steps from the seat finishes the walk at the human pace, then sits.
        if (e.kind === 'pax' && e.pose === 'sit' && st.pose === 'walk' && st.init && st.s < st.total - 0.01) {
          st.finishing = true;
        } else if (st.pose !== e.pose) {
          var arrivedEarly = e.kind === 'pax' && e.pose === 'sit' && st.pose === 'walk' && st.init && st.s < st.total - 0.01;
          st.poseAt = now;
          if (e.kind === 'pax' && e.pose === 'sit' && wasWalk && st.init) {
            st.glide = { x: st.x, y: st.y, ang: st.ang || 0 }; st.glideAt = now; st.glideMs = SIT_GLIDE_MS;
          } else if (e.pose !== 'sit' || e.kind !== 'pax') { st.glide = null; st.glideAt = -1; }
          if (!arrivedEarly) { st.pose = e.pose; st.finishing = false; }
        }
        if (!st.finishing) { st.wp = [[e.at[0], e.at[1]]]; st.s = 0; st.total = 0; }
      }
      st.kind = e.kind; st.mode = e.mode; st.task = e.task; st.label = e.task_label;
      st.name = e.name; st.seat = e.seat; st.role = e.role; st.at = e.at; st.start = e.start; st.face = e.face;
      st.luggage = e.luggage; st.activity = e.activity; st.cls = e.cls; st.lead = !!e.lead; st.tray = !!e.tray; st.door = e.door;
      order.push(e.id);
    });
    Object.keys(ents).forEach(function (id) { if (!seen[id]) delete ents[id]; });
    order.sort(function (a, b) {
      var ka = ents[a].kind === 'crew' ? 1 : 0, kb = ents[b].kind === 'crew' ? 1 : 0;
      return ka - kb;
    });
    ordered = order;
    seatedSig = '';
    if (opts.onPhase) opts.onPhase(m.phase_label || m.phase || '');
  }

  function posAlong(wp, s) {
    var n = wp.length;
    if (n === 0) return null;
    var i = Math.floor(s), f = s - i;
    if (i >= n - 1) return wp[n - 1];
    if (i < 0) return wp[0];
    var a = wp[i], b = wp[i + 1];
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
  }

  function walkDir(st) {
    if (!st.wp || st.wp.length < 2) return [0, 0];
    var i = Math.min(st.wp.length - 2, Math.max(0, Math.floor(st.s || 0)));
    var dv = vec(st.wp[i + 1][0] - st.wp[i][0], st.wp[i + 1][1] - st.wp[i][1]);
    var l = Math.sqrt(dv[0] * dv[0] + dv[1] * dv[1]) || 1;
    return [dv[0] / l, dv[1] / l];
  }

  function stepEntity(st, dt, now) {
    if (st.pose === 'walk') {
      var paused = st.pauseUntil > now;
      if (!paused && st.pauseUntil) st.pauseUntil = 0;
      // A newly arrived passenger waits outside the door while another walker
      // still stands on the door cell, so two never appear on the same spot.
      st.atDoorQueued = false;
      if (st.kind === 'pax' && st.s <= 0.001 && st.wp && st.wp.length > 1) {
        var doorGap = Math.max(proj.fig.d * 1.45, proj.fig.sw * 0.85);
        var dp = ctr(st.wp[0][0], st.wp[0][1]);
        for (var qid in ents) {
          var qo = ents[qid];
          if (!qo || qo === st || qo.pose !== 'walk' || !qo.wp || qo.wp.length < 2) continue;
          var qp0 = posAlong(qo.wp, qo.s || 0);
          var qp = ctr(qp0[0], qp0[1]);
          var qx = qp[0] - dp[0], qy = qp[1] - dp[1];
          if (qx * qx + qy * qy < doorGap * doorGap) { st.atDoorQueued = true; break; }
        }
      }
      var adv = paused ? 0 : dt * st.speed;
      var proposed = Math.min(st.total, st.s + adv);
      var rem = st.total - st.s;
      // Pax only: the last step leaves the aisle and enters the seat row.
      var steppingIn = st.kind === 'pax' && st.total > 1 && rem <= 1.0;
      // Natural small pause now and then when a passenger enters a new cell.
      if (!paused && adv > 0 && st.kind === 'pax' && !steppingIn) {
        var crossed = Math.floor(proposed);
        if (crossed > Math.floor(st.s) && crossed > st.lastCell) {
          st.lastCell = crossed;
          if (crossed < st.total) {
            var ph = hash32('pause|' + st.id + '|' + crossed);
            if ((ph % 100) < 14) st.pauseUntil = now + 0.22 + (((ph >>> 8) % 100) / 100) * 0.20;
          }
        }
      }
      // Round 5: nobody walks through anybody. A walker holds the cell they are
      // in and the cell they are entering while partway between the two, so a
      // passenger stepping out of the aisle keeps the aisle blocked until clear.
      // Followers wait, then move on when the cell is free.
      if (st.wp && st.wp.length > 1 && proposed > st.s) {
        var waitingAt = Math.min(st.wp.length - 2, Math.max(0, Math.floor(st.s)));
        var nextCell = st.wp[waitingAt + 1];
        var blockedBy = null;
        var intoOwnSeat = st.kind === 'pax' && st.at && nextCell[0] === st.at[0] && nextCell[1] === st.at[1];
        if (!intoOwnSeat) {
          if (motion && motion.trolley && motion.trolley.at && motion.trolley.at[0] === nextCell[0] && motion.trolley.at[1] === nextCell[1]) blockedBy = 'trolley';
          if (!blockedBy) {
            for (var sid in ents) {
              var so = ents[sid];
              if (!so || so === st) continue;
              if (so.pose === 'walk' && so.wp && so.wp.length > 1) {
                var oi = Math.min(so.wp.length - 1, Math.max(0, Math.floor(so.s || 0)));
                var fr = (so.s || 0) - oi;
                var holdsCur = fr < 0.70 && oi < so.wp.length && sameCell(so.wp[oi], nextCell);
                var holdsNext = fr >= 0.70 && oi + 1 < so.wp.length && sameCell(so.wp[oi + 1], nextCell);
                if (holdsCur || holdsNext) { blockedBy = so; break; }
              } else if (so.at && so.pose !== 'walk' && sameCell(so.at, nextCell)) {
                if (so.kind === 'crew' || so.kind === 'pax') { blockedBy = so; break; }
              }
            }
          }
          if (blockedBy) {
            // Head-on walkers yield by id so two never deadlock. A follower in the
            // same direction always waits for the cell ahead to clear.
            var yieldTo = true;
            if (blockedBy !== 'trolley' && blockedBy.pose === 'walk') {
              var da = walkDir(st), db = walkDir(blockedBy);
              if (da[0] * db[0] + da[1] * db[1] < -0.3 && String(st.id) < String(blockedBy.id)) yieldTo = false;
            }
            if (yieldTo) proposed = Math.min(proposed, Math.max(st.s, waitingAt + 0.499));
          }
        }
      }
      // Small gap to the figure ahead, in real pixels on the path. This keeps
      // a queue spaced out and stops anyone closing in on a walker who slows,
      // pauses, or steps out of the aisle into a seat.
      if (proposed > st.s && st.wp && st.wp.length > 1) {
        var gapPx = Math.max(proj.fig.d * 1.45, proj.fig.sw * 0.85);
        var g2 = gapPx * gapPx;
        var curPos = posAlong(st.wp, st.s);
        var curP = ctr(curPos[0], curPos[1]);
        var clear = false;
        for (var git = 0; git < 4 && proposed > st.s; git++) {
          var tryPos = posAlong(st.wp, proposed);
          var tryP = ctr(tryPos[0], tryPos[1]);
          clear = true;
          for (var gid in ents) {
            var go = ents[gid];
            if (!go || go === st || go.pose !== 'walk' || !go.wp || go.wp.length < 2) continue;
            var oPos = posAlong(go.wp, go.s || 0);
            var oP = ctr(oPos[0], oPos[1]);
            var moveX = tryP[0] - curP[0], moveY = tryP[1] - curP[1];
            if ((oP[0] - curP[0]) * moveX + (oP[1] - curP[1]) * moveY <= 0) continue;
            var gx = oP[0] - tryP[0], gy = oP[1] - tryP[1];
            if (gx * gx + gy * gy < g2) { clear = false; break; }
          }
          if (clear) break;
          proposed = (st.s + proposed) / 2;
        }
        if (!clear) proposed = st.s;
      }
      st.s = proposed;
      var cell = posAlong(st.wp, st.s);
      var p = ctr(cell[0], cell[1]);
      if (!st.init) { st.cx = p[0]; st.cy = p[1]; }
      var dx = p[0] - st.cx, dy = p[1] - st.cy;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist > 0.02) {
        // On the final step into the seat the body turns to face forward.
        var des = steppingIn ? forwardAngle() : Math.atan2(dy, dx);
        // smooth body turn toward the direction of travel, never an instant flip
        st.ang = st.init ? lerpAngle(st.ang, des, 1 - Math.exp(-dt * (steppingIn ? 12 : 6.5))) : des;
        st.moving = !st.init || dist / Math.max(dt, 0.001) > 1.2;
      } else if (!st.init) {
        if (st.wp.length > 1) {
          var dv = vec(st.wp[1][0] - st.wp[0][0], st.wp[1][1] - st.wp[0][1]);
          st.ang = Math.atan2(dv[1], dv[0]);
        }
        st.moving = true;
      } else st.moving = false;
      if (paused) st.moving = false;
      st.cx = p[0]; st.cy = p[1]; st.init = true;
      // Passengers walking together fan out a little inside the aisle and glide
      // back to the centre line before they step into their row.
      var fade = Math.min(1, st.s / 0.7) * clamp((st.total - st.s) / 1.5, 0, 1) * (steppingIn ? 0 : 1);
      var off = st.lane * proj.cw * fade;
      st.x = p[0] - Math.sin(st.ang) * off;
      st.y = p[1] + Math.cos(st.ang) * off;
      if (st.moving) {
        // Step rhythm follows the person's own pace, so nobody marches in time.
        var rate = clamp(WALK_PAX_SECONDS / (st.stepS || WALK_PAX_SECONDS), 0.7, 1.3);
        st.walkPhase += dt * 5.2 * rate;
      }
      // A passenger finishes the walk into the seat before sitting down.
      if (st.finishing && st.s >= st.total - 0.001) {
        var q = ctr(st.at[0], st.at[1]);
        st.x = q[0]; st.y = q[1]; st.cx = q[0]; st.cy = q[1];
        st.ang = forwardAngle(); st.moving = false; st.walkPhase = 0;
        st.finishing = false; st.pose = 'sit'; st.poseAt = performance.now();
        st.glide = null; st.glideAt = -1;
      }
    } else {
      if (st.glide && (performance.now() - st.glideAt) >= (st.glideMs || SIT_GLIDE_MS)) { st.glide = null; }
      var ang = st.init ? st.ang : forwardAngle();
      var rx = st.at[0], ry = st.at[1];
      if (st.face) {
        var fv = vec(st.face[0], st.face[1]);
        if (fv[0] !== 0 || fv[1] !== 0) ang = Math.atan2(fv[1], fv[0]);
        // crew at the door stand in the doorway, clear of the walkers
        if (st.pose === 'welcome' || st.pose === 'farewell') {
          var fl = Math.sqrt(st.face[0] * st.face[0] + st.face[1] * st.face[1]) || 1;
          rx = st.at[0] - (st.face[0] / fl) * 0.46; ry = st.at[1] - (st.face[1] / fl) * 0.46;
        }
      }
      var q = ctr(rx, ry);
      if (!st.init) { st.ang = forwardAngle(); st.init = true; }
      var wantAng = ang || st.ang || forwardAngle();
      // Turn smoothly instead of flipping 180 degrees in one frame.
      st.ang = lerpAngle(st.ang, wantAng, 1 - Math.exp(-dt * 6.5));
      st.x = q[0]; st.y = q[1]; st.cx = q[0]; st.cy = q[1];
      st.moving = false;
      st.walkPhase = 0;
    }
  }

  // ---------- seated passenger layer -------------------------------------------
  function rebuildSeated() {
    var dpr = view.dpr, W = view.w, H = view.h;
    // Resize the cache only when the pixel size changed: setting width/height
    // clears the canvas, and an early return after that would leave it blank.
    var pw = Math.max(1, Math.round(W * dpr)), ph = Math.max(1, Math.round(H * dpr));
    if (seatedLayer.width !== pw || seatedLayer.height !== ph) {
      seatedLayer.width = pw; seatedLayer.height = ph; seatedSig = '';
    }
    if (!geometry || !proj) return;
    var c = seatedLayer.getContext('2d');
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    var fa = forwardAngle();
    var sit = [], gliding = [], nowMs = performance.now();
    ordered.forEach(function (id) {
      var st = ents[id];
      if (!st || st.kind !== 'pax' || st.pose !== 'sit') return;
      if (st.glide && (nowMs - st.glideAt) < (st.glideMs || SIT_GLIDE_MS)) gliding.push(st.id); else sit.push(st);
    });
    var sig = (motion && motion.flight_key || '') + '|' + view.w + 'x' + view.h + '|' + sit.map(function (s) { return s.id + '@' + s.seat + ':' + (s.activity || ''); }).join(',') + '|g:' + gliding.join(',');
    if (sig === seatedSig) return;
    seatedSig = sig;
    c.clearRect(0, 0, W, H);
    sit.forEach(function (st) { drawSeatedAt(c, st, fa); });
  }
  function drawSeatedAt(c, st, fa) {
    var p = ctr(st.at[0], st.at[1]);
    var m = proj.fig, act = st.activity || '';
    var shift = -proj.ch * 0.08;        // sit forward of the seat centre, onto the cushion
    c.save();
    c.translate(p[0], p[1]); c.rotate(fa);
    // tray table for passengers eating, drinking or watching a movie
    if (act === 'Eating' || act === 'Drinking' || act === 'Watching a movie') {
      var tw = m.d * 0.36, ty = m.sw * 0.33;
      var tx = m.d * 0.50 + proj.ch * 0.01;
      roundRect(c, tx, -ty, tw, ty * 1.5, 1.6);
      c.fillStyle = '#aeb9c7'; c.fill();
      if (act === 'Drinking') { c.beginPath(); c.arc(tx + tw * 0.5, -ty * 0.42, Math.max(1.5, m.sw * 0.07), 0, Math.PI * 2); c.fillStyle = '#dfe6ee'; c.fill(); }
      else if (act === 'Eating') { roundRect(c, tx + tw * 0.2, -ty * 0.86, tw * 0.6, ty * 0.88, 1.2); c.fillStyle = '#cfd7e1'; c.fill(); }
      else { roundRect(c, tx + tw * 0.22, -ty * 0.86, tw * 0.56, ty * 0.88, 1.0); c.fillStyle = '#1c2634'; c.fill(); }
    }
    c.restore();
    var px = p[0] + Math.cos(fa) * shift, py = p[1] + Math.sin(fa) * shift;
    drawPerson(c, px, py, fa, { look: st.look, sit: true, crew: false });
  }

  // ---------- frame -------------------------------------------------------------
  function drawFrame(nowMs) {
    var dt = Math.min(0.1, Math.max(0, (nowMs - lastFrame) / 1000));
    lastFrame = nowMs;
    if (!proj || !geometry) { ctx.clearRect(0, 0, view.w, view.h); return; }
    var m = motion;
    var phase = m ? m.phase : 'empty';
    ordered.forEach(function (id) { var st = ents[id]; if (st) stepEntity(st, dt, nowMs / 1000); });
    window.__cabinState = { geometry: geometry, ents: ents, phase: phase, t: nowMs, aisles: proj.aisles };

    ctx.setTransform(view.dpr, 0, 0, view.dpr, 0, 0);
    ctx.clearRect(0, 0, view.w, view.h);
    ctx.drawImage(bg, 0, 0, view.w, view.h);

    // door light + open leaf
    if (m && m.door) drawDoorDynamic(ctx, m, nowMs / 1000);
    // open request bells
    if (m && m.requests) drawRequests(ctx, m, nowMs / 1000);

    // trolley (under the crew pushing it)
    if (m && m.trolley && m.trolley.crew) {
      var lead = ents[m.trolley.crew];
      if (lead) {
        var aft = vec(0, 1);
        var al = Math.sqrt(aft[0] * aft[0] + aft[1] * aft[1]) || 1;
        // the cart rides one lag behind the lead crew along the aisle, bumper toward the tray crew
        var tx = lead.x + (aft[0] / al) * proj.ch * 0.62, ty = lead.y + (aft[1] / al) * proj.ch * 0.62;
        if (!tr.init) { tr.x = tx; tr.y = ty; tr.init = true; }
        var f = 1 - Math.exp(-dt * 11);
        tr.x += (tx - tr.x) * f; tr.y += (ty - tr.y) * f;
        tr.ang = Math.atan2(aft[1], aft[0]);
        drawTrolley(ctx, tr.x, tr.y, tr.ang);
      }
    } else { tr.init = false; }

    // seated passengers (cached layer) + seated crew (live)
    rebuildSeated();
    ctx.drawImage(seatedLayer, 0, 0, view.w, view.h);
    // passengers gliding sideways from the aisle band into their seat (320 ms ease)
    ordered.forEach(function (id) {
      var st = ents[id];
      if (!st || st.kind !== 'pax' || st.pose !== 'sit' || !st.glide) return;
      var age = (performance.now() - st.glideAt) / (st.glideMs || SIT_GLIDE_MS);
      if (age >= 1 || age < 0) return;
      var p = ctr(st.at[0], st.at[1]);
      var e = age * age * (3 - 2 * age);
      var x = st.glide.x + (p[0] - st.glide.x) * e, y = st.glide.y + (p[1] - st.glide.y) * e;
      var fa = forwardAngle(), ga = st.glide.ang || fa;
      var da = Math.atan2(Math.sin(fa - ga), Math.cos(fa - ga));
      drawPerson(ctx, x, y, ga + da * e, { look: st.look, sit: true, crew: false });
    });
    var nowS = nowMs / 1000;
    ordered.forEach(function (id) {
      var st = ents[id];
      if (!st || st.pose === 'sit' && st.kind === 'pax') return;
      // A newly arrived passenger waits just outside the door until there is
      // room to step in, so two never appear on the same spot at the door.
      if (st.atDoorQueued) return;
      var pop = 1.0;
      if (st.poseAt >= 0) {
        var age = (performance.now() - st.poseAt) / 1000;
        if (age < 0.4) pop = 1 - 0.12 * Math.exp(-age * 14);
      }
      var isSitter = st.pose === 'sit' || st.pose === 'lav';
      // A pax on the last step (aisle to seat) tucks into the seated pose so
      // the body never sprawls across the seat next door.
      var intoSeat = st.kind === 'pax' && st.pose === 'walk' && st.total > 0 && (st.total - st.s) <= 1.0;
      var o = {
        look: st.look, crew: st.kind === 'crew', pose: st.pose, sit: isSitter || intoSeat,
        walk: st.moving && st.pose === 'walk' && !intoSeat ? st.walkPhase : null,
        lead: st.kind === 'crew' && st.task === 'service' && st.lead,
        baggage: st.kind === 'pax' && !intoSeat && st.luggage === 'carry-on' && (st.mode === 'boarding' || st.mode === 'deboarding') && st.pose === 'walk',
        scale: pop,
      };
      if (isSitter) {
        // only crew reach here (passengers are in the seated layer); they sit at their stations
        drawPerson(ctx, st.x, st.y, st.ang || forwardAngle(), o);
      } else if (st.kind === 'crew' && (st.pose === 'welcome' || st.pose === 'farewell' || st.pose === 'stow' || st.pose === 'monitor' || st.pose === 'stand')) {
        // very small idle sway for standing crew
        var sway = Math.sin(nowS * 1.4 + (st.look.seed % 5)) * 0.35 * proj.fig.hr;
        var nv = st.face ? vec(st.face[0], st.face[1]) : [0, 1];
        var nl = Math.sqrt(nv[0] * nv[0] + nv[1] * nv[1]) || 1;
        drawPerson(ctx, st.x + (nv[1] / nl) * sway, st.y - (nv[0] / nl) * sway, st.ang, o);
      } else {
        drawPerson(ctx, st.x, st.y, st.ang, o);
      }
    });

    // cold and dark: flat lights-out wash; exit signs stay readable after it
    if (phase === 'empty') {
      ctx.save();
      ctx.fillStyle = 'rgba(0,0,0,0.54)';
      ctx.fillRect(0, 0, view.w, view.h);
      drawExitGlow(ctx, nowS, 0.80);
      ctx.restore();
    }
  }

  function drawExitGlow(c, t, strength) {
    // Exit plates are redrawn after the lights-out wash, flat and steady (no glow).
    (geometry.cells || []).forEach(function (cell) {
      if (cell.t !== 'Emergency Exit') return;
      var cr = exitPlateGeom(cell.r, cell.c);
      roundRect(c, cr.x, cr.y, cr.w, cr.h, 2);
      c.fillStyle = INK.exitBg; c.fill();
      c.lineWidth = 1; c.strokeStyle = INK.exitLine; c.stroke();
      c.save();
      c.fillStyle = INK.plateText; c.textAlign = 'center'; c.textBaseline = 'middle';
      var fs = Math.max(6.0, Math.min(8.4, Math.min(proj.ch * (proj.vertical ? 0.50 : 0.20), proj.cw * (proj.vertical ? 0.20 : 0.52))));
      c.font = '700 ' + fs.toFixed(1) + 'px ' + SANS;
      try { c.letterSpacing = '1px'; } catch (e) { }
      if (proj.vertical) {
        c.translate(cr.x + cr.w / 2, cr.y + cr.h / 2); c.rotate(-Math.PI / 2);
        c.fillText('EXIT', 0, 0.5);
      } else c.fillText('EXIT', cr.x + cr.w / 2, cr.y + cr.h / 2 + 0.5);
      c.restore();
    });
  }

  function drawDoorDynamic(c, m, t) {
    var d = m.door;
    if (!d || !d.open) return;
    var dc = ctr(d.at[0], d.at[1]);
    // flat accent plate on the open doorway (no radial glow or pulse)
    var along = proj.ch * 0.72, thick = proj.cw * 0.36;
    c.save(); c.translate(dc[0], dc[1]); c.rotate(forwardAngle());
    roundRect(c, -along, -thick, along * 2, thick * 2, 2);
    c.fillStyle = 'rgba(95,168,245,.18)'; c.fill();
    roundRect(c, -along * 0.80, -thick * 0.60, along * 1.60, thick * 1.20, 2);
    c.fillStyle = INK.accent; c.fill();
    c.restore();
    // open leaf projecting outboard from the door
    var out = d.at[0] < nearestAisle(d.at[0]) ? vec(-1, 0) : vec(1, 0);
    var ol = Math.sqrt(out[0] * out[0] + out[1] * out[1]) || 1;
    c.save();
    c.strokeStyle = INK.accentHi;
    c.lineWidth = Math.max(2, proj.cw * 0.075); c.lineCap = 'round';
    c.beginPath(); c.moveTo(dc[0], dc[1]); c.lineTo(dc[0] + (out[0] / ol) * proj.cw * 0.44, dc[1] + (out[1] / ol) * proj.cw * 0.44); c.stroke();
    c.restore();
  }

  function drawRequests(c, m, t) {
    (m.requests || []).forEach(function (r) {
      if (r.state !== 'pending') return;
      var p = ctr(r.at[0], r.at[1]);
      var rad = Math.min(proj.ch, proj.cw) * 0.42 + 1.8;
      c.save();
      c.beginPath(); c.arc(p[0], p[1], rad, 0, Math.PI * 2);
      c.strokeStyle = 'rgba(156,201,249,.9)';
      c.lineWidth = 1.4; c.stroke();
      c.restore();
    });
  }

  // ---------- sizing ----------------------------------------------------------
  // Site option fitDeck: on wide screens the stage height follows the deck plus
  // the inner margin, so the stage has no tall dead field above and below.
  function fittedStageHeight(W) {
    if (!geometry || W < 640) return 0;
    var bands = geometry.bands, cols = geometry.cols;
    var sidePad = 12, topPad = 16, botPad = 16;
    var lenF = 1888 / 1360, acrossF = 210 / 120;
    var availW = W - sidePad * 2;
    var ch = Math.max(10, Math.min(46, availW / (cols * lenF)));
    var cw = Math.min(ch * 0.55, ch * 0.52, availW / ((bands + 0.48) * acrossF), 30);
    cw = Math.max(8, cw);
    var gh = bands * cw;
    var half = gh / 2 + cw * 0.24;
    var deckH = 210 * (half / 60);
    return Math.ceil(deckH + topPad + botPad + 4);
  }
  function fitStage() {
    if (!opts.fitDeck || !host) return;
    var W = Math.max(10, Math.round(host.getBoundingClientRect().width));
    var want = fittedStageHeight(W);
    if (want) {
      if (Math.abs(host.getBoundingClientRect().height - want) > 0.6) host.style.height = want + 'px';
    } else if (host.style.height) {
      host.style.height = '';
    }
  }
  function sizeCanvas() {
    if (!host) return;
    fitStage();
    var rect = host.getBoundingClientRect();
    var dpr = Math.min(2.5, window.devicePixelRatio || 1);
    var w = Math.max(10, Math.round(rect.width)), h = Math.max(10, Math.round(rect.height));
    if (w === view.w && h === view.h && dpr === view.dpr) return;
    view = { w: w, h: h, dpr: dpr };
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    proj = makeProj();
    rebuildBg();
  }

  var alive = true;
  function frame(ms) {
    if (!alive) return;
    try { drawFrame(ms); } catch (e) { /* keep the loop alive */ }
    window.__cabinReady = true;
    requestAnimationFrame(frame);
  }

  if (window.ResizeObserver) new ResizeObserver(function () { fitStage(); sizeCanvas(); }).observe(host);
  window.addEventListener('resize', sizeCanvas);
  sizeCanvas();
  requestAnimationFrame(frame);
  setTimeout(sizeCanvas, 120); setTimeout(sizeCanvas, 600);

  function resetGeometry(g) {
    ents = {}; ordered = []; geometry = null; geoKey = ''; proj = null; motion = null;
    tr = { x: 0, y: 0, ang: 0, init: false }; seatedSig = '';
    if (g) applyMotion({ ok: true, geometry: g, entities: [], phase: 'empty' });
    sizeCanvas();
  }
  function setMotion(m) { if (m && m.geometry) applyMotion(m, performance.now()); }
  function destroy() {
    alive = false;
    try { window.removeEventListener('resize', sizeCanvas); } catch (e) { }
  }
  return {
    setMotion: setMotion,
    resetGeometry: resetGeometry,
    resize: sizeCanvas,
    destroy: destroy,
    debug: function () {
      return {
        phase: motion ? motion.phase : '', label: motion ? (motion.phase_label || '') : '',
        geometry: geometry, proj: proj, entities: ents, ordered: ordered,
        view: view, canvas: canvas, host: host,
      };
    },
  };
}
