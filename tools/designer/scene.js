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
  const PALETTE = [];
  for (let b = 0; b < 4; b++) for (let r = 0; r < 4; r++) for (let g = 0; g < 4; g++) PALETTE.push(hexOf([r, g, b]));

  // ----- which fields the chip draws now -----
  // path under "scene" -> what it is; chipDesign() removes these for the exact run.
  const EXTRAS = {
    "sun.stripes.speed": "moving sun stripes",
    "road.on": "road switched off",
    "road.vanish": "road vanishing point off the centre",
    "road.surface": "road surface colour (the chip uses the sky colour)",
    "road.edge": "road edge colour (the chip uses the grid colour)",
    "road.dash": "dashed centre line",
    "grid.verticals": "converging grid lines (squares)",
    "palms": "palm row",
    "car": "car",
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
      const same = (p === "road.on" && v === true) || (p === "road.vanish" && v === 320) || (p === "sun.stripes.speed" && v === 0);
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
    if (!keys(e, "scene", s, ["horizon", "sky", "ground", "sun", "road", "grid", "palms", "car"])) return { errors: e, scene: null };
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
    // road
    const road = s.road || {};
    keys(e, "scene.road", road, ["width", "on", "vanish", "surface", "edge", "dash"]);
    const roadW = num(e, "scene.road.width", road.width, 0, 640, { int: true, def: 360 });
    c.road = {
      width: roadW,
      on: road.on !== false,
      vanish: num(e, "scene.road.vanish", road.vanish, 0, 638, { int: true, even: true, def: 320 }),
      surface: road.surface === undefined ? c.sky : wireOf(colour("scene.road.surface", road.surface)),
      edge: road.edge === undefined ? c.grid : wireOf(colour("scene.road.edge", road.edge)),
    };
    if (road.dash !== undefined && keys(e, "scene.road.dash", road.dash, ["colour", "width", "per_square", "length", "gap"])) {
      const d = road.dash;
      c.road.dash = {
        colour: wireOf(colour("scene.road.dash.colour", d.colour, "#FFFF55")),
        width: num(e, "scene.road.dash.width", d.width, 2, 16, { int: true, even: true, def: 4 }),
        per: num(e, "scene.road.dash.per_square", d.per_square, 1, 8, { int: true, def: 2 }),
        length: num(e, "scene.road.dash.length", d.length, 1, 8, { int: true, def: 1 }),
        gap: num(e, "scene.road.dash.gap", d.gap, 0, 8, { int: true, def: 1 }),
      };
      if (![1, 2, 4, 8].includes(c.road.dash.per)) err(e, "scene.road.dash.per_square", "1, 2, 4 or 8 (bits of the depth counter)");
    }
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
      const hw = roadW / 2 * n / N;
      const w = Math.max(0, pyRound((2 * hw - 7) / 2));
      const centre = c.road.vanish + (320 - c.road.vanish) * n / N;
      const left = pyRound(centre - (2 * w + 7) / 2);
      const L = Math.max(0, Math.floor((left - 3) / 2));
      c.records.push({ kind: "ground", depth, L, W: w, n, centre });
    }
    // palm row (sketch only): one bitmap reused at smaller cell sizes
    if (s.palms !== undefined && keys(e, "scene.palms", s.palms, ["rows", "anchor", "count", "x", "cell", "spacing", "speed"])) {
      const p = s.palms;
      const sp = sprite(e, "scene.palms.rows", p.rows, 32, ".#");
      c.palms = {
        ...sp,
        anchor: num(e, "scene.palms.anchor", p.anchor, 0, 31, { int: true, def: Math.floor(sp.w / 2) }),
        count: num(e, "scene.palms.count", p.count, 0, 6, { int: true, def: 3 }),
        x: num(e, "scene.palms.x", p.x, 0, 318, { int: true, even: true, def: 60 }),
        cell: num(e, "scene.palms.cell", p.cell, 1, 16, { int: true, def: 10 }),
        spacing: num(e, "scene.palms.spacing", p.spacing, 0.25, 8, { def: 1 }),
        speed: num(e, "scene.palms.speed", p.speed, 0, 0.25, { def: 0 }),
      };
    }
    if (s.car !== undefined && keys(e, "scene.car", s.car, ["rows", "cell", "bottom", "light"])) {
      const k = s.car;
      c.car = {
        ...sprite(e, "scene.car.rows", k.rows, 32, ".#o"),
        cell: num(e, "scene.car.cell", k.cell, 2, 8, { int: true, def: 5 }),
        bottom: num(e, "scene.car.bottom", k.bottom, h, H - 1, { int: true, def: 470 }),
        light: wireOf(colour("scene.car.light", k.light, "#FF0055")),
      };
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
    const zmax = 1 + (p.count - 1) * p.spacing;
    for (let i = 0; i <= p.count; i++) {
      const z = 1 + i * p.spacing - phase;
      if (z > zmax + 1e-9 || z <= 0.2) continue;
      const cell = pyRound(p.cell / z);
      if (cell < 1) continue;
      const base = c.horizon - 1 + pyRound(N / z);
      const xb = 2 * Math.floor((c.road.vanish + (p.x - c.road.vanish) / z) / 2);
      out.push({ i, z, cell, base, x0: xb - p.anchor * cell, top: base - p.rows.length * cell + 1 });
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
      const on = mod(rec.depth + t, c.period) < c.period / 16;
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
      if (c.road.on) {
        const x0 = 3 + 2 * rec.L, wd = 2 * rec.W;
        put(row, x0, x0 + 2, c.road.edge & 0x77);
        put(row, x0 + 2, x0 + wd + 5, c.road.surface & 0x77);
        put(row, x0 + wd + 5, x0 + wd + 7, c.road.edge & 0x77);
        const d = c.road.dash;
        if (d) {
          const pd = c.period / d.per;
          if (mod(rec.depth + t, pd) < pd * d.length / (d.length + d.gap)) {
            const xs = 2 * Math.floor((rec.centre - d.width / 2) / 2);
            put(row, Math.max(xs, x0 + 2), Math.min(xs + d.width, x0 + wd + 5), d.colour & 0x77);
          }
        }
      }
    }
    // palms: black, mirrored about the screen centre, below the horizon line - 1 only
    if (c.palms) {
      for (const pl of palmPlacements(c, frame)) {
        c.palms.rows.forEach((r, ri) => {
          for (let yy = 0; yy < pl.cell; yy++) {
            const y = pl.top + ri * pl.cell + yy;
            if (y < 0 || y >= H) continue;
            r.forEach((b, j) => {
              if (!b) return;
              for (let xx = 0; xx < pl.cell; xx++) {
                const x = pl.x0 + j * pl.cell + xx;
                if (x >= 0 && x < W) { out[y * W + x] = 0; out[y * W + (W - 1 - x)] = 0; }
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

  // ----- budget -----
  function budget(c, frame = 0) {
    const items = [];
    const stream = c.records.reduce((a, r) => a + (r.kind === "sky" ? 1 : 2), 0) + 2;
    const palmWords = c.palms ? c.palms.rows.length * Math.ceil(c.palms.w / 16) : 0;
    const carLight = !!(c.car && c.car.rows.some((r) => r.includes(2)));
    const carWords = c.car ? c.car.rows.length * Math.ceil(c.car.w * (carLight ? 2 : 1) / 16) : 0;
    const nPalms = c.palms ? (c.palms.speed ? c.palms.count + 1 : c.palms.count) : 0;
    const place = 2 * nPalms + (c.car ? 2 : 0);
    items.push({ name: "Packet RAM", used: stream + palmWords + carWords + place, limit: RAM_WORDS, unit: "words",
      note: `line records ${stream} (sky 1, sun and ground 2 a line) · palm bitmap ${palmWords} (drawn at every size) · car ${carWords}`
        + `${carLight ? " (2 bits a cell for the light bar)" : ""} · placements ${place} (2 a palm, mirror free)` });
    items.push({ name: "Engine 0 program", used: 64, limit: 512, unit: "words", note: "sync" });
    const e1extra = !!(c.road.dash || c.verticals || c.road.surface !== c.sky || c.road.edge !== c.grid);
    items.push({ name: "Engine 1 program", used: e1extra ? 90 : 58, limit: 512, unit: "words",
      note: e1extra ? "58 today (scene.py) + dash / verticals / road colours: estimate" : "sky, sun, ground, grid, road (58 = scene.py today)" });
    items.push({ name: "Engine 2 program", used: c.palms || c.car ? 120 : 0, limit: 512, unit: "words", note: "palms and car: estimate" });
    let most = 0;
    if (c.palms || c.car) {
      const pls = palmPlacements(c, frame);
      const ctop = c.car ? c.car.bottom - c.car.rows.length * c.car.cell + 1 : Infinity;
      for (let y = 0; y < H; y++) {
        let n = 0;
        for (const p of pls) if (y >= p.top && y <= p.base) n += 2;
        if (c.car && y >= ctop && y <= c.car.bottom) n += 1;
        most = Math.max(most, n);
      }
    }
    items.push({ name: "Objects on one line", used: most, limit: 8, unit: "", note: "engine 2 sets each up in the 320-clock line blank, about 40 clocks each (estimate)" });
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

  const api = { W, H, PALETTE, EXTRAS, SPEEDS, levelsOf, hexOf, wireOf, rgbOfWire, nearest, pyRound, compile, render, budget, loopFrames, chipDesign, palmPlacements };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SCENE = api;
})(typeof window !== "undefined" ? window : globalThis);
