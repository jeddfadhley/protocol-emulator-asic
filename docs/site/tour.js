// Layout tour: the sticky stage follows the scroll. Each still is a zoom of the first (same camera rotation),
// so the camera is a rectangle in the first still's pixels, interpolated between stops. No scroll hijacking.
(function () {
  const root = document.getElementById("tour");
  if (!root) return;
  const cam = JSON.parse(document.getElementById("tour-cam").textContent);
  const stage = root.querySelector(".stage"), world = root.querySelector(".world");
  const steps = [...root.querySelectorAll(".step")];
  const imgs = [...world.querySelectorAll("img.still")];
  const groups = [...world.querySelectorAll("g.ov")], dim = world.querySelector(".dim");
  const W = cam.w, H = cam.h, s0 = cam.stills[0].s, o0 = cam.stills[0].o;
  // Where each still sits in the first still's pixels: scale m, top-left corner.
  const rect = cam.stills.map(s => { const m = s0 / s.s; return { m, x: o0[0] - m * s.o[0], y: o0[1] - m * s.o[1] }; });
  imgs.forEach((im, k) => Object.assign(im.style, { left: rect[k].x + "px", top: rect[k].y + "px", width: W * rect[k].m + "px", height: H * rect[k].m + "px" }));
  const still = steps.map(s => +s.dataset.still), ov = steps.map(s => +s.dataset.ov);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const smooth = t => t * t * (3 - 2 * t);
  const lerp = (a, b, t) => a + (b - a) * t;
  const centre = k => [rect[k].x + rect[k].m * W / 2, rect[k].y + rect[k].m * H / 2];

  const mast = document.querySelector(".mast");
  const fitMast = () => mast && root.style.setProperty("--mast", mast.getBoundingClientRect().height + "px");
  fitMast();

  function progress() {
    // The stop whose card crosses the focus line: the middle of the screen below the stage on phones,
    // 55% of the screen height beside it on wide screens.
    const sr = stage.getBoundingClientRect(), side = sr.left > 0 || innerWidth > 860;
    const focus = side ? innerHeight * 0.55 : sr.bottom + (innerHeight - sr.bottom) * 0.5;
    const c = steps.map(s => { const r = s.getBoundingClientRect(); return r.top + r.height / 2; });
    if (focus <= c[0]) return 0;
    for (let i = 0; i < c.length - 1; i++) if (focus < c[i + 1]) return i + (focus - c[i]) / (c[i + 1] - c[i]);
    return c.length - 1;
  }

  function render() {
    let f = progress();
    if (reduce.matches) f = Math.round(f);               // reduced motion: jump between stops, no tween
    const i = Math.floor(f), j = Math.min(i + 1, steps.length - 1);
    const t = smooth(clamp((f - i - 0.2) / 0.6, 0, 1));  // rest at each stop, move between them
    const a = still[i], b = still[j];
    const m = Math.exp(lerp(Math.log(rect[a].m), Math.log(rect[b].m), t));
    const [ax, ay] = centre(a), [bx, by] = centre(b);
    const cx = lerp(ax, bx, t), cy = lerp(ay, by, t);
    const sw = stage.clientWidth, sh = stage.clientHeight, dpr = devicePixelRatio || 1;
    // one render pixel = a whole number of screen pixels (nearest; the stage background fills any thin edge)
    const S = Math.max(1, Math.round(Math.max(sw / W, sh / H) * dpr)) / dpr / m;
    // whole device pixels: no layer resampling between frames, so the pixel art stays square
    const snap = v => Math.round(v * dpr) / dpr;
    world.style.transform = `translate(${snap(sw / 2 - S * cx)}px,${snap(sh / 2 - S * cy)}px) scale(${S})`;
    const fade = smooth(clamp((t - 0.35) / 0.5, 0, 1));
    imgs.forEach((im, k) => { im.style.opacity = k === 0 ? 1 : k === b && k === a ? 1 : k === b ? fade : k === a ? 1 - fade : 0; });
    groups.forEach((g, k) => { g.style.opacity = k === i ? 1 - t : k === j ? t : 0; });
    dim.style.opacity = 0.55 * lerp(ov[i], ov[j], t);
    steps.forEach((s, k) => s.classList.toggle("on", k === Math.round(f)));
  }
  let queued = false;
  const ask = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; render(); }); } };
  addEventListener("scroll", ask, { passive: true });
  addEventListener("resize", () => { fitMast(); ask(); });
  reduce.addEventListener?.("change", ask);
  render();
})();
