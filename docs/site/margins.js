// Margin wires (owner, review round 5): decoration only. In the empty page margins of the plainer pages, thin circuit
// traces pop in at a point, grow and fork outward in right-angle runs with a via at each bend, then fade, as the page
// scrolls. Each trace belongs to a place in the document and is a pure function of the scroll position: nothing runs
// while the page is still. Off under reduced motion, in print, and when the margins are narrow (report.css hides them
// below 1200 px). Two canvases, one per side, pointer-events none, never over the text column.
(function () {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const main = document.querySelector("main");
  if (!main || !main.getContext && !document.createElement("canvas").getContext) return;
  const COLOURS = ["#FFAA55", "#FF7AC8", "#C9A0FF", "#7FB2FF"], G = 10, GAP = 20, MIN = 64, EVERY = 420;
  const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const sides = ["left", "right"].map(side => {
    const c = document.createElement("canvas");
    c.className = "margin-wires"; c.setAttribute("aria-hidden", "true"); c.style[side] = "0";
    document.body.appendChild(c);
    return { side, c, ctx: c.getContext("2d"), w: 0, traces: [] };
  });
  let dpr = 1, queued = false;

  // One trace: branches of right-angle runs on a grid. Each segment knows how far along the growth it starts.
  function grow(r, cols, rows) {
    const segs = [], used = new Set(), key = (x, y) => x + "," + y;
    let end = 0;
    const walk = (x, y, dir, t, depth) => {
      for (let n = 0; n < 5 - depth && segs.length < 26; n++) {
        const len = 2 + Math.floor(r() * 5), dx = [1, 0, -1, 0][dir], dy = [0, 1, 0, -1][dir];
        let k = 0;
        while (k < len) {
          const nx = x + dx * (k + 1), ny = y + dy * (k + 1);
          if (nx < 0 || nx > cols || Math.abs(ny) > rows || used.has(key(nx, ny))) break;
          used.add(key(nx, ny)); k++;
        }
        if (!k) { dir = (dir + (r() < 0.5 ? 1 : 3)) % 4; continue; }
        segs.push({ x, y, dx, dy, len: k, t });
        x += dx * k; y += dy * k; t += k; end = Math.max(end, t);
        if (depth < 3 && r() < 0.55) walk(x, y, (dir + (r() < 0.5 ? 1 : 3)) % 4, t, depth + 1);   // a fork at the bend
        dir = (dir + (r() < 0.5 ? 1 : 3)) % 4;
      }
    };
    const x0 = Math.floor(r() * (cols + 1));
    used.add(key(x0, 0));
    walk(x0, 0, Math.floor(r() * 4), 0, 0);
    if (r() < 0.7) walk(x0, 0, Math.floor(r() * 4), 0, 1);
    return { segs, end: end || 1 };
  }

  function layout() {
    const m = main.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    const docH = document.documentElement.scrollHeight;
    sides.forEach((s, i) => {
      const room = Math.floor((s.side === "left" ? m.left : innerWidth - m.right) - GAP);
      s.w = room >= MIN && innerWidth >= 1200 ? Math.min(room, 220) : 0;
      s.c.style.display = s.w ? "" : "none";
      if (!s.w) return;
      s.c.style.width = s.w + "px";
      s.c.width = s.w * dpr; s.c.height = innerHeight * dpr;
      // sporadic: uneven gaps, the two sides out of step
      s.traces = [];
      const r = rng(7 + 31 * i);
      for (let y = 500 + 210 * i + r() * 200; y < docH - 300; y += EVERY * (0.6 + r() * 1.1)) {
        const t = grow(r, Math.floor((s.w - 12) / G), 12);
        t.y = y; t.colour = COLOURS[Math.floor(r() * COLOURS.length)];
        s.traces.push(t);
      }
    });
    draw();
  }

  function draw() {
    queued = false;
    const top = scrollY, H = innerHeight;
    for (const s of sides) {
      if (!s.w) continue;
      const g = s.ctx;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, s.w, H);
      for (const t of s.traces) {
        const y0 = t.y - top;
        if (y0 < -140 || y0 > H + 140) continue;
        const p = (H * 0.86 - y0) / (H * 0.74);          // 0 as it enters near the bottom, 1 near the top
        if (p <= 0 || p >= 1) continue;
        const reach = t.end * Math.min(1, p / 0.55), alpha = 0.34 * Math.min(1, p / 0.04) * (p < 0.66 ? 1 : (1 - p) / 0.34);
        g.globalAlpha = alpha; g.strokeStyle = g.fillStyle = t.colour; g.lineWidth = 1.5;
        g.shadowColor = t.colour; g.shadowBlur = 6;
        const X = x => 6 + x * G, Y = y => Math.round(y0) + y * G;
        g.beginPath();
        for (const q of t.segs) {
          const n = Math.min(q.len, reach - q.t);
          if (n <= 0) continue;
          g.moveTo(X(q.x), Y(q.y)); g.lineTo(X(q.x + q.dx * n), Y(q.y + q.dy * n));
        }
        g.stroke();
        g.shadowBlur = 0;
        g.fillRect(X(t.segs[0] ? t.segs[0].x : 0) - 2.5, Y(0) - 2.5, 5, 5);   // where it popped in
        for (const q of t.segs) {                                             // a via at each bend reached
          if (reach < q.t + q.len) continue;
          const x = X(q.x + q.dx * q.len), y = Y(q.y + q.dy * q.len);
          g.clearRect(x - 2, y - 2, 4, 4); g.strokeRect(x - 2, y - 2, 4, 4);
        }
      }
      g.globalAlpha = 1;
    }
  }
  const ask = () => { if (!queued) { queued = true; requestAnimationFrame(draw); } };
  addEventListener("scroll", ask, { passive: true });
  addEventListener("resize", layout);
  addEventListener("load", layout);
  layout();
})();
