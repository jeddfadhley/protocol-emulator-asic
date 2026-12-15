// Scroll sections (scrolly.py): a pinned stage whose drawing follows the scroll position. No scroll hijacking, no library.
// f runs from 0 to the number of steps while the section's track scrolls past. Every element with data-k lists keyframes
// against f: "o" opacity, "x"/"y" shift, "sx"/"sy" horizontal and vertical scale, "w" windows where it is visible, "n" a number as text,
// "c" the point from which it has the class "on". A section with data-pre="end" shows its final state until it pins.
// data-min="f" keeps f at or above that value, so the stage opens with its first step drawn, never empty.
// data-holds="at:len,..." adds stretches of scroll (len steps each) during which f stays at "at": pauses, not scroll-jacking.
// Only opacity and transform change per frame. Without this script, under reduced motion, in print, or when the window is
// too short to hold the pinned block, the section's static figure shows instead (scrolly.css).
(function () {
  const secs = [...document.querySelectorAll(".scrolly")];
  if (!secs.length) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const mast = document.querySelector(".mast");
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  function parse(el) {
    return el.dataset.k.split(";").map(part => {
      const [p, ...kv] = part.trim().split(/\s+/);
      return { p, k: kv.map(s => s.split(":").map(Number)) };
    });
  }
  function at(k, f) {
    if (f <= k[0][0]) return k[0][1];
    for (let i = 1; i < k.length; i++) if (f < k[i][0]) { const a = k[i - 1], b = k[i]; return a[1] + (b[1] - a[1]) * (f - a[0]) / (b[0] - a[0]); }
    return k[k.length - 1][1];
  }
  const S = secs.map(sec => ({
    sec, pre: sec.dataset.pre === "end", min: +(sec.dataset.min || 0),
    holds: (sec.dataset.holds || "").split(",").filter(Boolean).map(h => h.split(":").map(Number)), pin: sec.querySelector(".sc-pin"), track: sec.querySelector(".sc-track"), n: +sec.dataset.steps, top: 0, last: -1,
    caps: [...sec.querySelectorAll(".sc-cap")], pips: [...sec.querySelectorAll(".sc-pips li")],
    items: [...sec.querySelectorAll("[data-k]")].map(el => ({ el, tr: parse(el), svg: el.ownerSVGElement, d: +(el.dataset.d || 0), unit: 1, text: null })),
  }));

  // Whether a stage pins is decided against a stable window height. A phone browser's toolbar sliding away fires resize
  // with a slightly different height; re-deciding then would add or remove a track thousands of pixels tall under the
  // reader's finger. So: a change of height alone under 150 px is ignored, the tallest height seen at this width is the
  // one measured against, and a stage that pins keeps pinning until it misses by more than 40 px (and the reverse).
  let seenW = 0, seenH = 0;
  function layout(force) {
    const turned = innerWidth !== seenW;
    if (!force && !turned && Math.abs(innerHeight - seenH) < 150) return false;
    seenH = turned || force === "reset" ? innerHeight : Math.max(seenH, innerHeight);
    seenW = innerWidth;
    const m = mast ? mast.getBoundingClientRect().height : 0, tight = innerWidth <= 640 ? 6 : 16;
    for (const s of S) {
      const was = s.live;
      s.sec.classList.remove("sc-off");
      const h = s.pin.offsetHeight, room = seenH - m, slack = was === undefined ? 0 : was ? 40 : -40;
      s.live = !reduce.matches && h > 0 && h <= room - tight + slack;
      s.sec.classList.toggle("sc-off", !s.live);
      // Phones pin the stage just under the header, not centred: centring left a blank band above it (site review, 15 Dec).
      s.top = Math.round(m + (innerWidth <= 640 ? tight - 4 : Math.max(tight - 4, (room - h) / 2)));
      s.sec.style.setProperty("--sc-top", s.top + "px");
      // one SVG unit in device pixels, so shifts can land on whole pixels; a hidden copy (width 0) is skipped by render
      const widths = new Map();
      for (const it of s.items) {
        if (it.svg && !widths.has(it.svg)) widths.set(it.svg, it.svg.getBoundingClientRect().width);
        const w = it.svg ? widths.get(it.svg) : 0;
        it.shown = !it.svg || w > 0;
        it.unit = w ? w / it.svg.viewBox.baseVal.width * (devicePixelRatio || 1) : (devicePixelRatio || 1);
      }
      s.last = -1; s.step = undefined;
      for (const it of s.items) it.o = it.t = undefined;   // rewrite every style after a layout change
    }
    return true;
  }

  function render() {
    for (const s of S) {
      if (!s.live) continue;
      const r = s.sec.getBoundingClientRect();
      if (r.bottom < -200 || r.top > innerHeight + 200) continue;
      // u runs over the steps plus the holds; a hold is a stretch of scroll that leaves f where it is
      let f = (s.n + s.holds.reduce((a, h) => a + h[1], 0)) * clamp((s.top - r.top) / s.track.offsetHeight, 0, 1);
      for (const [a, len] of s.holds) { if (f <= a) break; if (f <= a + len) { f = a; break; } f -= len; }
      if (f < s.min) f = s.min;       // data-min: the stage opens with its first step drawn
      if (s.pre && f <= 0) f = s.n;   // data-pre="end": the final state until the scroll moment starts
      if (f === s.last) continue;
      s.last = f;
      for (const it of s.items) {
        if (!it.shown) continue;
        let x = 0, y = 0, sx = 1, sy = 1, moved = false;
        for (const { p, k } of it.tr) {
          // writes only on change: an unchanged value still costs a style pass on some browsers
          if (p === "o" || p === "w") { const o = p === "o" ? at(k, f) : (k.some(([a, b]) => f >= a && f < b) ? 1 : 0); if (o !== it.o) it.el.style.opacity = it.o = o; }
          else if (p === "c") { const on = f >= k[0][0]; if (on !== it.on) it.el.classList.toggle("on", it.on = on); }
          else if (p === "n") { const v = at(k, f).toFixed(it.d); if (v !== it.text) it.el.textContent = it.text = v; }
          else { moved = true; const v = at(k, f); if (p === "x") x = v; else if (p === "y") y = v; else if (p === "sx") sx = v; else sy = v; }
        }
        if (moved) { const t = `translate(${Math.round(x * it.unit) / it.unit}px,${Math.round(y * it.unit) / it.unit}px)` + (sx !== 1 || sy !== 1 ? ` scale(${sx},${sy})` : ""); if (t !== it.t) it.el.style.transform = it.t = t; }
      }
      const step = Math.min(s.n - 1, Math.floor(f));
      if (step !== s.step) { s.step = step; s.caps.forEach((c, i) => c.classList.toggle("on", i === step)); s.pips.forEach((c, i) => c.classList.toggle("on", i <= step)); }
    }
  }
  let queued = false;
  const ask = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; render(); }); } };
  const again = force => { if (layout(force)) ask(); };
  addEventListener("scroll", ask, { passive: true });
  addEventListener("resize", () => again());
  addEventListener("orientationchange", () => again("reset"));
  addEventListener("load", () => again(true));            // content that changes the stage's height has arrived
  reduce.addEventListener?.("change", () => again(true));
  document.fonts?.ready.then(() => again(true));
  layout(true);
  render();
})();
