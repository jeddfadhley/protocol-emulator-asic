// Chronium video designer: the "scene" layout of a design file, the sketch
// renderer, the checks and the budget. Runs in the browser and in node
// (tools/designer/test_designer.js).
//
// Two kinds of field:
//  - chip fields: drawn by the chip programs now (sw/pemu/scene.py on the
//    video2 branch). The sketch follows scene.py's exact pixel rules, so the
//    exact chip run must match it pixel for pixel.
//  - sketch-only fields (EXTRAS): designed here, formulas fixed in the shared
//    schema, not on the chip yet. The exact run strips them (chipDesign) and
//    compares the chip with the sketch of the stripped design.
//
// A frame is 640 x 480 wire values, as sw/pemu/video.py hashes them: bits
// 0-2 = R1 G1 B1, bits 4-6 = R0 G0 B0 (the TinyVGA PMOD on uio).
(function (root) {
  "use strict";

  const W = 640, H = 480;
  const BAYER4 = [0, 2, 1, 3];
  const LEVEL_HEX = ["00", "55", "AA", "FF"];
  const FRAME_TIME = 840000;
  const SPEEDS = { slow: 8, medium: 7, fast: 6 };     // GRID_LO; period 2^(GRID_LO + 4)
  const SUN_MIN = 12;
  const RAM_WORDS = 1024;
  const PALM_W = 16, PALM_COUNT = 3;     // engine 2: a 16-cell word a palm row, up to 3 palms a side

  // Python's round(): halves go to the even neighbour
  function pyRound(x) {
    const f = Math.floor(x), d = x - f;
    if (d > 0.5) return f + 1;
    if (d < 0.5) return f;
    return f % 2 === 0 ? f : f + 1;
  }
  const mod = (a, m) => ((a % m) + m) % m;

  // ----- colours -----
  function levelsOf(hex) {
    const t = String(hex).trim().replace(/^#/, "").toUpperCase();
    if (!/^[0-9A-F]{6}$/.test(t)) return null;
    const out = [];
    for (let i = 0; i < 6; i += 2) {
      const k = LEVEL_HEX.indexOf(t.slice(i, i + 2));
      if (k < 0) return null;
      out.push(k);
    }
    return out;
  }
  const hexOf = (lv) => "#" + lv.map((v) => LEVEL_HEX[v]).join("");
  const wireOf = (lv) => (lv[0] >> 1) | ((lv[1] >> 1) << 1) | ((lv[2] >> 1) << 2)
    | ((lv[0] & 1) << 4) | ((lv[1] & 1) << 5) | ((lv[2] & 1) << 6);
  function rgbOfWire(c) {
    const ch = (hi, lo) => 85 * (2 * ((c >> hi) & 1) + ((c >> lo) & 1));
    return [ch(0, 4), ch(1, 5), ch(2, 6)];
  }
  function nearest(hex) {
    const t = String(hex).replace(/^#/, "");
    if (!/^[0-9a-fA-F]{6}$/.test(t)) return "#000000";
    return hexOf([0, 2, 4].map((i) => Math.min(3, Math.round(parseInt(t.slice(i, i + 2), 16) / 85))));
  }
  // the centre line keeps the road's (sky's) low green and low blue bits
  const dashOk = (hex, skyWire) => { const lv = levelsOf(hex); return !!lv && ((wireOf(lv) ^ skyWire) & 0x60) === 0; };
  const dashLegal = (skyWire) => `with this sky, green must be ${(skyWire >> 5) & 1 ? "55 or FF" : "00 or AA"} and blue ${(skyWire >> 6) & 1 ? "55 or FF" : "00 or AA"}`;
  const PALETTE = [];
  for (let b = 0; b < 4; b++) for (let r = 0; r < 4; r++) for (let g = 0; g < 4; g++) PALETTE.push(hexOf([r, g, b]));

  // ----- which fields the chip draws now -----
  // path under "scene" -> what it is; chipDesign() removes these for the exact run.
  const EXTRAS = {
    "sun.stripes.speed": "moving sun stripes",
    "grid.verticals": "converging grid lines (squares)",
    "palms.speed": "moving palms",
  };
  function getPath(o, p) { return p.split(".").reduce((a, k) => (a == null ? undefined : a[k]), o); }
  function delPath(o, p) {
    const ks = p.split("."), last = ks.pop();
    const parent = ks.reduce((a, k) => (a == null ? undefined : a[k]), o);
    if (parent && typeof parent === "object") delete parent[last];
  }
  // the design as the chip can build it today, and what was left out
  function chipDesign(design) {
    const d = JSON.parse(JSON.stringify(design));
    delete d.check;
    const left = [];
    if (!d.scene) return { design: d, left };
    for (const [p, what] of Object.entries(EXTRAS)) {
      const v = getPath(d.scene, p);
      if (v === undefined) continue;
      const same = (p === "sun.stripes.speed" || p === "palms.speed") && v === 0;
      if (!same) left.push(what);
      delPath(d.scene, p);
    }
    return { design: d, left };
  }

  // ----- checks -----
  function err(list, path, msg) { list.push(`${path}: ${msg}`); }
  function keys(list, path, obj, allowed) {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) { err(list, path, "must be an object"); return false; }
    for (const k of Object.keys(obj)) if (!allowed.includes(k)) err(list, path, `unknown field "${k}"`);
    return true;
  }
  function num(list, path, v, lo, hi, opts = {}) {
    if (v === undefined && opts.def !== undefined) return opts.def;
    if (typeof v !== "number" || !isFinite(v)) { err(list, path, "must be a number"); return lo; }
    if (v < lo || v > hi) err(list, path, `${v} is outside ${lo}..${hi}`);
    if (opts.int && !Number.isInteger(v)) err(list, path, `${v} must be a whole number`);
    if (opts.even && v % 2) err(list, path, `${v} must be even`);
    return v;
  }
  function sprite(list, path, rows, maxW, chars) {
    if (!Array.isArray(rows) || !rows.length) { err(list, path, "a list of rows"); return { w: 1, rows: [[0]] }; }
    const w = String(rows[0]).length;
    if (w < 1 || w > maxW) err(list, path, `rows must be 1 to ${maxW} characters`);
    const out = rows.map((r, i) => {
      if (typeof r !== "string" || r.length !== w) { err(list, `${path}[${i}]`, `every row must be ${w} characters`); return []; }
      return Array.from(r).map((ch) => {
        const k = chars.indexOf(ch);
        if (k < 0) { err(list, `${path}[${i}]`, `"${ch}" is not one of ${chars.split("").join(" ")}`); return 0; }
        return k;
      });
    });
    return { w, rows: out };
  }

  // Check a design: {errors, scene}; scene holds wire bytes and the per-line
  // records the renderer and the budget use.
  function compile(design) {
    const e = [];
    if (!design || design.chronium_video !== 1) err(e, "chronium_video", "a design starts with \"chronium_video\": 1");
    keys(e, "design", design, ["chronium_video", "title", "palette", "scene", "frames", "check"]);
    const pal = (design && design.palette) || {};
    for (const [k, v] of Object.entries(pal)) if (!levelsOf(v)) err(e, `palette.${k}`, `${v} is not one of the 64 colours`);
    const colour = (path, v, def) => {
      if (v === undefined) v = def;
      if (typeof v === "string" && Object.prototype.hasOwnProperty.call(pal, v)) v = pal[v];
      const lv = levelsOf(v);
      if (!lv) { err(e, path, `${JSON.stringify(v)} is not one of the 64 colours (nearest ${nearest(v)})`); return [0, 0, 0]; }
      return lv;
    };
    if (design && design.frames !== undefined) num(e, "frames", design.frames, 1, 600, { int: true });
    const s = design && design.scene;
    if (!keys(e, "scene", s, ["horizon", "sky", "ground", "sun", "road", "grid", "palms", "car", "title"])) return { errors: e, scene: null };
    const c = {};
    const h = c.horizon = num(e, "scene.horizon", s.horizon, 100, 460, { int: true, def: 300 });
    const N = H - h;
    const sky = s.sky || {}, ground = s.ground || {};
    keys(e, "scene.sky", sky, ["colour"]); keys(e, "scene.ground", ground, ["colour"]);
    c.sky = wireOf(colour("scene.sky.colour", sky.colour, "#000055"));
    c.ground = wireOf(colour("scene.ground.colour", ground.colour, "#000000"));
    const grid = s.grid || {};
    keys(e, "scene.grid", grid, ["colour", "lines", "speed", "haze", "verticals"]);
    c.grid = wireOf(colour("scene.grid.colour", grid.colour, "#FF00AA"));
    const speed = grid.speed === undefined ? "slow" : grid.speed;
    if (!(speed in SPEEDS)) err(e, "scene.grid.speed", `must be one of ${Object.keys(SPEEDS).join(", ")}`);
    c.period = 1 << ((SPEEDS[speed] || 8) + 4);
    const lines = num(e, "scene.grid.lines", grid.lines, 1, 64, { def: 10 });
    c.haze = num(e, "scene.grid.haze", grid.haze, 0, 60, { int: true, def: 4 });
    if (grid.verticals !== undefined && keys(e, "scene.grid.verticals", grid.verticals, ["spacing"])) {
      c.verticals = { spacing: num(e, "scene.grid.verticals.spacing", grid.verticals.spacing, 16, 640, { int: true }) };
    }
    // road (scene.py): surface = sky colour, edges = grid colour, centre line
    const road = s.road || {};
    keys(e, "scene.road", road, ["width", "vanish", "dash"]);
    const roadW = num(e, "scene.road.width", road.width, 0, 640, { int: true, def: 360 });
    c.road = { width: roadW, vanish: num(e, "scene.road.vanish", road.vanish, 160, 480, { int: true, even: true, def: 320 }) };
    // the dash's 5 set-pin bits (R1 G1 B1 VSYNC R0); the chip keeps the road's G0 and B0
    if (road.dash === false) c.road.dash = c.sky & 0x1f;
    else if (road.dash === undefined) c.road.dash = 0b11011;
    else if (keys(e, "scene.road.dash", road.dash, ["colour", "width", "per_square", "length", "gap"])) {
      const d = road.dash;
      if ((d.width !== undefined && d.width !== 2) || (d.per_square !== undefined && d.per_square !== 1)
          || (d.length === undefined ? 1 : d.length) !== (d.gap === undefined ? 1 : d.gap)) {
        err(e, "scene.road.dash", "the chip draws width 2, per_square 1 and length = gap (other values are planned)");
      }
      if (d.colour === undefined) c.road.dash = 0b11011;
      else {
        const w = wireOf(colour("scene.road.dash.colour", d.colour));
        if ((w ^ c.sky) & 0x60) err(e, "scene.road.dash.colour", `must keep the sky's low green and low blue bits (the chip sets only R1 G1 B1 R0): ${dashLegal(c.sky)}`);
        c.road.dash = w & 0x1f;
      }
    } else c.road.dash = 0b11011;
    c.road.dashWire = (c.road.dash | (c.sky & 0xe0)) & 0x77;
    // sun (scene.py _sun)
    c.sunLeft = SUN_MIN;
    c.stripeSpeed = 0;
    const sunLines = new Map();
    if (s.sun) {
      const sun = s.sun;
      keys(e, "scene.sun", sun, ["centre", "radius", "stops", "stripes"]);
      const ctr = Array.isArray(sun.centre) && sun.centre.length === 2 ? sun.centre : [320, 200];
      const cx = num(e, "scene.sun.centre[0]", ctr[0], 0, W - 1, { int: true });
      const cy = num(e, "scene.sun.centre[1]", ctr[1], 0, H - 1, { int: true });
      const r = num(e, "scene.sun.radius", sun.radius, 8, 126, { int: true, def: 110 });
      if (cx - r < SUN_MIN || cx + r > 630) err(e, "scene.sun", `the sun must fit on the screen: left edge ${cx - r} must be ${SUN_MIN} or more, right edge ${cx + r} at most 630`);
      c.sunLeft = cx - r;
      const stops = (sun.stops || [[0, "#FFFF55"], [1, "#FF0055"]])
        .map((st, i) => [num(e, `scene.sun.stops[${i}]`, st[0], 0, 1), colour(`scene.sun.stops[${i}]`, st[1])])
        .sort((a, b) => a[0] - b[0]);
      const st = sun.stripes || {};
      keys(e, "scene.sun.stripes", st, ["from", "count", "gap", "speed"]);
      const count = num(e, "scene.sun.stripes.count", st.count, 0, 20, { int: true, def: 0 });
      const gap = Array.isArray(st.gap) ? st.gap : [2, 8];
      const g0 = num(e, "scene.sun.stripes.gap[0]", gap[0], 0, 40, { int: true });
      const g1 = num(e, "scene.sun.stripes.gap[1]", gap[1], 0, 40, { int: true });
      const from = num(e, "scene.sun.stripes.from", st.from, 0, 1, { def: 0.5 });
      c.stripeSpeed = num(e, "scene.sun.stripes.speed", st.speed, 0, 8, { def: 0 });
      c.sun = { cx, cy, r, stops, count, g0, g1, from };
      const span = 2 * r, top = Math.max(0, cy - r), bottom = Math.min(h - 1, cy + r);
      for (let y = top; y <= bottom; y++) {
        const dy = y + 0.5 - cy;
        if (Math.abs(dy) >= r) continue;
        const hw = Math.sqrt(r * r - dy * dy);
        const Wd = pyRound((2 * hw - 3) / 2);
        if (Wd < 0) continue;
        const L = Math.min(63, Math.max(0, pyRound((cx - hw - c.sunLeft) / 2)));
        const f = (y + 0.5 - (cy - r)) / span;
        let k = 0; stops.forEach(([g], i) => { if (g <= f) k = i; });
        const [f0, c0] = stops[k], [f1, c1] = stops[Math.min(k + 1, stops.length - 1)];
        const u = f1 === f0 ? 0 : Math.min(1, Math.max(0, (f - f0) / (f1 - f0)));
        const t = (BAYER4[y % 4] + 0.5) / 4;
        const lv = c0.map((a, i) => Math.min(3, Math.trunc(a + (c1[i] - a) * u + t)));
        sunLines.set(y, { L, W: Wd, colour: wireOf(lv) });
      }
    }
    // line records (scene.py), the road centre moved for road.vanish
    c.records = [];
    for (let y = 0; y < H; y++) {
      if (y < h) { c.records.push(sunLines.has(y) ? { kind: "sun", ...sunLines.get(y) } : { kind: "sky" }); continue; }
      const n = y - h + 1;
      if (n <= c.haze) { c.records.push({ kind: "sky" }); continue; }
      const depth = pyRound(lines * c.period * (c.haze + 1) / n);
      const full = roadW * n / N;
      const w = Math.min(150, Math.max(0, pyRound((full - 16) / 4)));
      const centre = c.road.vanish + (320 - c.road.vanish) * n / N;
      const L = pyRound((centre - 320) / 2) + 154 - w;
      if (L < 0 || L > 255) { err(e, "scene.road", `line ${y} puts the road off the screen (narrower road or vanishing point nearer the centre)`); break; }
      c.records.push({ kind: "ground", depth, L, W: w, n, centre });
    }
    // palm row (scene.py _palms): one 16-wide bitmap at shrinking cell sizes, mirrored
    if (s.palms !== undefined && keys(e, "scene.palms", s.palms, ["rows", "anchor", "count", "x", "aim", "near", "cell", "spacing", "speed", "colour"])) {
      const p = s.palms;
      const sp = sprite(e, "scene.palms.rows", p.rows, PALM_W, ".#");
      if (sp.rows.length > 32) err(e, "scene.palms.rows", "at most 32 rows");
      c.palms = {
        ...sp,
        anchor: num(e, "scene.palms.anchor", p.anchor, 0, PALM_W - 1, { int: true, def: Math.floor(sp.w / 2) }),
        count: num(e, "scene.palms.count", p.count, 1, PALM_COUNT, { int: true, def: 3 }),
        x: num(e, "scene.palms.x", p.x, -640, 638, { int: true, even: true, def: 60 }),
        cell: num(e, "scene.palms.cell", p.cell, 2, 16, { int: true, even: true, def: 10 }),
        aim: p.aim === undefined ? undefined : num(e, "scene.palms.aim", p.aim, -640, 1280, { int: true, even: true }),
        near: num(e, "scene.palms.near", p.near, 1, 8, { def: 1 }),
        spacing: num(e, "scene.palms.spacing", p.spacing, 0.1, 8, { def: 1 }),
        speed: num(e, "scene.palms.speed", p.speed, 0, 0.25, { def: 0 }),
        ink: wireOf(colour("scene.palms.colour", p.colour, "#000000")),
      };
      // the chip reads one 16-bit word a row: pad narrower bitmaps on the right
      c.palms.rows = c.palms.rows.map((r) => r.concat(Array(PALM_W - r.length).fill(0)));
      c.palms.w = PALM_W;
    }
    if (s.car !== undefined && keys(e, "scene.car", s.car, ["rows", "cell", "bottom", "light"])) {
      const k = s.car;
      c.car = {
        ...sprite(e, "scene.car.rows", k.rows, 32, ".#o"),
        cell: num(e, "scene.car.cell", k.cell, 2, 8, { int: true, even: true, def: 4 }),
        bottom: num(e, "scene.car.bottom", k.bottom, h, H - 1, { int: true, def: 470 }),
        light: wireOf(colour("scene.car.light", k.light, "#FF0055")),
      };
      // vga_car: 22 cells a half of 4 pixels, a row all black or all light, 4 lines a row
      if (c.car.cell !== 4) err(e, "scene.car.cell", "the chip draws cells of 4 pixels");
      if (c.car.w !== 22) err(e, "scene.car.rows", "the chip draws a half of 22 cells");
      c.car.rows.forEach((r, i) => { if (r.includes(1) && r.includes(2)) err(e, `scene.car.rows[${i}]`, "a row is all black or all light ('#' or 'o', not both)"); });
      if (c.road.vanish !== 320) err(e, "scene.car", "needs road.vanish 320 (the car sits on the centre line)");
      if (c.car.bottom - c.car.rows.length * c.car.cell + 1 <= h) err(e, "scene.car", "must be below the horizon");
    }
    if ((s.palms !== undefined || s.title !== undefined) && s.car === undefined) err(e, "scene", "palms and the title need the car (engine 2 runs them in one program)");
    // title (scene.py _title): vga_car's loop, 44 cells of 4 pixels from x, 4 lines a row
    if (s.title !== undefined && keys(e, "scene.title", s.title, ["rows", "colours", "top", "x"])) {
      const t = s.title;
      const sp = sprite(e, "scene.title.rows", t.rows, 44, ".#");
      if (sp.w !== 44) err(e, "scene.title.rows", "every row must be 44 characters");
      if (sp.rows.length > 16) err(e, "scene.title.rows", "at most 16 rows");
      sp.rows.forEach((r, i) => { if (r[21] !== r[22]) err(e, `scene.title.rows[${i}]`, "cells 21 and 22 are drawn as one cell: they must match"); });
      const cols = Array.isArray(t.colours) ? t.colours : [];
      if (cols.length !== sp.rows.length) err(e, "scene.title.colours", "one colour a row");
      c.title = {
        rows: sp.rows, inks: sp.rows.map((_, i) => wireOf(colour(`scene.title.colours[${i}]`, cols[i], "#FFFF55"))),
        top: num(e, "scene.title.top", t.top, 1, H - 1, { int: true, def: 40 }),
        x: num(e, "scene.title.x", t.x, 2, W - 4 * 45, { int: true, even: true, def: 232 }),
      };
      c.title.bottom = c.title.top + 4 * sp.rows.length - 1;
      for (let y = c.title.top; y <= Math.min(H - 1, c.title.bottom); y++) {
        if (c.records[y] && c.records[y].kind !== "sky") { err(e, "scene.title", `line ${y} is not plain sky`); break; }
      }
    }
    return { errors: e, scene: e.length ? null : c };
  }

  // ----- palm placement (sketch only; the formulas are in the shared schema) -----
  // Palm i stands at distance z = 1 + i * spacing - phase (z = 1: its foot on
  // the bottom line). Foot line horizon - 1 + round(N / z), cell size
  // round(cell / z) (not drawn under 1 pixel), trunk foot x moves from palms.x
  // toward the road's vanishing point as 1 / z.
  function palmPlacements(c, frame) {
    const p = c.palms; if (!p || !p.count) return [];
    const N = H - c.horizon, out = [];
    const phase = mod(frame * p.speed, p.spacing);
    const near = p.near || 1, zmax = near + (p.count - 1) * p.spacing;
    for (let i = 0; i <= p.count; i++) {
      const z = near + i * p.spacing - phase;
      if (z > zmax + 1e-9 || z <= 0.2) continue;
      const cell = Math.max(2, 2 * pyRound(p.cell / z / 2));      // engine 2: even cells only
      const base = c.horizon - 1 + pyRound(N / z);
      const aim = p.aim === undefined ? c.road.vanish : p.aim;       // where the row converges
      const xb = 2 * Math.floor((aim + (p.x - aim) / z) / 2);
      const x0 = xb - p.anchor * cell;
      out.push({ i, z, cell, base, x0, right: W - x0 - PALM_W * cell, top: base - p.rows.length * cell + 1 });
    }
    return out;
  }

  // ----- the sketch: one frame (frame 0 = the first whole frame) -----
  function render(c, frame, out) {
    out = out || new Uint8Array(W * H);
    const sky = c.sky & 0x77, ground = c.ground & 0x77, grid = c.grid & 0x77;
    const t = FRAME_TIME * (frame + 1);         // scene.py: expected(frame + 1)
    const N = H - c.horizon;
    let gaps = null;
    if (c.sun && c.sun.count) {
      const { cy, r, count, g0, g1, from } = c.sun;
      gaps = new Set();
      const y0 = cy - r + from * 2 * r, step = (cy + r - y0) / count;
      const off = Math.floor(frame * c.stripeSpeed);      // sketch only: moving stripes
      for (let k = 0; k < count; k++) {
        const g = g0 + (g1 - g0) * k / Math.max(1, count - 1);
        let cc = y0 + step * (k + 0.5);
        if (off) cc = y0 + mod(cc - y0 + off, cy + r - y0);
        const a = pyRound(cc - g / 2);
        for (let y = a; y < a + Math.max(1, pyRound(g)); y++) gaps.add(y);
      }
    }
    const put = (row, a, b, v) => { for (let x = Math.max(0, a); x < Math.min(W, b); x++) out[row + x] = v; };
    for (let y = 0; y < H; y++) {
      const row = y * W, rec = c.records[y];
      if (rec.kind === "sky") { out.fill(sky, row, row + W); continue; }
      if (rec.kind === "sun") {
        out.fill(sky, row, row + W);
        if (!gaps || !gaps.has(y)) { const x0 = c.sunLeft + 2 * rec.L; put(row, x0, x0 + 2 * rec.W + 3, rec.colour & 0x77); }
        continue;
      }
      const dd = mod(rec.depth + t, c.period);
      const on = dd < c.period / 16;
      out.fill(on ? grid : ground, row, row + W);
      if (c.verticals && !on) {
        // converging lines: at the bottom line every `spacing` pixels out from
        // the road's bottom edges, each straight to the vanishing point
        const vx = c.road.vanish, s = rec.n / N;
        for (let j = 1; j < 64; j++) {
          const off = c.road.width / 2 + j * c.verticals.spacing;
          let any = false;
          for (const sign of [-1, 1]) {
            const x = 2 * Math.floor((vx + (320 + sign * off - vx) * s) / 2);
            if (x >= 0 && x < W) { put(row, x, x + 2, grid); any = true; }
          }
          if (!any) break;
        }
      }
      // the road (scene.py): edge, half, centre line, half, edge
      const x0 = 4 + 2 * rec.L, half = 2 * rec.W + 5;
      put(row, x0, x0 + 2, grid);
      put(row, x0 + 2, x0 + 2 + half, sky);
      put(row, x0 + 2 + half, x0 + 4 + half, dd >= c.period / 2 ? sky : c.road.dashWire);
      put(row, x0 + 4 + half, x0 + 4 + 2 * half, sky);
      put(row, x0 + 4 + 2 * half, x0 + 6 + 2 * half, grid);
    }
    // title (vga_car's loop on engine 2): a colour a row
    if (c.title) {
      const t = c.title;
      for (let y = t.top; y <= t.bottom && y < H; y++) {
        const ri = Math.floor((y - t.top) / 4), r = t.rows[ri], v = t.inks[ri] & 0x77;
        r.forEach((b, j) => { if (b) for (let xx = 0; xx < 4; xx++) out[y * W + t.x + 4 * j + xx] = v; });
      }
    }
    // palms: the palm colour, mirrored about the screen centre
    if (c.palms) {
      const ink = c.palms.ink & 0x77;
      for (const pl of palmPlacements(c, frame)) {
        c.palms.rows.forEach((r, ri) => {
          for (let yy = 0; yy < pl.cell; yy++) {
            const y = pl.top + ri * pl.cell + yy;
            if (y < 0 || y >= H) continue;
            r.forEach((b, j) => {
              if (!b) return;
              for (let xx = 0; xx < pl.cell; xx++) {
                const x = pl.x0 + j * pl.cell + xx;
                if (x >= 0 && x < W) { out[y * W + x] = ink; out[y * W + (W - 1 - x)] = ink; }
              }
            });
          }
        });
      }
    }
    // car: the left half, mirrored; '#' black, 'o' the light colour
    if (c.car) {
      const k = c.car, top = k.bottom - k.rows.length * k.cell + 1;
      k.rows.forEach((r, ri) => {
        for (let yy = 0; yy < k.cell; yy++) {
          const y = top + ri * k.cell + yy;
          if (y < 0 || y >= H) continue;
          r.forEach((b, j) => {
            if (!b) return;
            const v = b === 2 ? k.light & 0x77 : 0;
            for (let xx = 0; xx < k.cell; xx++) {
              const x = 320 - (k.w - j) * k.cell + xx;
              if (x >= 0 && x < 320) { out[y * W + x] = v; out[y * W + (W - 1 - x)] = v; }
            }
          });
        }
      });
    }
    return out;
  }

  // ----- engine 2 layout rules (video2, 9 Dec) -----
  // On every line engine 2's objects (palms both sides, the car) must come
  // left to right without overlapping: the black part of each on that line
  // at least GAP pixels from the next (it sets up the next object in that gap), and no engine-1 colour change (sun edge,
  // road edge, centre line) may fall inside a palm's black run. The car may
  // cross the centre line (pixels 319-322: the program knows them).
  const GAP = 16;
  function objectsOnLine(c, pls, y) {
    const out = [];
    for (const p of pls) {
      if (y < p.top || y > p.base) continue;
      const r = c.palms.rows[Math.floor((y - p.top) / p.cell)];
      const f = r.indexOf(1), l = r.lastIndexOf(1);
      if (f < 0) continue;                               // nothing black on this line
      const a = p.x0 + f * p.cell, b = p.x0 + (l + 1) * p.cell;
      out.push({ name: `palm ${p.i + 1} (cell ${p.cell}) left`, a, b, row: r, cell: p.cell, x0: p.x0, mirror: false });
      out.push({ name: `palm ${p.i + 1} (cell ${p.cell}) right`, a: W - b, b: W - a, row: r, cell: p.cell, x0: p.x0, mirror: true });
    }
    if (c.car) {
      const k = c.car, top = k.bottom - k.rows.length * k.cell + 1;
      if (y >= top && y <= k.bottom) {
        const r = k.rows[Math.floor((y - top) / k.cell)], f = r.findIndex((v) => v);
        if (f >= 0) out.push({ name: "car", a: 320 - (k.w - f) * k.cell, b: 320 + (k.w - f) * k.cell, car: true, row: r, cell: k.cell });
      }
    }
    return out.sort((p, q) => p.a - q.a);
  }
  function engine1Edges(c, y, frame) {
    const rec = c.records[y], e = [];
    if (rec.kind === "sun") { const x0 = c.sunLeft + 2 * rec.L; e.push(x0, x0 + 2 * rec.W + 3); }
    if (rec.kind === "ground") {
      const x0 = 4 + 2 * rec.L, h = 2 * rec.W + 5;
      e.push(x0, x0 + 2, x0 + 2 + h, x0 + 4 + h, x0 + 4 + 2 * h, x0 + 6 + 2 * h);
      e.centre = [x0 + 2 + h, x0 + 4 + h];      // the centre line's edges: the car program knows them
    }
    return e;
  }
  // scene.py's rules for engine 2 (palm_check and _palms): every palm is
  // drawn on every palm line at a fixed time, so the palm boxes (16 cells)
  // must not overlap: GAP pixels apart, left to right, and from their
  // mirrors; boxes from pixel 2; the palms and the title above the car; one
  // background colour on each palm line from 2 pixels before the first black
  // cell (where the background is sampled) to the box's end (where it is
  // written back), over the frames the grid takes to repeat (64).
  const CHECK_FRAMES = 64;
  function engine2Check(c, frame = 0) {
    const found = new Map();            // message -> [first line, last line]
    const note = (msg, y) => { const r = found.get(msg); if (r) r[1] = y; else found.set(msg, [y, y]); };
    const done = () => ({ problems: [...found].map(([m, [a, b]]) => (a === b ? `line ${a}: ${m}` : `lines ${a}-${b}: ${m}`)), most });
    let most = 0;
    if (!c.palms && !c.car) return done();
    const carTop = c.car ? c.car.bottom - c.car.rows.length * c.car.cell + 1 : H;
    const pls = palmPlacements(c, frame);
    if (c.palms) {
      const name = (p) => `palm ${p.i + 1} (cell ${p.cell})`;
      for (const p of pls) {
        if (p.x0 < 2) note(`${name(p)} starts at pixel ${p.x0} (from pixel 2)`, Math.max(0, p.top));
        if (p.top < 1) note(`${name(p)} goes above the screen`, 0);
        if (p.base > carTop - 2) note(`${name(p)}'s foot is not 2 lines above the car (line ${carTop})`, p.base);
      }
      const o = pls.slice().sort((p, q) => p.x0 - q.x0);
      for (let i = 1; i < o.length; i++) {
        const g = o[i].x0 - (o[i - 1].x0 + PALM_W * o[i - 1].cell);
        if (g < GAP) note(`${name(o[i - 1])} and ${name(o[i])}: their 16-cell boxes are ${g} px apart (need ${GAP})`, Math.max(o[i].top, o[i - 1].top));
      }
      if (o.length) {
        const q = o[o.length - 1], g = 2 * (320 - (q.x0 + PALM_W * q.cell));
        if (g < GAP) note(`${name(q)} is ${g} px from its mirror (need ${GAP})`, q.top);
      }
      most = 2 * pls.length;
      // the background on each palm line, without the engine-2 objects
      const bare = Object.assign({}, c, { palms: null, car: null, title: null, verticals: null });   // verticals: sketch only
      const first = Math.max(1, Math.min(...pls.map((p) => p.top))), last = Math.min(H - 1, Math.max(...pls.map((p) => p.base)));
      const spans = [];
      for (let y = first; y <= last; y++) {
        for (const p of pls) {
          if (y < p.top || y > p.base) continue;
          const r = c.palms.rows[Math.floor((y - p.top) / p.cell)];
          const f = r.indexOf(1), l = r.lastIndexOf(1);
          if (f < 0) continue;
          spans.push([y, p.x0 + f * p.cell - 2, p.x0 + PALM_W * p.cell, name(p) + " left"]);
          spans.push([y, p.right + (PALM_W - 1 - l) * p.cell - 2, p.right + PALM_W * p.cell, name(p) + " right"]);
        }
      }
      const buf = new Uint8Array(W * H);
      for (let f = 0; f < CHECK_FRAMES && spans.length; f++) {
        render(bare, f, buf);
        for (const [y, a, b, nm] of spans) {
          const row = y * W, v = buf[row + Math.max(0, a)];
          for (let x = Math.max(0, a); x <= Math.min(W - 1, b); x++) if (buf[row + x] !== v) { note(`${nm} crosses a colour change (sun, road, kerb or grid edge)`, y); break; }
        }
      }
    }
    if (c.title && c.palms && pls.length && c.title.bottom > Math.min(...pls.map((p) => p.top)) - 2) note("the title must end 2 lines above the first palm line", c.title.bottom);
    // the car's black and light runs (left half and its mirror) must not contain a sun or road edge
    if (c.car) {
      for (let y = carTop; y <= c.car.bottom; y++) {
        const o = objectsOnLine(c, [], y).find((q) => q.car);
        if (!o) continue;
        most = Math.max(most, 1);
        const edges = engine1Edges(c, y, frame);
        const k = c.car, inner = edges.centre || [];
        const runs = [];
        let j = 0;
        while (j < k.w) {
          if (!o.row[j]) { j++; continue; }
          let q = j; while (q < k.w && o.row[q]) q++;
          const a = 320 - (k.w - j) * k.cell, b = 320 - (k.w - q) * k.cell;
          runs.push([a, b], [W - b, W - a]);
          j = q;
        }
        if (o.row[k.w - 1]) { const a = 320 - (k.w - o.row.lastIndexOf(0) - 1) * k.cell; runs.push([a, W - a]); }
        for (const [a, b] of runs) {
          if (edges.some((x) => x > a && x < b && !inner.includes(x))) { note(`the car covers a ${c.records[y].kind === "sun" ? "sun" : "road"} edge`, y); break; }
        }
      }
    }
    return done();
  }
  // the nearest palm row that passes engine2Check: changes spacing, x, then count
  function legalPalms(design) {
    const base = compile(design);
    if (!base.scene || !base.scene.palms) return null;
    const p0 = design.scene.palms, c0 = base.scene.palms;
    const tries = [];
    for (let count = c0.count; count >= 1; count--)
      for (let near = 1; near <= 3.01; near += 0.05)
        for (let sp = 0.2; sp <= 2.01; sp += 0.1)
          for (let aim = 0; aim <= 640; aim += 40)
            for (let x = -400; x <= 300; x += 10) {
              const t = { count, near: Math.round(near * 100) / 100, spacing: Math.round(sp * 10) / 10, aim, x };
              t.cost = (c0.count - count) * 1e6 + Math.abs(t.near - c0.near) * 1000 + Math.abs(t.spacing - c0.spacing) * 200
                + Math.abs(aim - (c0.aim === undefined ? base.scene.road.vanish : c0.aim)) + Math.abs(x - c0.x);
              tries.push(t);
            }
    tries.sort((a, b) => a.cost - b.cost);
    // cheap geometry first, then the full check
    let n = 0;
    for (const t of tries) {
      const d = JSON.parse(JSON.stringify(design));
      Object.assign(d.scene.palms, { count: t.count, near: t.near, spacing: t.spacing, aim: t.aim, x: t.x });
      const c = compile(d);
      if (!c.scene) continue;
      const pls = palmPlacements(c.scene, 0), carTop = c.scene.car ? c.scene.car.bottom - c.scene.car.rows.length * c.scene.car.cell + 1 : H;
      if (pls.some((p) => p.x0 < 2 || p.top < 1 || p.base > carTop - 2)) continue;
      const o = pls.slice().sort((p, q) => p.x0 - q.x0);
      if (o.some((p, i) => i && p.x0 - (o[i - 1].x0 + PALM_W * o[i - 1].cell) < GAP)) continue;
      if (2 * (320 - (o[o.length - 1].x0 + PALM_W * o[o.length - 1].cell)) < GAP) continue;
      if (++n > 400) break;
      if (!engine2Check(c.scene).problems.length) return { count: t.count, near: t.near, spacing: t.spacing, aim: t.aim, x: t.x };
    }
    return null;
  }

  // the nearest car that passes engine2Check: smaller even cells, then a lower or higher bottom line
  function legalCar(design) {
    const base = compile(design);
    if (!base.scene || !base.scene.car) return null;
    const k0 = design.scene.car;
    const tries = [];
    for (const cell of [8, 6, 4, 2]) for (let db = 0; db <= 120; db += 2) for (const sb of db ? [1, -1] : [1]) {
      tries.push({ cell, bottom: k0.bottom + sb * db, cost: Math.abs(cell - k0.cell) * 1000 + (cell > k0.cell ? 500 : 0) + db });
    }
    tries.sort((a, b) => a.cost - b.cost);
    for (const t of tries) {
      if (t.bottom < base.scene.horizon || t.bottom > H - 1) continue;
      const d = JSON.parse(JSON.stringify(design));
      Object.assign(d.scene.car, { cell: t.cell, bottom: t.bottom });
      const c = compile(d);
      if (c.scene && !engine2Check(c.scene).problems.some((m) => m.includes("car"))) return { cell: t.cell, bottom: t.bottom };
    }
    return null;
  }

  // ----- budget -----
  function budget(c, frame = 0) {
    const items = [];
    // as scene.py: a run of sky lines is 1 word, sun and ground lines 2, 2 for the frame's end
    let stream = 2;
    c.records.forEach((r, y) => { if (r.kind !== "sky") stream += 2; else if (!y || c.records[y - 1].kind !== "sky") stream += 1; });
    const nPalms = c.palms ? c.palms.count : 0;
    const palmWords = c.palms ? c.palms.rows.length + 5 * nPalms : 0;
    const carWords = c.car ? 6 * c.car.rows.length + 12 : 0;
    const titleWords = c.title ? 6 * c.title.rows.length : 0;
    items.push({ name: "Packet RAM", used: stream + palmWords + carWords + titleWords + 1, limit: RAM_WORDS, unit: "words",
      note: `line records ${stream} (a run of sky lines 1, sun and ground 2 a line) · palms ${palmWords} (bitmap a word a row, 5 a palm) · car ${carWords} (6 a row) · title ${titleWords} (6 a row) · 1 dropped at least` });
    items.push({ name: "Engine 0 program", used: 64, limit: 512, unit: "words", note: "sync" });
    items.push({ name: "Engine 1 program", used: 64, limit: 512, unit: "words", note: "sky, sun, ground, grid, road and centre line (scene.py today)" });
    items.push({ name: "Engine 2 program", used: c.car ? 128 + (c.palms ? 340 + (c.title ? 42 : 0) : 0) : 0, limit: 512, unit: "words", note: "car, palms and title: about 470-510 words when all three are on (video2's build reports the exact count)" });
    const chk = engine2Check(c, frame), most = chk.most;
    items.push({ name: "Objects on one line", used: most, limit: 8, unit: "", note: "palms both sides and the car, left to right (estimate of what engine 2 can set up)" });
    items.push({ name: "Engine 2 layout problems", used: chk.problems.length, limit: 0, unit: "",
      note: chk.problems.length ? chk.problems.slice(0, 4).join("; ") + (chk.problems.length > 4 ? ` (+${chk.problems.length - 4} more)` : "") : `objects left to right, ${GAP} px apart, no sun or road edge inside a palm` });
    items.push({ name: "Clocks per pixel", used: 2, limit: 2, unit: "", note: "640 wide at 50 MHz allows 2" });
    items.push({ name: "Engines", used: c.palms || c.car ? 3 : 2, limit: 3, unit: "", note: "0 sync, 1 scene, 2 palms + car" });
    const sunRecs = c.records.filter((r) => r.kind === "sun").length;
    const host = (c.stripeSpeed ? 2 * sunRecs : 0) + (c.palms && c.palms.speed ? 2 * nPalms : 0);
    items.push({ name: "Host writes per frame", used: host, limit: 560, unit: "words",
      note: "moving stripes and moving palms are rewritten in the vertical blank; 560 at 6.25 MHz SPI (about 90 at 1 MHz)" });
    return items.map((it) => ({ ...it, over: it.used > it.limit }));
  }

  // frames after which the animation repeats exactly
  function loopFrames(c) {
    const gcd = (a, b) => (b ? gcd(b, a % b) : a);
    const lcm = (a, b) => (a / gcd(a, b)) * b;
    let n = c.period / gcd(c.period, FRAME_TIME % c.period);
    if (c.stripeSpeed && c.sun && c.sun.count) n = 0;    // moving stripes: no exact repeat promised
    if (n && c.palms && c.palms.speed) {
      const sp = Math.round(c.palms.spacing * 4096), v = Math.round(c.palms.speed * 4096);
      n = lcm(n, sp / gcd(sp, v));
    }
    return n;
  }

  const api = { W, H, PALETTE, EXTRAS, SPEEDS, GAP, dashOk, dashLegal, engine2Check, legalPalms, legalCar, levelsOf, hexOf, wireOf, rgbOfWire, nearest, pyRound, compile, render, budget, loopFrames, chipDesign, palmPlacements };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SCENE = api;
})(typeof window !== "undefined" ? window : globalThis);
