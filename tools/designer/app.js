// Chronium video designer: the page. The design is one JSON object (the
// design-file format of sw/pemu/video.py, layout "scene"); every control
// edits it, scene.js checks it, draws the sketch and counts the budget. The
// exact run sends the part the chip draws today (SCENE.chipDesign) to
// serve.py (/api/build) and runs the writes on the chip model in worker.js.
/* global SCENE, PRESETS */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const S = SCENE;
  const STORE = "chronium-designer-v3";
  const DEFAULT_URL = "designs/chronium-sunset-drive.json";

  let design = null, compiled = null, defaultDesign = null;
  const undo = [], redo = [];
  let frame = 0, playing = true, lastExact = null, slot = null, selStop = null;
  const remembered = {};          // parts switched off, to bring back when switched on

  const clone = (o) => JSON.parse(JSON.stringify(o));
  const status = (msg, bad) => { const el = $("status"); el.textContent = msg; el.className = "status" + (bad ? " bad" : ""); };
  const resolve = (v) => (design.palette && typeof v === "string" && design.palette[v]) || v;

  // ----- editing -----
  function edit(fn) {
    const before = JSON.stringify(design);
    const next = clone(design);
    fn(next);
    if (JSON.stringify(next) === before) return;
    undo.push(before); if (undo.length > 200) undo.shift(); redo.length = 0;
    setDesign(next);
  }
  function setDesign(d) {
    design = d;
    const c = S.compile(design);
    $("errors").textContent = c.errors.join("\n");
    if (c.scene) compiled = c.scene;
    try { localStorage.setItem(STORE, JSON.stringify(design)); } catch (e) { /* private mode */ }
    syncControls();
    drawStatic();
  }
  const sc = () => design.scene;

  // ----- colour slots -----
  const SLOTS = {
    sky: ["sky", (d) => d.scene.sky && d.scene.sky.colour, (d, v) => { d.scene.sky = d.scene.sky || {}; d.scene.sky.colour = v; }],
    ground: ["ground", (d) => d.scene.ground && d.scene.ground.colour, (d, v) => { d.scene.ground = d.scene.ground || {}; d.scene.ground.colour = v; }],
    grid: ["grid lines", (d) => d.scene.grid.colour, (d, v) => { d.scene.grid.colour = v; }],
    "road.dash": ["centre line", (d) => {
      const r = d.scene.road || {};
      if (r.dash === false) return null;
      if (r.dash && r.dash.colour) return r.dash.colour;
      return compiled ? S.hexOf(S.rgbOfWire(compiled.road.dashWire).map((v) => v / 85)) : null;   // the chip's default
    }, (d, v) => { if (d.scene.road.dash !== false) d.scene.road.dash = { colour: v }; }],
    "car.light": ["car light", (d) => d.scene.car && d.scene.car.light, (d, v) => { if (d.scene.car) d.scene.car.light = v; }],
    "sun.stop": ["sun stop", (d) => { const st = d.scene.sun.stops[selStop]; return st && st[1]; }, (d, v) => { const st = d.scene.sun.stops[selStop]; if (st) st[1] = v; }],
  };
  function selectSlot(id) {
    slot = id;
    document.querySelectorAll(".slot").forEach((b) => b.classList.toggle("sel", b.dataset.slot === id));
    const s = SLOTS[id];
    $("slot-name").textContent = s ? s[0] + (id === "sun.stop" && sc().sun.stops[selStop] ? ` at ${Math.round(sc().sun.stops[selStop][0] * 100)} %` : "") : "(click a colour box)";
    drawPalette();
  }
  function drawPalette() {
    const cur = slot && SLOTS[slot] ? resolve(SLOTS[slot][1](design)) : null;
    const el = $("palette");
    if (!el.children.length) {
      for (const hex of S.PALETTE) {
        const b = document.createElement("button");
        b.className = "sw"; b.style.background = hex; b.title = hex; b.dataset.hex = hex;
        b.onclick = () => {
          if (!slot) { status("Click a colour box (the sky, a sun stop, the grid…) first, then a colour."); return; }
          edit((d) => SLOTS[slot][2](d, hex));
          selectSlot(slot);
        };
        el.appendChild(b);
      }
    }
    for (const b of el.children) {
      b.classList.toggle("on", b.dataset.hex === cur);
      const bad = slot === "road.dash" && compiled && !S.dashOk(b.dataset.hex, compiled.sky);
      b.disabled = bad;
      b.title = bad ? `${b.dataset.hex}: not for the centre line (${S.dashLegal(compiled.sky)})` : b.dataset.hex;
    }
  }

  // ----- the sun's gradient bar -----
  const RULER_H = 240;
  function drawRuler() {
    const box = $("ruler-sun");
    let cv = box.querySelector("canvas");
    if (!cv) { cv = document.createElement("canvas"); cv.width = 48; cv.height = RULER_H; box.appendChild(cv); cv.ondblclick = addStop; }
    const g = cv.getContext("2d");
    const stops = sc().sun.stops.map(([p, c]) => [p, S.levelsOf(resolve(c)) || [0, 0, 0]]).sort((a, b) => a[0] - b[0]);
    for (let y = 0; y < RULER_H; y++) {
      const f = (y + 0.5) / RULER_H;
      let k = 0; stops.forEach(([q], i) => { if (q <= f) k = i; });
      const [f0, c0] = stops[k], [f1, c1] = stops[Math.min(k + 1, stops.length - 1)];
      const u = f1 === f0 ? 0 : Math.min(1, Math.max(0, (f - f0) / (f1 - f0)));
      const t = ([0, 2, 1, 3][y % 4] + 0.5) / 4;
      g.fillStyle = S.hexOf(c0.map((a, i) => Math.min(3, Math.trunc(a + (c1[i] - a) * u + t))));
      g.fillRect(0, y, 48, 1);
    }
    box.querySelectorAll(".stop").forEach((e) => e.remove());
    sc().sun.stops.forEach(([p, c], i) => {
      const el = document.createElement("div");
      el.className = "stop" + (selStop === i ? " sel" : "");
      el.style.top = p * (RULER_H - 1) + "px";
      el.style.background = resolve(c);
      el.textContent = Math.round(p * 100) + "%";
      el.title = `${resolve(c)} at ${Math.round(p * 100)} % (drag to move)`;
      el.onpointerdown = (ev) => startStopDrag(i, ev);
      box.appendChild(el);
    });
  }
  const posFromEvent = (ev) => Math.round(Math.max(0, Math.min(1, (ev.clientY - $("ruler-sun").getBoundingClientRect().top) / (RULER_H - 1))) * 100) / 100;
  function startStopDrag(i, ev) {
    ev.preventDefault();
    selStop = i; selectSlot("sun.stop"); drawRuler();
    const before = JSON.stringify(design);
    const move = (e) => { design.scene.sun.stops[i][0] = posFromEvent(e); setDesign(design); };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      const st = design.scene.sun.stops, moved = st[i];
      st.sort((a, b) => a[0] - b[0]); selStop = st.indexOf(moved);
      if (JSON.stringify(design) !== before) { undo.push(before); redo.length = 0; }
      setDesign(design); selectSlot("sun.stop");
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  }
  function addStop(ev) {
    const p = posFromEvent(ev);
    if (sc().sun.stops.some((s) => s[0] === p)) return;
    const near = sc().sun.stops.reduce((a, s) => (Math.abs(s[0] - p) < Math.abs(a[0] - p) ? s : a));
    edit((d) => { const a = d.scene.sun.stops; a.push([p, resolve(near[1])]); a.sort((x, y) => x[0] - y[0]); selStop = a.findIndex((s) => s[0] === p); });
    selectSlot("sun.stop");
  }
  function deleteStop() {
    if (selStop === null || sc().sun.stops.length <= 1) { status("Select a sun stop first (one must stay)."); return; }
    edit((d) => d.scene.sun.stops.splice(selStop, 1));
    selStop = null; selectSlot(null);
  }

  // ----- sliders: id -> [get, set] on the scene -----
  const SLIDERS = {
    horizon: [(s) => s.horizon, (s, v) => { s.horizon = v; }],
    "sun-r": [(s) => s.sun.radius, (s, v) => { s.sun.radius = v; }],
    "sun-x": [(s) => s.sun.centre[0], (s, v) => { s.sun.centre[0] = v; }],
    "sun-y": [(s) => s.sun.centre[1], (s, v) => { s.sun.centre[1] = v; }],
    "st-count": [(s) => s.sun.stripes.count, (s, v) => { s.sun.stripes.count = v; }],
    "st-from": [(s) => s.sun.stripes.from, (s, v) => { s.sun.stripes.from = v; }],
    "st-gap0": [(s) => s.sun.stripes.gap[0], (s, v) => { s.sun.stripes.gap[0] = v; }],
    "st-gap1": [(s) => s.sun.stripes.gap[1], (s, v) => { s.sun.stripes.gap[1] = v; }],
    "st-speed": [(s) => s.sun.stripes.speed || 0, (s, v) => { if (v) s.sun.stripes.speed = v; else delete s.sun.stripes.speed; }],
    "grid-lines": [(s) => s.grid.lines, (s, v) => { s.grid.lines = v; }],
    "grid-haze": [(s) => s.grid.haze, (s, v) => { s.grid.haze = v; }],
    "vert-spacing": [(s) => s.grid.verticals && s.grid.verticals.spacing, (s, v) => { if (s.grid.verticals) s.grid.verticals.spacing = v; }],
    "road-width": [(s) => s.road.width, (s, v) => { s.road.width = v; }],
    "road-vanish": [(s) => (s.road.vanish === undefined ? 320 : s.road.vanish), (s, v) => { if (v === 320) delete s.road.vanish; else s.road.vanish = v; }],
    "palm-count": [(s) => s.palms && s.palms.count, (s, v) => { if (s.palms) s.palms.count = v; }],
    "palm-x": [(s) => s.palms && s.palms.x, (s, v) => { if (s.palms) s.palms.x = v; }],
    "palm-aim": [(s) => s.palms && (s.palms.aim === undefined ? 320 : s.palms.aim), (s, v) => { if (s.palms) s.palms.aim = v; }],
    "palm-cell": [(s) => s.palms && s.palms.cell, (s, v) => { if (s.palms) s.palms.cell = v; }],
    "palm-spacing": [(s) => s.palms && s.palms.spacing, (s, v) => { if (s.palms) s.palms.spacing = v; }],
    "palm-speed": [(s) => s.palms && (s.palms.speed || 0), (s, v) => { if (s.palms) { if (v) s.palms.speed = v; else delete s.palms.speed; } }],
    "car-cell": [(s) => s.car && s.car.cell, (s, v) => { if (s.car) s.car.cell = v; }],
    "car-bottom": [(s) => s.car && s.car.bottom, (s, v) => { if (s.car) s.car.bottom = v; }],
  };
  function bindSliders() {
    for (const [id, [, set]] of Object.entries(SLIDERS)) {
      const el = $(id);
      let before = null;
      el.addEventListener("pointerdown", () => { before = JSON.stringify(design); });
      el.addEventListener("keydown", () => { before = before || JSON.stringify(design); });
      el.addEventListener("input", () => { set(design.scene, Number(el.value)); setDesign(design); });
      el.addEventListener("change", () => {
        if (before && before !== JSON.stringify(design)) { undo.push(before); redo.length = 0; }
        before = null;
      });
    }
  }
  const fmt = (id, v) => (id === "st-from" ? Math.round(v * 100) + "%" : typeof v === "number" ? +v.toFixed(3) : v);
  function syncControls() {
    const s = sc();
    for (const [id, [get]] of Object.entries(SLIDERS)) {
      const el = $(id); let v;
      try { v = get(s); } catch (e) { v = undefined; }
      if (v !== undefined && v !== null && document.activeElement !== el) el.value = v;
      const out = el.nextElementSibling;
      if (out && out.tagName === "OUTPUT") out.textContent = v === undefined || v === null ? "" : fmt(id, v);
    }
    $("grid-speed").value = s.grid.speed || "slow";
    $("vert-on").checked = !!s.grid.verticals;
    $("dash-on").checked = s.road.dash !== false;
    $("palms-on").checked = !!s.palms; $("palm-controls").classList.toggle("off", !s.palms);
    $("car-on").checked = !!s.car; $("car-controls").classList.toggle("off", !s.car);
    document.querySelectorAll(".slot").forEach((b) => {
      const v = SLOTS[b.dataset.slot][1](design);
      b.style.background = v ? resolve(v) : "transparent"; b.title = v ? resolve(v) : "";
      b.style.visibility = v ? "visible" : "hidden";
    });
    $("frames").value = design.frames || 64;
    $("frame").max = (design.frames || 64) - 1;
    drawPalette();
  }

  // ----- drawing -----
  const prevCtx = $("preview").getContext("2d");
  const img = prevCtx.createImageData(640, 480);
  const LUT = new Uint32Array(128);
  for (let c = 0; c < 128; c++) { const [r, g, b] = S.rgbOfWire(c); LUT[c] = (255 << 24) | (b << 16) | (g << 8) | r; }
  function paint(ctx, wires, imgData) {
    const u = new Uint32Array(imgData.data.buffer);
    for (let i = 0; i < wires.length; i++) u[i] = LUT[wires[i] & 0x7f];
    ctx.putImageData(imgData, 0, 0);
  }
  const sketchBuf = new Uint8Array(640 * 480);
  function drawPreview() {
    if (!compiled) return;
    S.render(compiled, frame, sketchBuf);
    paint(prevCtx, sketchBuf, img);
    $("frame").value = frame; $("frame-num").textContent = frame;
  }
  function drawBudget() {
    if (!compiled) return;
    const el = $("budget"); el.innerHTML = "";
    for (const it of S.budget(compiled, frame)) {
      const row = document.createElement("div");
      row.className = "meter" + (it.over ? " over" : "");
      const pct = it.limit ? Math.min(100, 100 * it.used / it.limit) : 0;
      row.innerHTML = `<span>${it.name}</span><div class="bar"><div style="width:${pct}%"></div></div>`
        + `<span class="num">${it.used} / ${it.limit} ${it.unit}</span>` + (it.note ? `<span class="note">${it.note}</span>` : "");
      el.appendChild(row);
    }
    const chk = S.engine2Check(compiled, frame);
    $("e2-warn").textContent = chk.problems.length ? "Engine 2 cannot draw this layout:\n" + chk.problems.slice(0, 6).join("\n") + (chk.problems.length > 6 ? `\n(+${chk.problems.length - 6} more)` : "") : "";
    const carP = chk.problems.filter((m) => m.includes("car covers"));
    $("car-warn").textContent = carP.length ? "Engine 2 cannot draw this car:\n" + carP.join("\n") : "";
    $("btn-car-legal").disabled = !carP.length;
    $("btn-legal").disabled = !chk.problems.some((m) => m.includes("palm")) || !compiled.palms;
    const loop = S.loopFrames(compiled);
    $("loop-note").textContent = loop ? `The animation repeats exactly every ${loop} frames (${(loop / 59.5).toFixed(1)} s at 59.5 frames a second).` : "Moving stripes: no exact repeat.";
  }
  function drawStatic() { drawRuler(); drawBudget(); drawPreview(); drawPainter(); }
  let budgetTick = 0;
  function tick() {
    if (playing && compiled) {
      frame = (frame + 1) % (design.frames || 64);
      drawPreview();
      if (++budgetTick % 15 === 0 && compiled.palms && compiled.palms.speed) drawBudget();
    }
    requestAnimationFrame(tick);
  }

  // ----- painter (palm or car bitmap) -----
  const pc = $("painter"), pctx = pc.getContext("2d");
  const CH = { palms: ".#", car: ".#o" };
  const which = () => $("sprite-sel").value;
  function spriteRows() { const o = sc()[which()]; return o ? o.rows : null; }
  function fillPresets() {
    const list = which() === "car" ? PRESETS.cars : PRESETS.palms;
    $("preset-sel").innerHTML = Object.keys(list).map((n) => `<option>${n}</option>`).join("");
    $("tool-light-l").style.display = which() === "car" ? "" : "none";
    if (which() !== "car" && document.querySelector("input[name=tool]:checked").value === "light") document.querySelector("input[name=tool][value=pen]").checked = true;
    $("painter-hint").textContent = which() === "car"
      ? "The left half of the car; the dim right half is its mirror. Light colour cells use the car's light colour (2 bits a cell in RAM)."
      : "One palm; every palm in the row is this bitmap at a smaller cell size, mirrored on the right. The red mark is the trunk's foot (its anchor): click a cell with Alt held to move it.";
  }
  let layout = null;
  function drawPainter() {
    const rows = spriteRows();
    const mirror = which() === "car";
    if (!rows) {
      pc.height = 60; pctx.fillStyle = "#3a3448"; pctx.fillRect(0, 0, 640, 60);
      pctx.fillStyle = "#ccc"; pctx.font = "13px system-ui";
      pctx.fillText(`Switch the ${which() === "car" ? "car" : "palm row"} on (right) to draw it.`, 12, 34); layout = null; return;
    }
    const w = rows[0].length, n = rows.length, cols = mirror ? 2 * w : w;
    const z = Math.max(4, Math.min(Math.floor(640 / cols), Math.floor(420 / n)));
    pc.height = n * z;
    layout = { z, w, n, mirror };
    const light = compiled && compiled.car ? S.rgbOfWire(compiled.car.light) : [255, 0, 85];
    pctx.fillStyle = "#3a3448"; pctx.fillRect(0, 0, 640, pc.height);
    for (let r = 0; r < n; r++) for (let c = 0; c < cols; c++) {
      const src = c < w ? c : 2 * w - 1 - c, ch = rows[r][src], dim = c >= w;
      if (ch === ".") continue;
      pctx.fillStyle = ch === "o" ? `rgba(${light[0]},${light[1]},${light[2]},${dim ? 0.5 : 1})` : dim ? "#1c1824" : "#000";
      pctx.fillRect(c * z, r * z, z, z);
    }
    pctx.strokeStyle = "rgba(255,255,255,0.07)"; pctx.beginPath();
    for (let c = 0; c <= cols; c++) { pctx.moveTo(c * z + 0.5, 0); pctx.lineTo(c * z + 0.5, n * z); }
    for (let r = 0; r <= n; r++) { pctx.moveTo(0, r * z + 0.5); pctx.lineTo(cols * z, r * z + 0.5); }
    pctx.stroke();
    if (mirror) { pctx.strokeStyle = "rgba(255,79,168,0.9)"; pctx.beginPath(); pctx.moveTo(w * z + 0.5, 0); pctx.lineTo(w * z + 0.5, n * z); pctx.stroke(); }
    if (which() === "palms") {
      const a = sc().palms.anchor === undefined ? Math.floor(w / 2) : sc().palms.anchor;
      pctx.fillStyle = "#ff4d4d"; pctx.fillRect(a * z + z / 4, n * z - 4, z / 2, 4);
    }
  }
  function bindPainter() {
    pc.addEventListener("contextmenu", (e) => e.preventDefault());
    pc.addEventListener("pointerdown", (ev) => {
      if (!layout) return;
      ev.preventDefault(); pc.setPointerCapture(ev.pointerId);
      const before = JSON.stringify(design), key = which();
      const tool = ev.button === 2 ? "erase" : document.querySelector("input[name=tool]:checked").value;
      const cellOf = (e) => {
        const b = pc.getBoundingClientRect();
        let c = Math.floor((e.clientX - b.left) * 640 / b.width / layout.z), r = Math.floor((e.clientY - b.top) * pc.height / b.height / layout.z);
        if (layout.mirror && c >= layout.w) c = 2 * layout.w - 1 - c;
        return [r, c];
      };
      if (ev.altKey && key === "palms") {
        const [, c] = cellOf(ev);
        if (c >= 0 && c < layout.w) edit((d) => { d.scene.palms.anchor = c; });
        return;
      }
      const ch = tool === "erase" ? "." : tool === "light" ? "o" : "#";
      const apply = (e) => {
        const [r, c] = cellOf(e);
        const rows = design.scene[key].rows;
        if (r < 0 || r >= rows.length || c < 0 || c >= layout.w || rows[r][c] === ch) return;
        rows[r] = rows[r].slice(0, c) + ch + rows[r].slice(c + 1);
        setDesign(design);
      };
      apply(ev);
      const up = () => {
        pc.removeEventListener("pointermove", apply); pc.removeEventListener("pointerup", up);
        if (JSON.stringify(design) !== before) { undo.push(before); redo.length = 0; }
      };
      pc.addEventListener("pointermove", apply); pc.addEventListener("pointerup", up);
    });
    $("sprite-sel").onchange = () => { fillPresets(); drawPainter(); };
    $("btn-preset").onclick = () => {
      const key = which(), list = key === "car" ? PRESETS.cars : PRESETS.palms, name = $("preset-sel").value;
      edit((d) => {
        if (!d.scene[key]) d.scene[key] = key === "car" ? { cell: 4, bottom: 474, light: "#FF0055" } : { count: 3, x: -390, aim: 480, near: 1.95, cell: 10, spacing: 0.7 };
        d.scene[key].rows = list[name].slice();
        if (key === "palms") d.scene.palms.anchor = Math.max(0, list[name][list[name].length - 1].indexOf("#") + 1);
      });
      status(`${name} loaded into the ${key === "car" ? "car" : "palm"}.`);
    };
    const resize = (fn) => edit((d) => { const o = d.scene[which()]; if (o) o.rows = fn(o.rows, which()); });
    $("btn-add-row").onclick = () => resize((rows) => [".".repeat(rows[0].length), ...rows]);
    $("btn-del-row").onclick = () => resize((rows) => (rows.length > 1 ? rows.slice(1) : rows));
    $("btn-add-col").onclick = () => resize((rows, k) => (rows[0].length >= 32 ? rows : rows.map((r) => (k === "car" ? "." + r : r + "."))));
    $("btn-del-col").onclick = () => resize((rows, k) => (rows[0].length <= 1 ? rows : rows.map((r) => (k === "car" ? r.slice(1) : r.slice(0, -1)))));
    $("btn-spr-save").onclick = () => {
      const rows = spriteRows(); if (!rows) return;
      const cv = document.createElement("canvas"); cv.width = rows[0].length; cv.height = rows.length;
      const c = cv.getContext("2d"); c.fillStyle = "#fff"; c.fillRect(0, 0, cv.width, cv.height);
      rows.forEach((r, y) => Array.from(r).forEach((ch, x) => { if (ch !== ".") { c.fillStyle = ch === "o" ? "#FF0055" : "#000"; c.fillRect(x, y, 1, 1); } }));
      cv.toBlob((b) => download(b, `${which() === "car" ? "car-left-half" : "palm"}.png`));
    };
    $("btn-spr-load").onclick = () => $("file-png").click();
    $("file-png").onchange = (ev) => {
      const f = ev.target.files[0]; ev.target.value = "";
      if (!f || !spriteRows()) return;
      const im = new Image();
      im.onload = () => {
        const w = Math.min(32, im.width), h = Math.min(96, im.height);
        const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
        const c = cv.getContext("2d"); c.drawImage(im, 0, 0);
        const px = c.getImageData(0, 0, w, h).data, rows = [];
        for (let y = 0; y < h; y++) {
          let s = "";
          for (let x = 0; x < w; x++) {
            const o = 4 * (y * w + x), r = px[o], g = px[o + 1], b = px[o + 2];
            if (px[o + 3] < 128 || (r + g + b) / 3 > 200) s += ".";
            else if (which() === "car" && r > 128 && r > g + 60) s += "o";
            else s += "#";
          }
          rows.push(s);
        }
        edit((d) => { d.scene[which()].rows = rows; });
        status(`Loaded ${f.name}: ${w} x ${h} cells` + (im.width > 32 || im.height > 96 ? " (cut to 32 x 96)" : "") + ".");
      };
      im.src = URL.createObjectURL(f);
    };
  }

  // ----- exact chip model -----
  let worker = null, exactFrames = null, exactDiffs = null, exactSketch = null;
  async function sha256(bytes) {
    const h = await crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(h)).map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  async function runExact() {
    if (!compiled) { status("Fix the errors in the design first.", true); return null; }
    const n = Math.max(1, Math.min(30, Number($("exact-frames").value) || 2));
    const st = $("exact-status");
    const { design: chip, left } = S.chipDesign(design);
    $("exact-left").textContent = left.length ? `Not on the chip yet, so left out of this run: ${left.join(", ")}.` : "";
    const cc = S.compile(chip);
    if (!cc.scene) { st.textContent = "The chip part of the design has errors: " + cc.errors.join("; "); return null; }
    st.textContent = "Building the programs…";
    $("btn-exact").disabled = true;
    try {
      let r;
      try {
        const resp = await fetch("/api/build", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(chip) });
        if (!resp.ok) throw new Error(String(resp.status));
        r = await resp.json();
      } catch (e) {
        st.textContent = "The exact run needs the page served by: python3 tools/designer/serve.py (see docs/designer.md).";
        return null;
      }
      if (!r.ok) { st.textContent = r.waiting ? "Waiting for the chip programs: " + r.waiting : "The build command refused the design: " + r.error; return null; }
      $("exact-budget").textContent = "Build command: " + (r.budget || []).join(" · ");
      const key = JSON.stringify(chip);
      if (worker) worker.terminate();
      worker = new Worker("worker.js");
      const t0 = Date.now();
      const res = await new Promise((resolveP) => {
        worker.onmessage = (ev) => {
          const m = ev.data;
          if (m.progress !== undefined) st.textContent = `Running the chip model: frame ${m.progress} of ${m.of} (${(m.ms / 1000).toFixed(1)} s)`;
          if (m.done) resolveP(m);
        };
        worker.postMessage({ writes: r.writes, frames: n });
        st.textContent = "Running the chip model (about 1-3 s a frame)…";
      });
      if (res.error) { st.textContent = "The chip model stopped: " + res.error; return null; }
      exactFrames = res.frames.map((b) => new Uint8Array(b));
      exactSketch = exactFrames.map((_, k) => S.render(cc.scene, k));
      exactDiffs = exactFrames.map((f, k) => { let d = 0; for (let i = 0; i < f.length; i++) if (f[i] !== exactSketch[k][i]) d++; return d; });
      const hashes = [];
      for (const f of exactFrames) hashes.push(await sha256(f));
      lastExact = { key, chip, frames: exactFrames.map((_, k) => k), sha256: hashes, diffs: exactDiffs, problems: res.nproblems, left };
      $("exact-frame").max = exactFrames.length - 1; $("exact-frame").value = 0;
      $("exact-frame-row").hidden = exactFrames.length < 2;
      showExact(0);
      const total = exactDiffs.reduce((a, b) => a + b, 0);
      st.textContent = `${exactFrames.length} frame(s) in ${((Date.now() - t0) / 1000).toFixed(1)} s. `
        + (res.nproblems ? `${res.nproblems} VGA timing problems (${res.problems[0]}). ` : "Clean VGA timing. ")
        + (total ? `${total} pixels differ from the sketch.` : "Every pixel matches the sketch of the same design.");
      return lastExact;
    } finally { $("btn-exact").disabled = false; }
  }
  function showExact(k) {
    if (!exactFrames || !exactFrames[k]) return;
    const t = $("exact-true").getContext("2d"), d = $("exact-diff").getContext("2d");
    paint(t, exactFrames[k], t.createImageData(640, 480));
    const sk = exactSketch[k], im = d.createImageData(640, 480), u = new Uint32Array(im.data.buffer);
    for (let i = 0; i < sk.length; i++) {
      if (sk[i] !== exactFrames[k][i]) u[i] = 0xff0000ff;
      else { const c = LUT[sk[i]]; u[i] = (255 << 24) | ((((c >> 16) & 255) >> 2) << 16) | ((((c >> 8) & 255) >> 2) << 8) | ((c & 255) >> 2); }
    }
    d.putImageData(im, 0, 0);
    $("exact-frame-num").textContent = k;
    $("diff-caption").textContent = `Differences from the sketch of the same design (red): ${exactDiffs[k]} pixels in frame ${k}`;
  }

  // ----- files -----
  function download(blob, name) {
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const fileName = () => (design.title || "design").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "design";
  function pretty(d) {
    return JSON.stringify(d, null, 2)
      .replace(/\[\n\s+(-?[\d.]+),\n\s+("[^"\n]*")\n\s+\]/g, "[$1, $2]")
      .replace(/\[\n\s+(-?[\d.]+),\n\s+(-?[\d.]+)\n\s+\]/g, "[$1, $2]") + "\n";
  }
  function save() {
    const d = clone(design); delete d.check;
    download(new Blob([pretty(d)], { type: "application/json" }), fileName() + ".json");
    status("Saved " + fileName() + ".json (the whole design) to the Downloads folder.");
  }
  async function exportForChip() {
    const { design: chip, left } = S.chipDesign(design);
    let ex = lastExact && lastExact.key === JSON.stringify(chip) ? lastExact : await runExact();
    const name = fileName() + "-chip.json";
    const note = left.length ? `\n\nLeft out (not on the chip yet): ${left.join(", ")}. "Save design" keeps them.` : "";
    if (!ex) {
      if (!confirm("The exact chip model could not run (see the message under \"Exact chip model\").\n\nSave the chip part without frame hashes? The build command adds them with --store." + note)) return;
      download(new Blob([pretty(chip)], { type: "application/json" }), name);
      status(`Exported ${name} without frame hashes.`);
      return;
    }
    if (ex.problems || ex.diffs.some((x) => x)) {
      if (!confirm(`The chip model's frames differ from the sketch (${ex.diffs.join(", ")} pixels${ex.problems ? ", timing problems" : ""}).\n\nExport anyway, without frame hashes?` + note)) return;
      download(new Blob([pretty(chip)], { type: "application/json" }), name);
      return;
    }
    const out = clone(chip); out.check = { frames: ex.frames, sha256: ex.sha256 };
    download(new Blob([pretty(out)], { type: "application/json" }), name);
    status(`Exported ${name} with the hashes of ${ex.frames.length} chip-model frames.` + (left.length ? ` Left out: ${left.join(", ")}.` : ""));
  }
  function load(text, name) {
    let d;
    try { d = JSON.parse(text); } catch (e) { status(`${name}: not a JSON file (${e.message})`, true); return; }
    if (!d || !d.scene) { status(`${name}: this designer edits "scene" designs (sky, sun, road, grid, palms, car).`, true); return; }
    d.scene.grid = d.scene.grid || {}; d.scene.road = d.scene.road || {};
    d.scene.sun = d.scene.sun || { centre: [320, 200], radius: 100, stops: [[0, "#FFFF55"], [1, "#FF0055"]], stripes: {} };
    d.scene.sun.stripes = d.scene.sun.stripes || {};
    const c = S.compile(d);
    undo.push(JSON.stringify(design)); redo.length = 0;
    lastExact = null; selStop = null; selectSlot(null);
    setDesign(d);
    status(c.errors.length ? `${name} loaded with ${c.errors.length} problem(s): see the red text under Budget.` : `${name} loaded.`, c.errors.length > 0);
  }

  // ----- wiring -----
  function toggle(id, path, make) {
    $(id).onchange = (e) => edit((d) => {
      const ks = path.split("."), last = ks.pop(), parent = ks.reduce((a, k) => a[k], d.scene);
      if (e.target.checked) parent[last] = remembered[path] || make();
      else { remembered[path] = parent[last]; delete parent[last]; }
    });
  }
  function bind() {
    bindSliders(); bindPainter(); fillPresets();
    document.querySelectorAll(".slot").forEach((b) => { b.onclick = () => selectSlot(b.dataset.slot); });
    $("del-sun").onclick = deleteStop;
    $("grid-speed").onchange = (e) => edit((d) => { d.scene.grid.speed = e.target.value; });
    toggle("vert-on", "grid.verticals", () => ({ spacing: 120 }));
    $("dash-on").onchange = (e) => edit((d) => { if (e.target.checked) { if (d.scene.road.dash === false) delete d.scene.road.dash; } else d.scene.road.dash = false; });
    toggle("palms-on", "palms", () => ({ rows: PRESETS.palms.Palm.slice(), anchor: 5, count: 3, x: -390, aim: 480, near: 1.95, cell: 10, spacing: 0.7 }));
    toggle("car-on", "car", () => ({ rows: PRESETS.cars["Louvred fastback"].slice(), cell: 4, bottom: 474, light: "#FF0055" }));
    $("btn-car-legal").onclick = () => {
      const L = S.legalCar(design);
      if (!L) { $("car-legal-note").textContent = "No legal size found; draw the car narrower."; return; }
      edit((d) => Object.assign(d.scene.car, L));
      $("car-legal-note").textContent = `Now cell ${L.cell}, bottom line ${L.bottom}.`;
    };
    $("btn-legal").onclick = () => {
      const L = S.legalPalms(design);
      if (!L) { $("legal-note").textContent = "No legal layout found by moving the row; try a smaller nearest palm or the slim palm."; return; }
      edit((d) => Object.assign(d.scene.palms, L));
      $("legal-note").textContent = `Now ${L.count} a side, nearest at ${L.x} px, spacing ${L.spacing}.`;
    };
    $("frames").onchange = () => edit((d) => { d.frames = Math.max(1, Math.min(600, Number($("frames").value) | 0)); });
    $("frame").oninput = () => { playing = false; $("btn-play").textContent = "Play"; frame = Number($("frame").value); drawPreview(); drawBudget(); };
    $("btn-play").onclick = () => { playing = !playing; $("btn-play").textContent = playing ? "Pause" : "Play"; };
    $("btn-png").onclick = () => $("preview").toBlob((b) => download(b, `${fileName()}-frame${frame}.png`));
    $("btn-exact").onclick = runExact;
    $("exact-frame").oninput = () => showExact(Number($("exact-frame").value));
    $("btn-save").onclick = save;
    $("btn-export").onclick = exportForChip;
    $("btn-load").onclick = () => $("file-design").click();
    $("file-design").onchange = (ev) => { const f = ev.target.files[0]; ev.target.value = ""; if (f) f.text().then((t) => load(t, f.name)); };
    $("btn-default").onclick = () => { if (confirm("Replace the current design with the Chronium sunset drive? (Undo brings it back.)")) load(JSON.stringify(defaultDesign), "Chronium sunset drive"); };
    $("btn-undo").onclick = doUndo; $("btn-redo").onclick = doRedo;
    window.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && e.target.tagName !== "INPUT") { e.preventDefault(); (e.shiftKey ? doRedo : doUndo)(); }
    });
  }
  function doUndo() { if (!undo.length) return; redo.push(JSON.stringify(design)); setDesign(JSON.parse(undo.pop())); }
  function doRedo() { if (!redo.length) return; undo.push(JSON.stringify(design)); setDesign(JSON.parse(redo.pop())); }

  async function start() {
    try { defaultDesign = await (await fetch(DEFAULT_URL)).json(); } catch (e) {
      status("Could not read " + DEFAULT_URL + ". Open the page through a local server (see docs/designer.md), not as a file.", true);
      return;
    }
    let d = defaultDesign, mine = false;
    try { const saved = localStorage.getItem(STORE); if (saved) { d = JSON.parse(saved); mine = true; } } catch (e) { /* ignore */ }
    if (!d.scene || !d.scene.sun || !d.scene.grid || !d.scene.road || S.compile(d).errors.length) { d = defaultDesign; mine = false; }
    bind();
    setDesign(clone(d));
    status(mine ? "Your last design is back (it is kept in this browser). \"Default design\" starts again." : "Chronium sunset drive loaded.");
    requestAnimationFrame(tick);
    if (location.hash === "#exact") runExact();   // for testing: run the exact model on load
  }
  start();
})();
