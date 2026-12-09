// Chronium video designer: the "scene" layout of a design file (see
// docs/designer.md and the design-file contract in sw/pemu/video.py), the
// fast sketch renderer, the checks and the budget. Runs in the browser and
// in node (tools/designer/test_designer.js).
//
// A frame is 640 x 480 wire values, as sw/pemu/video.py hashes them: bits
// 0-2 = R1 G1 B1, bits 4-6 = R0 G0 B0 (the TinyVGA PMOD on uio).
(function (root) {
  "use strict";

  const W = 640, H = 480;
  const BAYER4 = [0, 2, 1, 3];          // as vga.py BAYER4: ordered dither over 4 lines
  const LEVEL_HEX = ["00", "55", "AA", "FF"];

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
    const lv = [0, 2, 4].map((i) => Math.min(3, Math.round(parseInt(t.slice(i, i + 2), 16) / 85)));
    return hexOf(lv);
  }
  const PALETTE = [];
  for (let b = 0; b < 4; b++) for (let r = 0; r < 4; r++) for (let g = 0; g < 4; g++) PALETTE.push(hexOf([r, g, b]));

  // ----- gradients (vga.gradient, generalised to a line range) -----
  // stops: [[pos, levels]], pos in the same units as `at`; one colour per
  // line y with Bayer index y % 4. Same arithmetic order as the Python.
  function gradientAt(stops, pos, y, dither) {
    let k = 0;
    for (let i = 0; i < stops.length; i++) if (stops[i][0] <= pos) k = i;
    const [y0, c0] = stops[k], [y1, c1] = stops[Math.min(k + 1, stops.length - 1)];
    const f = y1 === y0 ? 0 : (pos - y0) / (y1 - y0);
    const t = dither === "ordered" ? (BAYER4[((y % 4) + 4) % 4] + 0.5) / 4 : 0.5;
    return c0.map((a, i) => Math.min(3, Math.trunc(a + (c1[i] - a) * f + t)));
  }

  // ----- the default values and the checks -----
  const ROWS_MAX = (top, cell) => Math.floor((H - top) / cell);

  function err(list, path, msg) { list.push(`${path}: ${msg}`); }
  function colour(list, path, v, pal) {
    if (pal && typeof v === "string" && Object.prototype.hasOwnProperty.call(pal, v)) v = pal[v];
    const lv = levelsOf(v);
    if (!lv) { err(list, path, `${JSON.stringify(v)} is not one of the 64 colours (nearest ${nearest(v)})`); return [0, 0, 0]; }
    return lv;
  }
  function num(list, path, v, lo, hi, step) {
    if (typeof v !== "number" || !isFinite(v)) { err(list, path, "must be a number"); return lo; }
    if (v < lo || v > hi) err(list, path, `${v} is outside ${lo}..${hi}`);
    if (step && Math.abs(v / step - Math.round(v / step)) > 1e-9) err(list, path, `${v} must be a multiple of ${step}`);
    return v;
  }
  function keys(list, path, obj, allowed) {
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) { err(list, path, "must be an object"); return false; }
    for (const k of Object.keys(obj)) if (!allowed.includes(k)) err(list, path, `unknown field "${k}"`);
    return true;
  }
  function stopsCheck(list, path, stops, lo, hi, pal, frac) {
    if (!Array.isArray(stops) || stops.length < 1) { err(list, path, "needs at least one stop"); return [[lo, [0, 0, 0]]]; }
    const out = stops.map((s, i) => {
      if (!Array.isArray(s) || s.length !== 2) { err(list, `${path}[${i}]`, "a stop is [position, colour]"); return [lo, [0, 0, 0]]; }
      if (!frac && !Number.isInteger(s[0])) err(list, `${path}[${i}]`, "position must be a whole line");
      return [num(list, `${path}[${i}]`, s[0], lo, hi), colour(list, `${path}[${i}]`, s[1], pal)];
    }).sort((a, b) => a[0] - b[0]);
    if (out[0][0] !== lo || out[out.length - 1][0] !== hi) err(list, path, `stops must include ${lo} and ${hi}`);
    return out;
  }

  // Check a design; return {errors, scene} where scene has colours as levels
  // and every number in range (used by the renderer and the budget).
  function compile(design) {
    const e = [];
    if (!design || design.chronium_video !== 1) err(e, "chronium_video", "a design starts with \"chronium_video\": 1");
    keys(e, "design", design, ["chronium_video", "title", "palette", "scene", "frames", "check"]);
    const pal = design && design.palette;
    if (pal !== undefined) {
      keys(e, "palette", pal, Object.keys(pal || {}));
      for (const [k, v] of Object.entries(pal || {})) if (!levelsOf(v)) err(e, `palette.${k}`, `${v} is not one of the 64 colours`);
    }
    if (design && design.frames !== undefined) num(e, "frames", design.frames, 1, 600, 1);
    const s = design && design.scene;
    if (!keys(e, "scene", s, ["horizon", "sky", "ground", "sun", "grid", "silhouettes"])) return { errors: e, scene: null };
    const c = {};
    c.horizon = num(e, "scene.horizon", s.horizon, 40, 460, 1);
    const hz = c.horizon;
    for (const part of ["sky", "ground"]) {
      const g = s[part];
      const allowed = part === "sky" ? ["stops", "dither", "pattern"] : ["stops", "dither"];
      if (!keys(e, `scene.${part}`, g, allowed)) { c[part] = { stops: [[0, [0, 0, 0]]], dither: "none" }; continue; }
      const [lo, hi] = part === "sky" ? [0, hz - 1] : [hz, H - 1];
      c[part] = { stops: stopsCheck(e, `scene.${part}.stops`, g.stops, lo, hi, pal), dither: g.dither || "ordered" };
      if (!["ordered", "none"].includes(c[part].dither)) err(e, `scene.${part}.dither`, "\"ordered\" or \"none\"");
    }
    const sp = s.sky && s.sky.pattern;
    if (sp !== undefined && keys(e, "scene.sky.pattern", sp, ["size", "line", "fill", "width", "speed"])) {
      c.pattern = {
        size: num(e, "scene.sky.pattern.size", sp.size, 4, 128, 1),
        line: colour(e, "scene.sky.pattern.line", sp.line, pal),
        fill: sp.fill === undefined ? null : colour(e, "scene.sky.pattern.fill", sp.fill, pal),
        width: num(e, "scene.sky.pattern.width", sp.width, 1, 16, 1),
        speed: num(e, "scene.sky.pattern.speed", sp.speed || 0, -8, 8, 0.125),
      };
      if (c.pattern.width >= c.pattern.size) err(e, "scene.sky.pattern.width", "must be smaller than the square size");
    }
    const sun = s.sun;
    if (keys(e, "scene.sun", sun, ["centre", "radius", "stops", "stripes"])) {
      const ctr = Array.isArray(sun.centre) && sun.centre.length === 2 ? sun.centre : (err(e, "scene.sun.centre", "[x, y]"), [320, 200]);
      c.sun = {
        x: num(e, "scene.sun.centre[0]", ctr[0], 0, W - 1, 2),
        y: num(e, "scene.sun.centre[1]", ctr[1], 0, H - 1, 1),
        r: num(e, "scene.sun.radius", sun.radius, 4, 127, 1),
        stops: stopsCheck(e, "scene.sun.stops", sun.stops, 0, 1, pal, true),
      };
      const st = sun.stripes;
      if (keys(e, "scene.sun.stripes", st, ["from", "count", "gap", "speed"])) {
        const gap = Array.isArray(st.gap) && st.gap.length === 2 ? st.gap : (err(e, "scene.sun.stripes.gap", "[first, last] lines"), [1, 1]);
        c.stripes = {
          from: num(e, "scene.sun.stripes.from", st.from, 0, 1),
          count: num(e, "scene.sun.stripes.count", st.count, 0, 20, 1),
          gap: [num(e, "scene.sun.stripes.gap[0]", gap[0], 0, 40, 1), num(e, "scene.sun.stripes.gap[1]", gap[1], 0, 40, 1)],
          speed: num(e, "scene.sun.stripes.speed", st.speed || 0, 0, 8, 0.125),
        };
      }
    }
    const g = s.grid;
    if (keys(e, "scene.grid", g, ["colour", "depth", "speed", "haze", "haze_colour"])) {
      c.grid = {
        colour: colour(e, "scene.grid.colour", g.colour, pal),
        depth: num(e, "scene.grid.depth", g.depth, 256, 65535, 1),
        speed: num(e, "scene.grid.speed", g.speed, 0, 255, 1),
        haze: num(e, "scene.grid.haze", g.haze, 0, 60, 1),
        haze_colour: colour(e, "scene.grid.haze_colour", g.haze_colour, pal),
      };
    }
    const si = s.silhouettes;
    if (si !== undefined && keys(e, "scene.silhouettes", si, ["top", "cell", "rows"])) {
      const top = num(e, "scene.silhouettes.top", si.top, 0, H - 1, 1);
      const cell = num(e, "scene.silhouettes.cell", si.cell, 5, 5, 1);
      const rows = Array.isArray(si.rows) ? si.rows : (err(e, "scene.silhouettes.rows", "a list of 64-character strings"), []);
      if (rows.length > ROWS_MAX(top, cell)) err(e, "scene.silhouettes.rows", `${rows.length} rows do not fit below line ${top} (at most ${ROWS_MAX(top, cell)})`);
      rows.forEach((r, i) => { if (typeof r !== "string" || r.length !== 64) err(e, `scene.silhouettes.rows[${i}]`, "must be 64 characters"); });
      c.sil = { top, cell, rows: rows.map((r) => Array.from(String(r)).map((ch) => (ch === "#" ? 1 : 0))) };
    }
    return { errors: e, scene: e.length ? null : c };
  }

  // ----- per-line geometry -----
  function sunLine(c, L, frame) {
    // half width h and colour of sun line L, or null outside the disc
    const sun = c.sun; if (!sun) return null;
    const top = sun.y - sun.r, bot = sun.y + sun.r;
    if (L < top || L > bot || L >= c.horizon) return null;
    const dy = L - sun.y, q = sun.r * sun.r - dy * dy;
    let h = Math.floor(Math.sqrt(q));
    if ((h + 1) * (h + 1) <= q) h++; else if (h * h > q) h--;
    if (h <= 0) return null;
    if (c.stripes && inStripe(c, L, frame)) return { h: 0 };
    return { h, colour: gradientAt(sun.stops, (L - top) / (2 * sun.r), L, "ordered") };
  }
  function inStripe(c, L, frame) {
    // gaps start at fraction `from` of the disc height; gap i is gap[0] ..
    // gap[1] lines high (linear in i); they move down `speed` lines a frame
    // and wrap inside the striped band
    const st = c.stripes, sun = c.sun;
    if (!st.count) return false;
    const top = sun.y - sun.r, bot = sun.y + sun.r;
    const s0 = top + Math.floor(st.from * 2 * sun.r);
    const band = bot - s0 + 1;
    if (L < s0 || band <= 0) return false;
    const period = band / st.count;
    const off = Math.floor(frame * st.speed);
    const pos = (((L - s0 - off) % band) + band) % band;      // position in the band before the move
    const i = Math.floor(pos / period);
    const hgt = st.count > 1 ? st.gap[0] + Math.round(((st.gap[1] - st.gap[0]) * ((L - s0) / band))) : st.gap[0];
    return pos - Math.floor(i * period) < hgt && i < st.count;
  }
  function depthOf(c, L) { return Math.floor(c.grid.depth / (L - c.horizon + 1)); }
  function gridLine(c, L, frame) {
    // a horizontal grid line where depth + phase crosses a multiple of 256
    // between the line above and this one
    const g = c.grid; if (!g) return false;
    const n = L - c.horizon + 1;
    if (n <= g.haze || n < 2) return false;
    const p = frame * g.speed;
    return Math.floor((depthOf(c, L - 1) + p) / 256) !== Math.floor((depthOf(c, L) + p) / 256);
  }

  // ----- the sketch: one frame -----
  function render(c, frame, out) {
    out = out || new Uint8Array(W * H);
    const sil = c.sil;
    for (let L = 0; L < H; L++) {
      const row = L * W;
      if (L < c.horizon) {
        const sky = wireOf(gradientAt(c.sky.stops, L, L, c.sky.dither));
        out.fill(sky, row, row + W);
        const pt = c.pattern;
        if (pt) {
          const fill = pt.fill ? wireOf(pt.fill) : sky, line = wireOf(pt.line);
          const shift = Math.floor(frame * pt.speed);
          const yy = ((((L + shift) % pt.size) + pt.size) % pt.size);
          const edgeY = yy < pt.width;
          for (let x = 0; x < W; x++) {
            const xx = x % pt.size;
            out[row + x] = edgeY || xx < pt.width ? line : fill;
          }
        }
        const s = sunLine(c, L, frame);
        if (s && s.h) {
          const v = wireOf(s.colour);
          out.fill(v, row + Math.max(0, c.sun.x - s.h), row + Math.min(W, c.sun.x + s.h));
        }
      } else {
        const n = L - c.horizon + 1;
        let v = wireOf(gradientAt(c.ground.stops, L, L, c.ground.dither));
        if (c.grid && n <= c.grid.haze) v = wireOf(c.grid.haze_colour);
        else if (gridLine(c, L, frame)) v = wireOf(c.grid.colour);
        out.fill(v, row, row + W);
      }
      if (sil && L >= sil.top) {
        const r = sil.rows[Math.floor((L - sil.top) / sil.cell)];
        if (r) for (let x = 0; x < W; x++) {
          const col = Math.floor(x / sil.cell);
          if (r[col < 64 ? col : 127 - col]) out[row + x] = 0;
        }
      }
    }
    return out;
  }

  // ----- budget: estimates until video2's build command reports -----
  function budget(c) {
    const items = [];
    let sunLines = 0, inkTop = -1, inkBot = -1;
    if (c.sun) for (let L = Math.max(0, c.sun.y - c.sun.r); L <= Math.min(c.horizon - 1, c.sun.y + c.sun.r); L++) sunLines++;
    if (c.sil) c.sil.rows.forEach((r, i) => { if (r.some((b) => b)) { if (inkTop < 0) inkTop = i; inkBot = i; } });
    const silRows = inkTop < 0 ? 0 : inkBot - inkTop + 1;
    const table = H / 2, sunW = Math.ceil(sunLines * 3 / 2), groundW = Math.ceil((H - c.horizon) / 2), silW = 4 * silRows;
    items.push({ name: "Packet RAM", used: table + sunW + groundW + silW, limit: 1024, unit: "words",
      note: `line colours ${table}, sun ${sunW} (${sunLines} lines x 3 bytes), grid depth ${groundW}, silhouettes ${silW} (${silRows} rows x 4)` });
    items.push({ name: "Engine 0 program", used: 64, limit: 512, unit: "words", note: "sync + line colours" });
    items.push({ name: "Engine 1 program", used: 140, limit: 512, unit: "words", note: "sun, sky squares and grid" });
    items.push({ name: "Engine 2 program", used: c.sil ? 100 : 0, limit: 512, unit: "words", note: "silhouettes" });
    items.push({ name: "Clocks per pixel", used: 2, limit: 2, unit: "", note: "640 wide at 50 MHz allows 2" });
    items.push({ name: "Engines", used: c.sil ? 3 : 2, limit: 3, unit: "", note: "0 sync, 1 sun + grid, 2 silhouettes" });
    const hostW = c.stripes && c.stripes.speed ? Math.ceil(sunLines / 2) : 0;
    items.push({ name: "Host writes per frame", used: hostW, limit: 560, unit: "words",
      note: "moving sun stripes are rewritten in vertical blank; 560 at 6.25 MHz SPI (about 90 at 1 MHz)" });
    if (c.pattern) {
      const p = c.pattern;
      items.push({ name: "Square size", used: p.size, limit: 128, unit: "px", note: "" });
    }
    return items.map((it) => ({ ...it, over: it.used > it.limit, estimate: true }));
  }

  // loop length in frames (grid and stripes both back where they started)
  function loopFrames(c) {
    const gcd = (a, b) => (b ? gcd(b, a % b) : a);
    const lcm = (a, b) => (a && b ? (a / gcd(a, b)) * b : a || b);
    let n = 1;
    if (c.grid && c.grid.speed) n = lcm(n, 256 / gcd(256, c.grid.speed));
    if (c.stripes && c.stripes.speed && c.sun) {
      const band = c.sun.y + c.sun.r - (c.sun.y - c.sun.r + Math.floor(c.stripes.from * 2 * c.sun.r)) + 1;
      const s8 = Math.round(c.stripes.speed * 8);
      n = lcm(n, (band * 8) / gcd(band * 8, s8));
    }
    if (c.pattern && c.pattern.speed) {
      const s8 = Math.round(Math.abs(c.pattern.speed) * 8);
      n = lcm(n, (c.pattern.size * 8) / gcd(c.pattern.size * 8, s8));
    }
    return n;
  }

  const api = { W, H, PALETTE, levelsOf, hexOf, wireOf, rgbOfWire, nearest, compile, render, budget, loopFrames, gradientAt };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SCENE = api;
})(typeof window !== "undefined" ? window : globalThis);
