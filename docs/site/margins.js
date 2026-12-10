// Margin wires (owner, review rounds 5 and 6): decoration only, on the plainer pages. As the reader scrolls, a thin
// circuit trace now and then pops in at a point in an empty side margin, sprawls outward in right-angle runs that fork,
// with a via at each bend, and fades away. Where, when, how branchy, how long and which colours differ by page (a hash of
// its path sets the page's character) and by load (Math.random). The two margins are independent. Frames are drawn only
// while a trace is alive; nothing runs while the page is still. Off under reduced motion, in print, and when the
// margins are narrow (report.css hides the canvases below 1200 px). Pointer-events none, never over the text column.
(function () {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const main = document.querySelector("main");
  if (!main) return;
  const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  let hash = 2166136261;
  for (const ch of location.pathname) hash = Math.imul(hash ^ ch.charCodeAt(0), 16777619);
  // The page's character, the same on every visit to this page: its colours, and how its traces grow.
  const page = rng(hash), ALL = ["#FFAA55", "#FF7AC8", "#C9A0FF", "#7FB2FF"];
  const lead = Math.floor(page() * 4), second = (lead + 1 + Math.floor(page() * 3)) % 4;
  const COLOURS = [ALL[lead], ALL[lead], ALL[lead], ALL[second], ALL[second], ALL[Math.floor(page() * 4)]];
  const FORK = 0.3 + page() * 0.45, SEGS = 10 + Math.floor(page() * 22), RUN = 2 + Math.floor(page() * 5),
        G = 8 + Math.floor(page() * 3) * 2, PACE = 0.7 + page() * 0.9, EVERY = 260 + page() * 420;
  const r = rng(hash ^ Math.floor(Math.random() * 0x7fffffff));    // this load
  const GAP = 20, MIN = 64, LIVE = 3;
  const sides = ["left", "right"].map(side => {
    const c = document.createElement("canvas");
    c.className = "margin-wires"; c.setAttribute("aria-hidden", "true"); c.style[side] = "0";
    document.body.appendChild(c);
    return { side, c, ctx: c.getContext("2d"), w: 0, traces: [], due: 80 + r() * EVERY };
  });
  let dpr = 1, running = false, lastY = scrollY;

  // One trace: branches of right-angle runs on a grid. Each segment knows how far along the growth it starts.
  function grow(cols, rows) {
    const segs = [], used = new Set(), key = (x, y) => x + "," + y;
    const limit = Math.max(5, Math.round(SEGS * (0.5 + r()))), fork = FORK * (0.6 + r() * 0.8);
    let end = 0;
    const walk = (x, y, dir, t, depth) => {
      for (let n = 0; n < 6 - depth && segs.length < limit; n++) {
        const len = 1 + Math.floor(r() * (RUN + 2)), dx = [1, 0, -1, 0][dir], dy = [0, 1, 0, -1][dir];
        let k = 0;
        while (k < len) {
          const nx = x + dx * (k + 1), ny = y + dy * (k + 1);
          if (nx < 0 || nx > cols || Math.abs(ny) > rows || used.has(key(nx, ny))) break;
          used.add(key(nx, ny)); k++;
        }
        if (!k) { dir = (dir + (r() < 0.5 ? 1 : 3)) % 4; continue; }
        segs.push({ x, y, dx, dy, len: k, t });
        x += dx * k; y += dy * k; t += k; end = Math.max(end, t);
        if (depth < 3 && r() < fork) walk(x, y, (dir + (r() < 0.5 ? 1 : 3)) % 4, t, depth + 1);   // a fork at the bend
        dir = (dir + (r() < 0.5 ? 1 : 3)) % 4;
      }
    };
    const x0 = Math.floor(r() * (cols + 1));
    used.add(key(x0, 0));
    const arms = 1 + Math.floor(r() * 3), first = Math.floor(r() * 4);
    for (let a = 0; a < arms; a++) walk(x0, 0, (first + a) % 4, 0, a ? 1 : 0);
    return { segs, end: end || 1, x0 };
  }

  // Easter egg (owner, round 7): rarely, and at most once a page view, the wires spell the chip's name, in the same
  // right-angle runs with a via at each corner. Down the margin, or across it when it is wide enough. More likely near
  // the references or sources heading (the footer on pages without one). Each letter is polylines on a 2 by 4 grid.
  const LETTERS = { C: [[2, 0, 0, 0, 0, 4, 2, 4]], H: [[0, 0, 0, 4], [0, 2, 2, 2], [2, 0, 2, 4]],
    R: [[0, 4, 0, 0, 2, 0, 2, 2, 0, 2], [1, 2, 1, 3, 2, 3, 2, 4]], O: [[0, 0, 2, 0, 2, 4, 0, 4, 0, 0]],
    N: [[0, 4, 0, 0], [0, 1, 1, 1, 1, 3, 2, 3], [2, 4, 2, 0]], I: [[0, 0, 2, 0], [1, 0, 1, 4], [0, 4, 2, 4]],
    U: [[0, 0, 0, 4, 2, 4, 2, 0]], M: [[0, 4, 0, 0, 2, 0, 2, 4], [1, 0, 1, 2]] };
  const WORD = "CHRONIUM", U = 9;
  let spelled = false;
  const target = [...document.querySelectorAll("main h2, main h3")].find(h => /references|sources/i.test(h.textContent))
              || document.querySelector("footer, .foot");
  function nearTarget() {
    if (!target) return false;
    const t = target.getBoundingClientRect();
    return t.top < innerHeight * 1.5 && t.bottom > -innerHeight * 0.5;
  }
  function spell(s, now) {
    const across = s.w >= WORD.length * 3 * U + 12, tall = (WORD.length * 6 - 2) * U;
    if (!across && tall > innerHeight * 0.8) return false;
    const segs = [];
    let end = 0;
    [...WORD].forEach((ch, i) => {
      const ox = across ? i * 3 : 0, oy = across ? 0 : i * 6;
      let t = i * 3;                                   // the letters start one after another and grow together
      for (const line of LETTERS[ch]) {
        for (let k = 0; k + 3 < line.length; k += 2) {
          const dx = Math.sign(line[k + 2] - line[k]), dy = Math.sign(line[k + 3] - line[k + 1]);
          const len = Math.abs(line[k + 2] - line[k]) + Math.abs(line[k + 3] - line[k + 1]);
          segs.push({ x: ox + line[k], y: oy + line[k + 1], dx, dy, len, t });
          t += len; end = Math.max(end, t);
        }
      }
    });
    const pad = across ? (s.w - (WORD.length * 3 - 1) * U) / 2 : (s.w - 2 * U) / 2;
    s.traces.push({ segs, end, g: U, pad, x0: segs[0].x, dot: segs[0].y, tall: across ? 4 * U : tall,
      y: scrollY + (across ? innerHeight * (0.3 + r() * 0.4) : (innerHeight - tall) / 2), colour: COLOURS[0],
      born: now, growMs: 1900, holdMs: 1500, fadeMs: 900 });
    return true;
  }

  function layout() {
    const m = main.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    for (const s of sides) {
      const room = Math.floor((s.side === "left" ? m.left : innerWidth - m.right) - GAP);
      s.w = room >= MIN && innerWidth >= 1200 ? Math.min(room, 220) : 0;
      s.c.style.display = s.w ? "" : "none";
      if (!s.w) { s.traces = []; continue; }
      s.c.style.width = s.w + "px";
      s.c.width = s.w * dpr; s.c.height = innerHeight * dpr;
    }
    start();
  }

  function spawn(s, now) {
    const t = grow(Math.floor((s.w - 12) / G), 6 + Math.floor(r() * 10));
    t.y = scrollY + innerHeight * (0.12 + r() * 0.76);     // a place in the document: it scrolls with the page
    t.colour = COLOURS[Math.floor(r() * COLOURS.length)];
    t.born = now; t.growMs = (500 + t.end * 28) * PACE * (0.7 + r() * 0.6); t.holdMs = 300 + r() * 900; t.fadeMs = 600 + r() * 700;
    s.traces.push(t);
  }

  function frame(now) {
    const top = scrollY, H = innerHeight;
    let alive = false;
    for (const s of sides) {
      if (!s.w) continue;
      const g = s.ctx;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, s.w, H);
      s.traces = s.traces.filter(t => now - t.born < t.growMs + t.holdMs + t.fadeMs);
      for (const t of s.traces) {
        alive = true;
        const age = now - t.born, y0 = Math.round(t.y - top);
        if (y0 < -200 - (t.tall || 0) || y0 > H + 200) continue;
        const reach = t.end * Math.min(1, age / t.growMs), gone = age - t.growMs - t.holdMs;
        g.globalAlpha = 0.36 * Math.min(1, age / 90) * (gone > 0 ? 1 - gone / t.fadeMs : 1);
        g.strokeStyle = g.fillStyle = t.colour; g.lineWidth = 1.5;
        g.shadowColor = t.colour; g.shadowBlur = 6;
        const step = t.g || G, left = t.pad || 6, X = x => left + x * step, Y = y => y0 + y * step;
        g.beginPath();
        for (const q of t.segs) {
          const n = Math.min(q.len, reach - q.t);
          if (n <= 0) continue;
          g.moveTo(X(q.x), Y(q.y)); g.lineTo(X(q.x + q.dx * n), Y(q.y + q.dy * n));
        }
        g.stroke();
        g.shadowBlur = 0;
        g.fillRect(X(t.x0) - 2.5, Y(t.dot || 0) - 2.5, 5, 5);                 // the point it popped in at
        for (const q of t.segs) {                                    // a via at each bend reached
          if (reach < q.t + q.len) continue;
          const x = X(q.x + q.dx * q.len), y = Y(q.y + q.dy * q.len);
          g.clearRect(x - 2, y - 2, 4, 4); g.strokeRect(x - 2, y - 2, 4, 4);
        }
      }
      g.globalAlpha = 1;
    }
    running = alive;
    if (alive) requestAnimationFrame(frame);
  }
  const start = () => { if (!running) { running = true; requestAnimationFrame(frame); } };

  // Sporadic: each margin waits for its own random stretch of scrolling, then one trace pops in.
  addEventListener("scroll", () => {
    const moved = Math.abs(scrollY - lastY);
    lastY = scrollY;
    for (const s of sides) {
      if (!s.w) continue;
      s.due -= moved;
      if (s.due > 0) continue;
      s.due = EVERY * (0.35 + r() * 1.5);
      if (s.traces.length >= LIVE) continue;
      launch(s, nearTarget() ? 1 / 3 : 1 / 16);
    }
  }, { passive: true });
  function launch(s, chance) {
    if (!spelled && r() < chance && spell(s, performance.now())) spelled = true;
    else spawn(s, performance.now());
    start();
  }
  // A page too short to scroll (Reference) has no scrolling to spawn from: there each margin spawns on its own gentle
  // timer, about as often as a reader scrolling slowly would, and only while the tab is visible.
  for (const s of sides) {
    const tick = () => {
      const still = document.documentElement.scrollHeight <= innerHeight + 40;
      if (still && s.w && !document.hidden && s.traces.length < LIVE) launch(s, 1 / 16);
      setTimeout(tick, 2200 + r() * 3800);
    };
    setTimeout(tick, 900 + r() * 2500);
  }
  addEventListener("resize", layout);
  layout();
})();
