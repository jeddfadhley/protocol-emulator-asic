// Chronium video designer: the page. The design is one JSON object (the
// file format of sw/pemu/video.py, layout "scene"); every control edits it,
// scene.js checks it, draws the sketch and estimates the budget, and the
// exact run sends it to serve.py (/api/build) and runs the writes on the
// chip model in worker.js.
/* global SCENE */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const S = SCENE;
  const STORE = "chronium-designer-v1";
  const DEFAULT_URL = "designs/chronium-sunset-drive.json";

  let design = null, compiled = null, defaultDesign = null;
  const undo = [], redo = [];
  let frame = 0, playing = true, lastExact = null, slot = null, selStop = { sky: null, sun: null, ground: null };

  const clone = (o) => JSON.parse(JSON.stringify(o));
  const status = (msg, bad) => { const el = $("status"); el.textContent = msg; el.className = "status" + (bad ? " bad" : ""); };

  // ----- editing -----
  function edit(fn, opts = {}) {
    const before = JSON.stringify(design);
    const next = clone(design);
    fn(next);
    if (JSON.stringify(next) === before) return;
    if (!opts.noUndo) { undo.push(before); if (undo.length > 200) undo.shift(); redo.length = 0; }
    setDesign(next, { keepUndo: true });
  }
  function setDesign(d, opts = {}) {
    design = d;
    if (!opts.keepUndo) { undo.length = 0; redo.length = 0; }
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
    "pat.line": { label: "squares outline", get: (d) => d.scene.sky.pattern && d.scene.sky.pattern.line, set: (d, v) => { d.scene.sky.pattern.line = v; } },
    "pat.fill": { label: "squares fill", get: (d) => d.scene.sky.pattern && d.scene.sky.pattern.fill, set: (d, v) => { d.scene.sky.pattern.fill = v; } },
    "grid.colour": { label: "grid lines", get: (d) => d.scene.grid.colour, set: (d, v) => { d.scene.grid.colour = v; } },
    "grid.haze_colour": { label: "haze", get: (d) => d.scene.grid.haze_colour, set: (d, v) => { d.scene.grid.haze_colour = v; } },
  };
  for (const part of ["sky", "sun", "ground"]) {
    SLOTS[part + ".stop"] = {
      label: `${part} stop`,
      get: (d) => { const st = stopsOf(d, part)[selStop[part]]; return st && st[1]; },
      set: (d, v) => { const st = stopsOf(d, part)[selStop[part]]; if (st) st[1] = v; },
    };
  }
  const stopsOf = (d, part) => (part === "sun" ? d.scene.sun.stops : d.scene[part].stops);
  function selectSlot(id) {
    slot = id;
    document.querySelectorAll(".slot").forEach((b) => b.classList.toggle("sel", b.dataset.slot === id));
    const s = SLOTS[id];
    $("slot-name").textContent = s ? s.label + (id.endsWith(".stop") ? ` at ${fmtPos(id.split(".")[0], stopsOf(design, id.split(".")[0])[selStop[id.split(".")[0]]][0])}` : "") : "(click a colour box)";
    drawPalette();
  }
  const fmtPos = (part, p) => (part === "sun" ? `${Math.round(p * 100)}% down` : `line ${p}`);

  function drawPalette() {
    const cur = slot && SLOTS[slot] ? SLOTS[slot].get(design) : null;
    const el = $("palette");
    if (!el.children.length) {
      for (const hex of S.PALETTE) {
        const b = document.createElement("button");
        b.className = "sw"; b.style.background = hex; b.title = hex; b.dataset.hex = hex;
        b.onclick = () => {
          if (!slot) { status("Click a colour box (a sky stop, the grid colour…) first, then a colour."); return; }
          edit((d) => SLOTS[slot].set(d, hex));
          selectSlot(slot);
        };
        el.appendChild(b);
      }
    }
    for (const b of el.children) b.classList.toggle("on", b.dataset.hex === cur);
  }

  // ----- gradient rulers -----
  const RULER_H = 240;
  function rulerRange(part) {
    const hz = sc().horizon;
    return part === "sky" ? [0, hz - 1] : part === "ground" ? [hz, 479] : [0, 1];
  }
  function drawRuler(part) {
    const box = $("ruler-" + part);
    let cv = box.querySelector("canvas");
    if (!cv) {
      cv = document.createElement("canvas"); cv.width = 48; cv.height = RULER_H; box.appendChild(cv);
      cv.ondblclick = (ev) => addStop(part, ev);
    }
    const [lo, hi] = rulerRange(part);
    const g = cv.getContext("2d");
    const stops = stopsOf(design, part).map(([p, c]) => [p, S.levelsOf(S.nearest(c)) || [0, 0, 0]]).sort((a, b) => a[0] - b[0]);
    const dither = part === "sun" ? "ordered" : sc()[part].dither;
    for (let y = 0; y < RULER_H; y++) {
      const pos = part === "sun" ? y / (RULER_H - 1) : Math.round(lo + (hi - lo) * y / (RULER_H - 1));
      const line = part === "sun" ? y : pos;
      g.fillStyle = S.hexOf(S.gradientAt(stops, pos, line, dither));
      g.fillRect(0, y, 48, 1);
    }
    box.querySelectorAll(".stop").forEach((e) => e.remove());
    stopsOf(design, part).forEach(([p, c], i, arr) => {
      const el = document.createElement("div");
      const fixed = i === 0 || i === arr.length - 1;
      el.className = "stop" + (fixed ? " fixed" : "") + (selStop[part] === i ? " sel" : "");
      el.style.top = ((p - lo) / (hi - lo)) * (RULER_H - 1) + "px";
      el.style.background = c;
      el.textContent = part === "sun" ? Math.round(p * 100) + "%" : p;
      el.title = `${c} at ${fmtPos(part, p)}` + (fixed ? " (end stop: fixed)" : " (drag to move)");
      el.onpointerdown = (ev) => startStopDrag(part, i, fixed, ev);
      box.appendChild(el);
    });
  }
  function posFromEvent(part, ev) {
    const box = $("ruler-" + part).getBoundingClientRect();
    const [lo, hi] = rulerRange(part);
    const f = Math.max(0, Math.min(1, (ev.clientY - box.top) / (RULER_H - 1)));
    return part === "sun" ? Math.round(f * 100) / 100 : Math.round(lo + f * (hi - lo));
  }
  function startStopDrag(part, i, fixed, ev) {
    ev.preventDefault();
    selStop[part] = i; selectSlot(part + ".stop"); drawRuler(part);
    if (fixed) return;
    const before = JSON.stringify(design);
    const [lo, hi] = rulerRange(part);
    const move = (e) => {
      let p = posFromEvent(part, e);
      const eps = part === "sun" ? 0.01 : 1;
      p = Math.min(hi - eps, Math.max(lo + eps, p));
      const st = stopsOf(design, part);
      st[i][0] = p;
      setDesign(design, { keepUndo: true });
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      // sort, keep the selection on the moved stop, one undo step for the drag
      const st = stopsOf(design, part); const moved = st[i];
      st.sort((a, b) => a[0] - b[0]);
      selStop[part] = st.indexOf(moved);
      if (JSON.stringify(design) !== before) { undo.push(before); redo.length = 0; }
      setDesign(design, { keepUndo: true }); selectSlot(part + ".stop");
    };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  }
  function addStop(part, ev) {
    const p = posFromEvent(part, ev);
    const st = stopsOf(design, part);
    if (st.some((s) => s[0] === p)) return;
    const stops = st.map(([q, c]) => [q, S.levelsOf(c) || [0, 0, 0]]);
    const colour = S.hexOf(S.gradientAt(stops, p, 0, "none"));
    edit((d) => { const a = stopsOf(d, part); a.push([p, colour]); a.sort((x, y) => x[0] - y[0]); selStop[part] = a.findIndex((s) => s[0] === p); });
    selectSlot(part + ".stop");
  }
  function deleteStop(part) {
    const i = selStop[part], st = stopsOf(design, part);
    if (i === null || i <= 0 || i >= st.length - 1) { status("Select a middle stop first (the two end stops stay)."); return; }
    edit((d) => stopsOf(d, part).splice(i, 1));
    selStop[part] = null; selectSlot(null);
  }

  function setHorizon(hz) {
    edit((d) => {
      const s = d.scene, old = s.horizon;
      if (hz === old) return;
      const sky = s.sky.stops.map(([p, c]) => [Math.round(p * (hz - 1) / (old - 1)), c]);
      const gr = s.ground.stops.map(([p, c]) => [hz + Math.round((p - old) * (479 - hz) / (479 - old)), c]);
      const uniq = (a) => a.filter((x, i) => i === 0 || x[0] !== a[i - 1][0]);
      s.sky.stops = uniq(sky); s.ground.stops = uniq(gr);
      s.horizon = hz;
    });
  }

  // ----- sliders -----
  const SLIDERS = {
    "pat-size": [(s) => s.sky.pattern && s.sky.pattern.size, (s, v) => { s.sky.pattern.size = v; }],
    "pat-width": [(s) => s.sky.pattern && s.sky.pattern.width, (s, v) => { s.sky.pattern.width = v; }],
    "pat-speed": [(s) => s.sky.pattern && s.sky.pattern.speed, (s, v) => { s.sky.pattern.speed = v; }],
    "sun-r": [(s) => s.sun.radius, (s, v) => { s.sun.radius = v; }],
    "sun-x": [(s) => s.sun.centre[0], (s, v) => { s.sun.centre[0] = v; }],
    "sun-y": [(s) => s.sun.centre[1], (s, v) => { s.sun.centre[1] = v; }],
    "st-count": [(s) => s.sun.stripes.count, (s, v) => { s.sun.stripes.count = v; }],
    "st-from": [(s) => s.sun.stripes.from, (s, v) => { s.sun.stripes.from = v; }],
    "st-gap0": [(s) => s.sun.stripes.gap[0], (s, v) => { s.sun.stripes.gap[0] = v; }],
    "st-gap1": [(s) => s.sun.stripes.gap[1], (s, v) => { s.sun.stripes.gap[1] = v; }],
    "st-speed": [(s) => s.sun.stripes.speed, (s, v) => { s.sun.stripes.speed = v; }],
    "grid-depth": [(s) => s.grid.depth, (s, v) => { s.grid.depth = v; }],
    "grid-speed": [(s) => s.grid.speed, (s, v) => { s.grid.speed = v; }],
    "grid-haze": [(s) => s.grid.haze, (s, v) => { s.grid.haze = v; }],
  };
  function bindSliders() {
    for (const [id, [, set]] of Object.entries(SLIDERS)) {
      const el = $(id);
      let before = null;
      el.addEventListener("pointerdown", () => { before = JSON.stringify(design); });
      el.addEventListener("input", () => {
        const v = Number(el.value);
        set(design.scene, v);
        setDesign(design, { keepUndo: true });
      });
      el.addEventListener("change", () => {
        const b = before || null; before = null;
        if (b && b !== JSON.stringify(design)) { undo.push(b); redo.length = 0; }
      });
    }
    const hz = $("horizon");
    hz.addEventListener("change", () => setHorizon(Number(hz.value)));
    hz.addEventListener("input", () => { hz.nextElementSibling.textContent = hz.value; });
  }
  function syncControls() {
    const s = sc();
    for (const [id, [get]] of Object.entries(SLIDERS)) {
      const el = $(id), v = get(s);
      if (v !== undefined && v !== null && document.activeElement !== el) el.value = v;
      const out = el.nextElementSibling;
      if (out && out.tagName === "OUTPUT") out.textContent = v === undefined || v === null ? "" : (id === "st-from" ? Math.round(v * 100) + "%" : v);
    }
    $("horizon").value = s.horizon; $("horizon").nextElementSibling.textContent = s.horizon;
    $("sky-dither").checked = s.sky.dither !== "none";
    $("ground-dither").checked = s.ground.dither !== "none";
    const pat = s.sky.pattern;
    $("pat-on").checked = !!pat;
    $("pat-controls").classList.toggle("off", !pat);
    $("pat-fill-sky").checked = !pat || pat.fill === undefined;
    document.querySelector('[data-slot="pat.fill"]').style.visibility = pat && pat.fill !== undefined ? "visible" : "hidden";
    document.querySelectorAll(".slot").forEach((b) => { const v = SLOTS[b.dataset.slot].get(design); b.style.background = v || "transparent"; b.title = v || ""; });
    $("frames").value = design.frames || 64;
    $("frame").max = (design.frames || 64) - 1;
    if (design.scene.silhouettes) $("sil-top").value = design.scene.silhouettes.top;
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
  let sketchBuf = new Uint8Array(640 * 480);
  function drawPreview() {
    if (!compiled) return;
    S.render(compiled, frame, sketchBuf);
    paint(prevCtx, sketchBuf, img);
    $("frame").value = frame; $("frame-num").textContent = frame;
  }
  function drawBudget() {
    if (!compiled) return;
    const el = $("budget"); el.innerHTML = "";
    for (const it of S.budget(compiled)) {
      const row = document.createElement("div");
      row.className = "meter" + (it.over ? " over" : "");
      const pct = it.limit ? Math.min(100, 100 * it.used / it.limit) : 0;
      row.innerHTML = `<span>${it.name}</span><div class="bar"><div style="width:${pct}%"></div></div>`
        + `<span class="num">${it.used} / ${it.limit} ${it.unit}</span>` + (it.note ? `<span class="note">${it.note}</span>` : "");
      el.appendChild(row);
    }
    const loop = S.loopFrames(compiled);
    $("loop-note").textContent = `The animation repeats exactly every ${loop} frames (${(loop / 59.5).toFixed(1)} s at 59.5 frames a second).`;
  }
  function drawStatic() {
    for (const p of ["sky", "sun", "ground"]) drawRuler(p);
    drawBudget(); drawPreview(); drawPainter();
  }

  function tick() {
    if (playing && compiled) { frame = (frame + 1) % (design.frames || 64); drawPreview(); drawPainter(true); }
    requestAnimationFrame(tick);
  }

  // ----- silhouettes painter -----
  const pc = $("painter"), pctx = pc.getContext("2d");
  const pimg = pctx.createImageData(640, 480);
  let painterSceneEvery = 0;
  function silRowsMax() { const s = sc().silhouettes; return Math.floor((480 - s.top) / s.cell); }
  function silGrid() {
    const s = sc().silhouettes, n = silRowsMax();
    const g = [];
    for (let r = 0; r < n; r++) g.push(Array.from((s.rows[r] || ".".repeat(64)).padEnd(64, ".")).map((ch) => (ch === "#" ? 1 : 0)));
    return g;
  }
  function gridToRows(g) {
    const rows = g.map((r) => r.map((b) => (b ? "#" : ".")).join(""));
    while (rows.length && !rows[rows.length - 1].includes("#")) rows.pop();
    return rows;
  }
  let dragShape = null;
  function drawPainter(fromTick) {
    if (!compiled || !sc().silhouettes) return;
    if (fromTick && (++painterSceneEvery % 4)) return;   // the scene behind updates at 15 fps
    const s = sc().silhouettes, top = s.top, n = silRowsMax();
    pc.height = n * 5;
    const showScene = $("show-scene").checked;
    const u = new Uint32Array(pimg.data.buffer);
    const g = silGrid();
    if (dragShape) for (const [r, c] of dragShape.cells) g[r][c] = 0;
    if (dragShape) for (const [r, c] of dragShape.cells) { const rr = r + dragShape.dy, cc = c + dragShape.dx; if (rr >= 0 && rr < n && cc >= 0 && cc < 64) g[rr][cc] = 1; }
    for (let y = 0; y < n * 5; y++) {
      const L = top + y, r = Math.floor(y / 5);
      for (let x = 0; x < 640; x++) {
        const col = Math.floor(x / 5), right = col >= 64;
        const ink = g[r][right ? 127 - col : col];
        let px;
        if (ink) px = right ? 0xff3a2a3a : 0xff000000;
        else if (showScene && L < 480) {
          const c = LUT[sketchBuf[L * 640 + x] & 0x7f];
          const rr = (c & 255) >> 1, gg = ((c >> 8) & 255) >> 1, bb = ((c >> 16) & 255) >> 1;
          px = (255 << 24) | (bb << 16) | (gg << 8) | rr;
        } else px = right ? 0xff2a2533 : 0xff3a3448;
        u[y * 640 + x] = px;
      }
    }
    pctx.putImageData(pimg, 0, 0, 0, 0, 640, n * 5);
    pctx.strokeStyle = "rgba(255,79,168,0.9)"; pctx.lineWidth = 1;
    pctx.beginPath(); pctx.moveTo(320.5, 0); pctx.lineTo(320.5, n * 5); pctx.stroke();
    if ($("show-cells").checked) {
      pctx.strokeStyle = "rgba(255,255,255,0.08)"; pctx.beginPath();
      for (let x = 0; x <= 640; x += 5) { pctx.moveTo(x + 0.5, 0); pctx.lineTo(x + 0.5, n * 5); }
      for (let y = 0; y <= n * 5; y += 5) { pctx.moveTo(0, y + 0.5); pctx.lineTo(640, y + 0.5); }
      pctx.stroke();
    }
    pctx.fillStyle = "rgba(255,255,255,0.6)"; pctx.font = "11px system-ui";
    pctx.fillText("you paint here", 6, 12); pctx.fillText("mirror", 600, 12);
  }
  function cellAt(ev) {
    const b = pc.getBoundingClientRect();
    const x = Math.floor((ev.clientX - b.left) * 640 / b.width / 5), y = Math.floor((ev.clientY - b.top) * pc.height / b.height / 5);
    return [y, x < 64 ? x : 127 - x];
  }
  function component(g, r0, c0) {
    const n = g.length, seen = new Set(), out = [], st = [[r0, c0]];
    while (st.length) {
      const [r, c] = st.pop(), k = r * 64 + c;
      if (r < 0 || r >= n || c < 0 || c >= 64 || seen.has(k) || !g[r][c]) continue;
      seen.add(k); out.push([r, c]);
      for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) if (dr || dc) st.push([r + dr, c + dc]);
    }
    return out;
  }
  function bindPainter() {
    pc.addEventListener("contextmenu", (e) => e.preventDefault());
    pc.addEventListener("pointerdown", (ev) => {
      if (!sc().silhouettes) return;
      ev.preventDefault();
      pc.setPointerCapture(ev.pointerId);
      const tool = ev.button === 2 ? "erase" : document.querySelector("input[name=tool]:checked").value;
      const before = JSON.stringify(design);
      const g = silGrid();
      const brush = Number($("brush").value);
      const [r0, c0] = cellAt(ev);
      if (tool === "move") {
        if (!g[r0] || !g[r0][c0]) { status("Move: press on a black shape and drag it."); return; }
        dragShape = { cells: component(g, r0, c0), dx: 0, dy: 0 };
      }
      const apply = (e) => {
        const [r, c] = cellAt(e);
        if (tool === "move") {
          dragShape.dy = r - r0; dragShape.dx = c - c0;   // cellAt already maps the mirror half
          drawPainter(); return;
        }
        for (let dr = 0; dr < brush; dr++) for (let dc = 0; dc < brush; dc++) {
          const rr = r + dr, cc = c + dc;
          if (rr >= 0 && rr < g.length && cc >= 0 && cc < 64) g[rr][cc] = tool === "pen" ? 1 : 0;
        }
        design.scene.silhouettes.rows = gridToRows(g);
        setDesign(design, { keepUndo: true });
      };
      apply(ev);
      const move = (e) => apply(e);
      const up = () => {
        pc.removeEventListener("pointermove", move); pc.removeEventListener("pointerup", up);
        if (tool === "move" && dragShape) {
          const { cells, dx, dy } = dragShape; dragShape = null;
          for (const [r, c] of cells) g[r][c] = 0;
          for (const [r, c] of cells) { const rr = r + dy, cc = c + dx; if (rr >= 0 && rr < g.length && cc >= 0 && cc < 64) g[rr][cc] = 1; }
          design.scene.silhouettes.rows = gridToRows(g);
          setDesign(design, { keepUndo: true });
        }
        if (JSON.stringify(design) !== before) { undo.push(before); redo.length = 0; }
      };
      pc.addEventListener("pointermove", move); pc.addEventListener("pointerup", up);
    });
    document.querySelectorAll("[data-shift]").forEach((b) => {
      b.onclick = () => {
        const [dx, dy] = b.dataset.shift.split(",").map(Number);
        const g = silGrid(), n = g.length;
        const out = g.map((r) => r.map(() => 0));
        for (let r = 0; r < n; r++) for (let c = 0; c < 64; c++) if (g[r][c]) { const rr = r + dy, cc = c + dx; if (rr >= 0 && rr < n && cc >= 0 && cc < 64) out[rr][cc] = 1; }
        edit((d) => { d.scene.silhouettes.rows = gridToRows(out); });
      };
    });
    $("sil-top").onchange = () => edit((d) => {
      const s = d.scene.silhouettes, t = Math.max(0, Math.min(475, Number($("sil-top").value) | 0));
      s.top = t; s.rows = s.rows.slice(0, Math.floor((480 - t) / s.cell));
    });
    $("btn-sil-clear").onclick = () => { if (confirm("Clear every palm and the car?")) edit((d) => { d.scene.silhouettes.rows = []; }); };
    $("btn-sil-save").onclick = () => {
      const g = silGrid(), cv = document.createElement("canvas");
      cv.width = 64; cv.height = g.length;
      const c = cv.getContext("2d"); c.fillStyle = "#fff"; c.fillRect(0, 0, 64, g.length); c.fillStyle = "#000";
      g.forEach((row, r) => row.forEach((b, x) => { if (b) c.fillRect(x, r, 1, 1); }));
      cv.toBlob((blob) => download(blob, "silhouettes-left-half.png"));
    };
    $("btn-sil-load").onclick = () => $("file-png").click();
    $("file-png").onchange = (ev) => {
      const f = ev.target.files[0]; ev.target.value = "";
      if (!f) return;
      const im = new Image();
      im.onload = () => {
        let w = im.width, h = im.height, sx = 1;
        if (w === 128) w = 64;                            // whole scene: keep the left half
        else if (w !== 64) { sx = im.width / 64; w = 64; h = Math.round(im.height / sx); }
        const cv = document.createElement("canvas"); cv.width = 64; cv.height = h;
        const c = cv.getContext("2d"); c.imageSmoothingEnabled = false;
        c.drawImage(im, 0, 0, w * sx, h * sx, 0, 0, w, h);
        const px = c.getImageData(0, 0, 64, h).data, n = silRowsMax();
        const g = [];
        for (let r = 0; r < Math.min(h, n); r++) {
          const row = [];
          for (let x = 0; x < 64; x++) { const o = 4 * (r * 64 + x); row.push(px[o + 3] >= 128 && (px[o] + px[o + 1] + px[o + 2]) / 3 < 128 ? 1 : 0); }
          g.push(row);
        }
        edit((d) => { d.scene.silhouettes.rows = gridToRows(g); });
        status(`Loaded ${f.name}: ${im.width} x ${im.height} pixels` + (h > n ? `, cut to ${n} rows` : "") + ".");
      };
      im.src = URL.createObjectURL(f);
    };
  }

  // ----- exact chip model -----
  let lastPattern = null;
  let worker = null, exactFrames = null, exactDiffs = null;
  async function sha256(bytes) {
    const h = await crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(h)).map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  function designForChip(d) { const o = clone(d); delete o.check; return o; }
  async function runExact() {
    if (!compiled) { status("Fix the errors in the design first.", true); return null; }
    const n = Math.max(1, Math.min(30, Number($("exact-frames").value) || 2));
    const st = $("exact-status");
    st.textContent = "Building the programs…";
    $("btn-exact").disabled = true;
    try {
      let r;
      try {
        const resp = await fetch("/api/build", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(designForChip(design)) });
        if (!resp.ok) throw new Error(String(resp.status));
        r = await resp.json();
      } catch (e) {
        st.textContent = "The exact run needs the page served by: python3 tools/designer/serve.py (see docs/designer.md).";
        return null;
      }
      if (!r.ok) { st.textContent = r.waiting ? "Waiting for the chip programs: " + r.waiting : "The build command refused the design: " + r.error; return null; }
      $("exact-budget").textContent = "Build command: " + (r.budget || []).join(" · ");
      $("budget-src").textContent = "estimates; the build command's own figures are under the exact run";
      const key = JSON.stringify(designForChip(design));
      if (worker) worker.terminate();
      worker = new Worker("worker.js");
      const t0 = Date.now();
      const res = await new Promise((resolve) => {
        worker.onmessage = (ev) => {
          const m = ev.data;
          if (m.progress !== undefined) st.textContent = `Running the chip model: frame ${m.progress} of ${m.of} (${(m.ms / 1000).toFixed(1)} s)`;
          if (m.done) resolve(m);
        };
        worker.postMessage({ writes: r.writes, frames: n });
        st.textContent = "Running the chip model (about 1-3 s a frame)…";
      });
      if (res.error) { st.textContent = "The chip model stopped: " + res.error; return null; }
      exactFrames = res.frames.map((b) => new Uint8Array(b));
      exactDiffs = [];
      const hashes = [];
      for (let k = 0; k < exactFrames.length; k++) {
        const sk = S.render(compiled, k);
        let diff = 0; for (let i = 0; i < sk.length; i++) if (sk[i] !== exactFrames[k][i]) diff++;
        exactDiffs.push(diff);
        hashes.push(await sha256(exactFrames[k]));
      }
      lastExact = { key, frames: exactFrames.map((_, k) => k), sha256: hashes, diffs: exactDiffs, problems: res.nproblems };
      $("exact-frame").max = exactFrames.length - 1; $("exact-frame").value = 0;
      $("exact-frame-row").hidden = exactFrames.length < 2;
      showExact(0);
      const total = exactDiffs.reduce((a, b) => a + b, 0);
      st.textContent = `${exactFrames.length} frame(s) in ${((Date.now() - t0) / 1000).toFixed(1)} s. `
        + (res.nproblems ? `${res.nproblems} VGA timing problems (${res.problems[0]}). ` : "Clean VGA timing. ")
        + (total ? `${total} pixels differ from the sketch.` : "Every pixel matches the sketch.");
      return lastExact;
    } finally { $("btn-exact").disabled = false; }
  }
  function showExact(k) {
    if (!exactFrames || !exactFrames[k]) return;
    const t = $("exact-true").getContext("2d"), d = $("exact-diff").getContext("2d");
    paint(t, exactFrames[k], t.createImageData(640, 480));
    const sk = S.render(compiled, k);
    const im = d.createImageData(640, 480), u = new Uint32Array(im.data.buffer);
    for (let i = 0; i < sk.length; i++) {
      if (sk[i] !== exactFrames[k][i]) u[i] = 0xff0000ff;
      else { const c = LUT[sk[i]]; u[i] = (255 << 24) | ((((c >> 16) & 255) >> 2) << 16) | ((((c >> 8) & 255) >> 2) << 8) | ((c & 255) >> 2); }
    }
    d.putImageData(im, 0, 0);
    $("exact-frame-num").textContent = k;
    $("diff-caption").textContent = `Differences from the sketch (red): ${exactDiffs[k]} pixels in frame ${k}`;
  }

  // ----- files -----
  function download(blob, name) {
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  function fileName() { return (design.title || "design").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "design"; }
  function pretty(d) {
    return JSON.stringify(d, null, 2)
      .replace(/\[\n\s+(-?[\d.]+),\n\s+("[^"\n]*")\n\s+\]/g, "[$1, $2]")
      .replace(/\[\n\s+(-?[\d.]+),\n\s+(-?[\d.]+)\n\s+\]/g, "[$1, $2]") + "\n";
  }
  function withCheck() {
    const d = designForChip(design);
    if (lastExact && lastExact.key === JSON.stringify(designForChip(design)) && !lastExact.problems && lastExact.diffs.every((x) => x === 0)) {
      d.check = { frames: lastExact.frames, sha256: lastExact.sha256 };
    }
    return d;
  }
  function save() {
    download(new Blob([pretty(withCheck())], { type: "application/json" }), fileName() + ".json");
    status("Saved " + fileName() + ".json to your Downloads folder.");
  }
  async function exportForChip() {
    let ex = lastExact && lastExact.key === JSON.stringify(designForChip(design)) ? lastExact : await runExact();
    if (!ex) {
      if (!confirm("The exact chip model could not run (see the message under \"Exact chip model\").\n\nSave the design without frame hashes? The build command adds them with --store.")) return;
      const d = designForChip(design);
      download(new Blob([pretty(d)], { type: "application/json" }), fileName() + ".json");
      status("Exported " + fileName() + ".json without frame hashes.");
      return;
    }
    if (ex.problems || ex.diffs.some((x) => x)) {
      if (!confirm(`The chip model's frames are not identical to the sketch (${ex.diffs.join(", ")} pixels differ${ex.problems ? ", timing problems" : ""}).\n\nExport anyway, without frame hashes?`)) return;
      download(new Blob([pretty(designForChip(design))], { type: "application/json" }), fileName() + ".json");
      return;
    }
    download(new Blob([pretty(withCheck())], { type: "application/json" }), fileName() + ".json");
    status(`Exported ${fileName()}.json with the hashes of ${ex.frames.length} chip-model frames.`);
  }
  function load(text, name) {
    let d;
    try { d = JSON.parse(text); } catch (e) { status(`${name}: not a JSON file (${e.message})`, true); return; }
    const c = S.compile(d);
    if (!d || !d.scene) { status(`${name}: this designer edits "scene" designs (sky, sun, grid, silhouettes).`, true); return; }
    undo.push(JSON.stringify(design)); redo.length = 0;
    lastExact = null;
    selStop = { sky: null, sun: null, ground: null }; selectSlot(null);
    setDesign(d, { keepUndo: true });
    status(c.errors.length ? `${name} loaded with ${c.errors.length} problem(s): see the red text under Budget.` : `${name} loaded.`, c.errors.length > 0);
  }

  // ----- wiring -----
  function bind() {
    bindSliders(); bindPainter();
    document.querySelectorAll(".slot").forEach((b) => { b.onclick = () => selectSlot(b.dataset.slot); });
    for (const p of ["sky", "sun", "ground"]) $("del-" + p).onclick = () => deleteStop(p);
    $("sky-dither").onchange = (e) => edit((d) => { d.scene.sky.dither = e.target.checked ? "ordered" : "none"; });
    $("ground-dither").onchange = (e) => edit((d) => { d.scene.ground.dither = e.target.checked ? "ordered" : "none"; });
    $("pat-on").onchange = (e) => edit((d) => {
      if (e.target.checked) d.scene.sky.pattern = lastPattern || { size: 40, line: "#FF00AA", width: 1, speed: 0 };
      else { lastPattern = d.scene.sky.pattern; delete d.scene.sky.pattern; }
    });
    $("pat-fill-sky").onchange = (e) => edit((d) => {
      if (e.target.checked) delete d.scene.sky.pattern.fill; else d.scene.sky.pattern.fill = "#000055";
    });
    $("frames").onchange = () => edit((d) => { d.frames = Math.max(1, Math.min(600, Number($("frames").value) | 0)); });
    $("frame").oninput = () => { playing = false; $("btn-play").textContent = "Play"; frame = Number($("frame").value); drawPreview(); drawPainter(); };
    $("btn-play").onclick = () => { playing = !playing; $("btn-play").textContent = playing ? "Pause" : "Play"; };
    $("btn-png").onclick = () => $("preview").toBlob((b) => download(b, `${fileName()}-frame${frame}.png`));
    $("btn-exact").onclick = runExact;
    $("exact-frame").oninput = () => showExact(Number($("exact-frame").value));
    $("btn-save").onclick = save;
    $("btn-export").onclick = exportForChip;
    $("btn-load").onclick = () => $("file-design").click();
    $("file-design").onchange = (ev) => { const f = ev.target.files[0]; ev.target.value = ""; if (f) f.text().then((t) => load(t, f.name)); };
    $("btn-default").onclick = () => { if (confirm("Replace the current design with the Chronium sunset drive? (Undo brings it back.)")) { load(JSON.stringify(defaultDesign), "Chronium sunset drive"); } };
    $("btn-undo").onclick = doUndo; $("btn-redo").onclick = doRedo;
    window.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && e.target.tagName !== "INPUT") { e.preventDefault(); (e.shiftKey ? doRedo : doUndo)(); }
    });
    $("show-scene").onchange = () => drawPainter(); $("show-cells").onchange = () => drawPainter();
  }
  function doUndo() { if (!undo.length) return; redo.push(JSON.stringify(design)); setDesign(JSON.parse(undo.pop()), { keepUndo: true }); }
  function doRedo() { if (!redo.length) return; undo.push(JSON.stringify(design)); setDesign(JSON.parse(redo.pop()), { keepUndo: true }); }

  async function start() {
    try { defaultDesign = await (await fetch(DEFAULT_URL)).json(); } catch (e) {
      status("Could not read " + DEFAULT_URL + ". Open the page through a local server (see docs/designer.md), not as a file.", true);
      return;
    }
    let d = defaultDesign;
    try { const saved = localStorage.getItem(STORE); if (saved) d = JSON.parse(saved); } catch (e) { /* ignore */ }
    if (!d.scene) d = defaultDesign;
    if (!d.scene.silhouettes) d.scene.silhouettes = { top: 60, cell: 5, rows: [] };
    bind();
    setDesign(clone(d));
    status(d === defaultDesign ? "Chronium sunset drive loaded." : "Your last design is back (it is kept in this browser). \"Default design\" starts again.");
    requestAnimationFrame(tick);
    if (location.hash === "#exact") runExact();   // for testing: run the exact model on load
  }
  start();
})();
