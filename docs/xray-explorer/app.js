// The explorer page: controls, the chunked sweep and the two maps.
// All the X-ray logic is in xray.js (checked against the Python).
(function () {
  "use strict";
  const X = window.PEMU_XRAY;
  const $ = (id) => document.getElementById(id);
  const BIT = 8 * (X.SELF_DIV + 1);          // 80 clocks a bit for every receiver here
  const KS = [1, 8];
  const BUDGET_MS = 12;                       // compute per animation frame

  const GRIDS = {
    fine: { pos: range(0, BIT, 1), widths: range(6, 41, 2) },
    coarse: { pos: range(0, BIT, 3), widths: range(6, 41, 4) },
  };
  function range(a, b, s) { const o = []; for (let v = a; v < b; v += s) o.push(v); return o; }

  // ---------------------------------------------------------------- state

  let job = null;                             // the sweep in progress
  const maps = KS.map((k) => ({ k, canvas: $("map" + k), tip: null, cells: [], measured: [], predicted: [] }));
  maps.forEach((m) => { m.tip = m.canvas.parentNode.querySelector(".tip"); });

  const device = () => document.querySelector('input[name="dev"]:checked').value;

  function deviceSpec() {
    const d = X.DEVICES[device()];
    const m = +$("tick").value;
    return { n: d.n, taps: d.taps(m), verify: d.verify, err: +$("err").value / 100 };
  }

  function syncControls() {
    const dev = device(), sim = dev !== "uart_rx";
    if (sim) {
      const d = X.DEVICES[dev];
      const t = $("tick");
      t.min = 1; t.max = d.n - 2;
      if (t.dataset.dev !== dev) { t.value = d.m; t.dataset.dev = dev; }
    }
    ["tick", "err"].forEach((id) => { $(id).disabled = !sim; });
    ["tickbox", "errbox"].forEach((id) => $(id).setAttribute("aria-disabled", String(!sim)));
    $("showpred").disabled = sim;
    const spec = sim ? deviceSpec() : null;
    $("tickv").textContent = sim ? `taps ${spec.taps.join(", ")} of ${spec.n}` : "—";
    $("errv").textContent = sim ? `${(+$("err").value).toFixed(1)} %` : "—";
  }

  // ---------------------------------------------------------------- the sweep

  function start() {
    syncControls();
    const g = GRIDS[$("grid").value];
    const dev = device();
    const spec = dev === "uart_rx" ? null : deviceSpec();
    maps.forEach((m) => {
      m.cells = X.glitchCells(BIT, m.k, g.pos, g.widths);
      m.measured = new Array(m.cells.length).fill(undefined);
      m.predicted = new Array(m.cells.length).fill(undefined);
      m.grid = g;
      m.spec = spec;
    });
    const benches = [];
    const gens = maps.map((m) => {
      if (spec) return X.deviceMap(m.cells, spec, BIT);
      const b = new X.ChipBench();
      benches.push(b);
      return X.selfMap(m.cells, X.SELF_DIV, b);
    });
    job = { dev, spec, gens, benches, i: 0, t0: performance.now(), elapsed: 0, done: false };
    $("statusline").textContent = dev === "uart_rx"
      ? "Running replay and uart_rx on the chip model, one shot of 12 glitched frames at a time…"
      : "Driving the simulated receiver from the same edge lists, 8 clock phases a cell…";
    requestAnimationFrame(step);
    drawAll();
  }

  function step() {
    const j = job;
    if (!j || j.done) return;
    const until = performance.now() + BUDGET_MS;
    while (performance.now() < until && j.i < j.gens.length) {
      const r = j.gens[j.i].next();
      if (r.done) { j.i++; continue; }
      const m = maps[j.i];
      r.value.cells.forEach((c, n) => {
        m.measured[c] = r.value.measured[n];
        if (r.value.predicted) m.predicted[c] = r.value.predicted[n];
      });
    }
    if (j !== job) return;
    j.elapsed = performance.now() - j.t0;
    if (j.i >= j.gens.length) {
      j.done = true;
      console.info(`x-ray sweep (${j.dev}) done in ${(j.elapsed / 1000).toFixed(2)} s`);
      $("statusline").textContent = j.dev === "uart_rx"
        ? "Done. Hover over a cell for its numbers."
        : "Done. Move a slider: the map is recomputed at once. Hover over a cell for its numbers.";
    }
    drawAll();
    updateStats();
    if (!j.done) requestAnimationFrame(step);
  }

  function updateStats() {
    const j = job;
    let done = 0, total = 0, comparable = 0, agree = 0;
    maps.forEach((m) => m.measured.forEach((v, i) => {
      total++;
      if (v === undefined) return;
      done++;
      if (v !== null && m.predicted[i] !== undefined && m.predicted[i] !== null) {
        comparable++;
        if (v === m.predicted[i]) agree++;
      }
    }));
    const el = $("match");
    el.classList.remove("good", "bad");
    if (j.dev === "uart_rx") {
      el.textContent = `${agree.toLocaleString()} / ${comparable.toLocaleString()}`;
      if (comparable) el.classList.add(agree === comparable ? "good" : "bad");
    } else {
      el.textContent = "n/a: insides unknown";
    }
    $("done").textContent = `${done.toLocaleString()} / ${total.toLocaleString()}`;
    $("clocks").textContent = j.benches.length
      ? j.benches.reduce((a, b) => a + b.cycles, 0).toLocaleString() : "none (direct)";
    $("time").textContent = `${(j.elapsed / 1000).toFixed(2)} s`;
  }

  // ---------------------------------------------------------------- drawing

  const css = () => {
    const s = getComputedStyle(document.documentElement);
    const v = (n) => s.getPropertyValue(n).trim();
    return { paper: v("--paper"), ink: v("--ink"), muted: v("--muted"), rule: v("--rule"), pass: v("--pass"),
      fail: v("--fail"), hatch: v("--hatch"), pred: v("--pred"), mark: v("--mark"), sans: v("--sans"),
      mono: v("--mono") };
  };

  function hex(c) {
    const m = /^#?([0-9a-f]{6})$/i.exec(c);
    if (!m) return [128, 128, 128];
    const n = parseInt(m[1], 16);
    return [n >> 16, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const x = hex(a), y = hex(b);
    return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * t)).join(",")})`;
  }

  const PAD = { l: 52, r: 22, t: 22, b: 40 };

  function layout(m) {
    const cv = m.canvas;
    const w = cv.clientWidth || 520;
    const h = Math.round(w * 0.7);
    const dpr = window.devicePixelRatio || 1;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
      cv.style.height = h + "px";
    }
    const g = m.grid;
    const pw = w - PAD.l - PAD.r, ph = h - PAD.t - PAD.b;
    return { w, h, dpr, pw, ph, cw: pw / g.pos.length, ch: ph / g.widths.length, nx: g.pos.length, ny: g.widths.length };
  }

  // Cell i (widths outer, positions inner); width grows upwards.
  const cellXY = (L, i) => [i % L.nx, L.ny - 1 - Math.floor(i / L.nx)];

  function hatchPattern(ctx, C, dpr) {
    const s = Math.round(6 * dpr);
    const c = document.createElement("canvas");
    c.width = c.height = s;
    const x = c.getContext("2d");
    x.fillStyle = C.fail; x.fillRect(0, 0, s, s);
    x.strokeStyle = C.hatch; x.lineWidth = 1.2 * dpr;
    x.beginPath(); x.moveTo(0, s); x.lineTo(s, 0); x.moveTo(-s / 2, s / 2); x.lineTo(s / 2, -s / 2);
    x.moveTo(s / 2, s * 1.5); x.lineTo(s * 1.5, s / 2); x.stroke();
    return ctx.createPattern(c, "repeat");
  }

  function draw(m, C) {
    if (!m.grid) return;
    const L = layout(m);
    const ctx = m.canvas.getContext("2d");
    ctx.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);
    ctx.fillStyle = C.paper; ctx.fillRect(0, 0, L.w, L.h);
    const hatch = hatchPattern(ctx, C, L.dpr);
    ctx.save(); ctx.translate(PAD.l, PAD.t);
    // the cells; a whole-pixel grid so neighbouring cells meet without seams
    const X0 = (x) => Math.round(x * L.cw), Y0 = (y) => Math.round(y * L.ch);
    m.measured.forEach((v, i) => {
      if (v === undefined) return;
      const [cx, cy] = cellXY(L, i);
      const x = X0(cx), y = Y0(cy), w = X0(cx + 1) - x, h = Y0(cy + 1) - y;
      if (v === null) {
        ctx.fillStyle = C.paper; ctx.fillRect(x, y, w, h);
        ctx.fillStyle = C.hatch; ctx.fillRect(x + w / 2 - 0.75, y + h / 2 - 0.75, 1.5, 1.5);
      } else {
        const f = v === true ? 1 : v === false ? 0 : v;
        ctx.fillStyle = f === 0 ? hatch : f === 1 ? C.pass : mix(C.fail, C.pass, 0.2 + 0.6 * f);
        ctx.fillRect(x, y, w, h);
      }
    });
    // the prediction: an outline round the predicted broken cells
    const pred = job && job.dev === "uart_rx" && $("showpred").checked;
    let mismatches = [];
    if (pred) {
      const P = (cx, cy) => {
        if (cx < 0 || cy < 0 || cx >= L.nx || cy >= L.ny) return undefined;
        return m.predicted[(L.ny - 1 - cy) * L.nx + cx];
      };
      ctx.strokeStyle = C.paper; ctx.lineWidth = 5; ctx.lineCap = "round";
      for (const pass of [0, 1]) {
        if (pass) { ctx.strokeStyle = C.pred; ctx.lineWidth = 2.5; }
        ctx.beginPath();
        for (let cy = 0; cy < L.ny; cy++) for (let cx = 0; cx < L.nx; cx++) {
          const v = P(cx, cy);
          if (v !== false) continue;
          const nb = [[cx - 1, cy, 0], [cx + 1, cy, 1], [cx, cy - 1, 2], [cx, cy + 1, 3]];
          for (const [ax, ay, side] of nb) {
            const u = P(ax, ay);
            if (u !== true) continue;
            const x0 = X0(cx), x1 = X0(cx + 1), y0 = Y0(cy), y1 = Y0(cy + 1);
            if (side === 0) { ctx.moveTo(x0, y0); ctx.lineTo(x0, y1); }
            if (side === 1) { ctx.moveTo(x1, y0); ctx.lineTo(x1, y1); }
            if (side === 2) { ctx.moveTo(x0, y0); ctx.lineTo(x1, y0); }
            if (side === 3) { ctx.moveTo(x0, y1); ctx.lineTo(x1, y1); }
          }
        }
        ctx.stroke();
      }
      m.measured.forEach((v, i) => {
        const p = m.predicted[i];
        if (v !== undefined && v !== null && p !== undefined && p !== null && v !== p) mismatches.push(i);
      });
      ctx.strokeStyle = C.ink; ctx.lineWidth = 2;
      for (const i of mismatches) {         // a cross on any cell that disagrees
        const [cx, cy] = cellXY(L, i);
        const x = X0(cx), y = Y0(cy), w = X0(cx + 1) - x, h = Y0(cy + 1) - y;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + w, y + h); ctx.moveTo(x + w, y); ctx.lineTo(x, y + h); ctx.stroke();
      }
    }
    ctx.restore();
    axes(m, L, ctx, C);
    if ($("showsamp").checked) samples(m, L, ctx, C);
  }

  function axes(m, L, ctx, C) {
    const g = m.grid;
    ctx.strokeStyle = C.rule; ctx.lineWidth = 1;
    ctx.strokeRect(PAD.l - 0.5, PAD.t - 0.5, L.pw + 1, L.ph + 1);
    ctx.fillStyle = C.muted; ctx.font = `12px ${C.mono}`;
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    for (let ns = 0; ns <= BIT * X.CLK_NS; ns += 400) {
      const x = PAD.l + (ns / X.CLK_NS - g.pos[0]) / (g.pos[1] - g.pos[0]) * L.cw;
      if (x > PAD.l + L.pw + 1) break;
      ctx.fillRect(x - 0.5, PAD.t + L.ph, 1, 4);
      ctx.fillText(String(ns), x, PAD.t + L.ph + 6);
    }
    ctx.textAlign = "right"; ctx.textBaseline = "middle";
    const step = g.widths[1] - g.widths[0];
    for (let wd = 200; wd <= 800; wd += 200) {
      const iy = (wd / X.CLK_NS - g.widths[0]) / step;
      const y = PAD.t + L.ph - (iy + 0.5) * L.ch;
      if (y < PAD.t - 1) continue;
      ctx.fillRect(PAD.l - 4, y - 0.5, 4, 1);
      ctx.fillText(String(wd), PAD.l - 7, y);
    }
    ctx.font = `13px ${C.sans}`; ctx.fillStyle = C.ink;
    ctx.textAlign = "center"; ctx.textBaseline = "bottom";
    ctx.fillText(`glitch start, ns into frame bit ${m.k}  (bit = ${BIT * X.CLK_NS} ns)`, PAD.l + L.pw / 2, L.h - 2);
    ctx.save(); ctx.translate(13, PAD.t + L.ph / 2); ctx.rotate(-Math.PI / 2);
    ctx.textBaseline = "middle"; ctx.fillText("glitch width, ns", 0, 0); ctx.restore();
  }

  // Where the receiver samples frame bit k, in clocks into the bit. A
  // simulated receiver starts counting on its first tick after the start
  // edge, so each sample wanders over one tick; uart_rx's is fixed.
  function sampleRanges(m) {
    if (!job) return [];
    if (job.dev === "uart_rx") {
      // uart_rx: the start edge (frame start + 1 clock through the loopback)
      // is seen at tick w = the first tick at or after it; tick(j) = 5 + 10 j.
      const t0 = X.pyRound(3 * BIT), d = X.SELF_DIV;
      const tick = (j) => d - 4 + j * (d + 1);
      let w = 0;
      while (tick(w) < t0 + 1) w++;
      const s = tick(w + 12 + 8 * (m.k - 1)) - 1 - (t0 + m.k * BIT);
      return [[s, s]];
    }
    const T = BIT / m.spec.n / (1 + m.spec.err);
    return m.spec.taps.map((t) => {
      const a = (m.k * m.spec.n + t) * T - m.k * BIT;
      return [a, a + T];
    });
  }

  function samples(m, L, ctx, C) {
    const g = m.grid, step = g.pos[1] - g.pos[0];
    const px = (clk) => PAD.l + (clk - g.pos[0]) / step * L.cw + L.cw / 2;
    ctx.fillStyle = C.mark; ctx.strokeStyle = C.mark; ctx.lineWidth = 1.5;
    for (const [a, b] of sampleRanges(m)) {
      const xa = px(a), xb = px(b), y = PAD.t - 3;
      if (b > a) { ctx.beginPath(); ctx.moveTo(xa, y - 7); ctx.lineTo(xb, y - 7); ctx.stroke(); }
      const xm = (xa + xb) / 2;
      ctx.beginPath(); ctx.moveTo(xm - 6, y - 9); ctx.lineTo(xm + 6, y - 9); ctx.lineTo(xm, y); ctx.closePath(); ctx.fill();
    }
  }

  function drawAll() { const C = css(); maps.forEach((m) => draw(m, C)); }

  // ---------------------------------------------------------------- tooltips

  maps.forEach((m) => {
    const hide = () => { m.tip.style.display = "none"; };
    m.canvas.addEventListener("pointerleave", hide);
    m.canvas.addEventListener("pointermove", (ev) => {
      if (!m.grid) return hide();
      const L = layout(m);
      const r = m.canvas.getBoundingClientRect();
      const x = ev.clientX - r.left - PAD.l, y = ev.clientY - r.top - PAD.t;
      const cx = Math.floor(x / L.cw), cy = Math.floor(y / L.ch);
      if (cx < 0 || cy < 0 || cx >= L.nx || cy >= L.ny) return hide();
      const i = (L.ny - 1 - cy) * L.nx + cx;
      const c = m.cells[i], v = m.measured[i], p = m.predicted[i];
      if (v === undefined) return hide();
      let what;
      if (v === null) what = "Not playable: two edges closer than 8 clocks.";
      else if (typeof v === "number") what = `Received 0xFF for ${Math.round(v * 8)} of 8 clock phases.`;
      else what = v ? "Received 0xFF." : "Byte broken.";
      if (job && job.dev === "uart_rx" && v !== null && p !== undefined && p !== null) {
        what += p === v ? " Prediction agrees." : " PREDICTION DIFFERS.";
      }
      m.tip.innerHTML = `<b>Frame bit ${m.k}</b><br>glitch at ${c.p} clocks (${c.p * X.CLK_NS} ns),
        ${c.w} clocks (${c.w * X.CLK_NS} ns) wide<br>${what}`;
      m.tip.style.display = "block";
      const fig = m.canvas.parentNode.getBoundingClientRect();
      let left = ev.clientX - fig.left + 14;
      if (left + 240 > fig.width) left = ev.clientX - fig.left - 250;
      m.tip.style.left = Math.max(0, left) + "px";
      m.tip.style.top = (ev.clientY - fig.top + 14) + "px";
    });
  });

  // ---------------------------------------------------------------- wiring

  let pending = 0;
  const rerunSoon = () => { syncControls(); clearTimeout(pending); pending = setTimeout(start, 120); };
  document.querySelectorAll('input[name="dev"]').forEach((el) => el.addEventListener("change", start));
  $("tick").addEventListener("input", rerunSoon);
  $("err").addEventListener("input", rerunSoon);
  $("grid").addEventListener("change", start);
  $("run").addEventListener("click", start);
  $("showpred").addEventListener("change", drawAll);
  $("showsamp").addEventListener("change", drawAll);
  window.addEventListener("resize", drawAll);
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawAll);

  // A link can choose the receiver: #dev=16x-3vote&tick=8&err=1.5&grid=coarse
  try {
    const q = new URLSearchParams(location.hash.slice(1));
    const dev = q.get("dev");
    const radio = dev && document.querySelector(`input[name="dev"][value="${CSS.escape(dev)}"]`);
    if (radio) { radio.checked = true; syncControls(); }
    if (q.get("tick")) $("tick").value = q.get("tick");
    if (q.get("err")) $("err").value = q.get("err");
    if (q.get("grid") in GRIDS) $("grid").value = q.get("grid");
    if (q.get("samples") === "1") $("showsamp").checked = true;
  } catch (e) { /* no hash: the defaults */ }

  start();
})();
