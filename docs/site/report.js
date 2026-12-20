"use strict";

function serialPlayground() {
  const form = document.getElementById("byte-form");
  if (!form) return;
  const example = PEMU_PLAY.EXAMPLES.find(item => item.id === "uart");
  const pin = example.pins[0][0];
  function simulate(value) {
    const inputs = {text: String.fromCharCode(value)};
    const session = new PEMU_PLAY.Session(example,
      example.engines.map(engine => PEMU_DATA.programs[engine.prog]),
      example.engines.map(engine => engine.cfg), inputs);
    session.run(example.clocks(inputs));
    const frame = example.decode(session).marks[0];
    return {trace: session.trace, frame, received: session.received[1][0]};
  }
  const baseline = simulate(0x50);
  const hex = byte => "0x" + byte.toString(16).toUpperCase().padStart(2, "0");
  // Same drawing as uart_figure() in components.py: a shared ruler in engine ticks, start edge at tick 1.
  const C = {bg: "#1C1920", ink: "#E9E7EC", dim: "#ABA6B2", guide: "#4A4452", s: ["#FFAA55", "#FF7AC8"]};
  function ticks({trace, frame}) {
    const perBit = (frame.end - frame.start) / 10, perTick = perBit / 8;
    const edges = trace.edges(pin).filter(([clock]) => clock >= frame.start - perBit / 2 && clock <= frame.end);
    const origin = edges.length ? edges[0][0] : frame.start;
    return {perBit, perTick, edges: edges.map(([clock]) => 1 + (clock - origin) / perTick)};
  }
  function run(event) {
    if (event) event.preventDefault();
    const current = simulate(parseInt(form.elements.byte.value, 16));
    const rows = [ticks(baseline), ticks(current)];
    const narrow = document.getElementById("wave").clientWidth < 560;  // phones: fewer, larger labels
    const W = narrow ? 400 : 760, H = narrow ? 236 : 204, L = narrow ? 74 : 96, R = narrow ? 392 : 736, T0 = -3, T1 = 81, F = narrow ? 21 : 14;
    const x = t => (L + (R - L) * (t - T0) / (T1 - T0)).toFixed(1);
    const union = [...new Set(rows.flatMap(r => r.edges))].sort((p, q) => p - q);
    const names = ["S", "0", "1", "2", "3", "4", "5", "6", "7", "P"];
    let s = '<rect width="' + W + '" height="' + H + '" fill="' + C.bg + '"/>';
    for (let i = 0; i < 11; i++) {
      const t = 1 + 8 * i;
      s += '<path d="M' + x(t) + ' 28V150" stroke="' + C.guide + '" stroke-dasharray="2 4"/>' + (narrow && i % 2 ? '' : '<text x="' + x(t) + '" y="' + (narrow ? 178 : 172) + '" text-anchor="middle">' + t + '</text>');
      if (i < 10) s += '<text x="' + x(t + 4) + '" y="20" text-anchor="middle" fill="' + C.dim + '">' + names[i] + '</text>';
    }
    s += '<text x="' + (L - 14) + '" y="' + (narrow ? 178 : 172) + '" text-anchor="end" fill="' + C.dim + '">tick</text><text x="' + (L - 14) + '" y="20" text-anchor="end" fill="' + C.dim + '">bit</text>';
    s += '<path d="M' + L + ' 154H' + R + '" stroke="' + C.dim + '"/>';
    for (let t = 0; t <= T1; t++) s += '<path d="M' + x(t) + ' 154v' + ((t - 1) % 8 === 0 ? 6 : 3) + '" stroke="' + C.dim + '"/>';
    [baseline, current].forEach((result, k) => {
      const top = 38 + 62 * k, hi = top, lo = top + 40, own = new Set(rows[k].edges);
      let level = 1, path = "M" + L + " " + hi;
      for (const t of rows[k].edges) { level ^= 1; path += "H" + x(t) + "V" + (level ? hi : lo); }
      s += '<path d="' + path + 'H' + R + '" fill="none" stroke="' + C.s[k] + '" stroke-width="3"/>' +
        '<text x="' + (narrow ? 4 : 14) + '" y="' + (top + 22) + '" font-weight="bold" font-size="' + (narrow ? 22 : 17) + '">' + hex(result.received) + '</text>' +
        '<rect x="' + (narrow ? 4 : 14) + '" y="' + (top + 30) + '" width="26" height="4" fill="' + C.s[k] + '"/>';
      level = 1;
      for (const t of union) {
        if (own.has(t)) { level ^= 1; continue; }
        s += '<rect x="' + (x(t) - 5).toFixed(1) + '" y="' + ((level ? hi : lo) - 5) + '" width="10" height="10" fill="' + C.bg + '" stroke="' + C.s[k] + '" stroke-width="2"/>';
      }
    });
    s += narrow ? '<rect x="4" y="206" width="12" height="12" fill="' + C.bg + '" stroke="' + C.ink + '" stroke-width="2"/>' +
      '<text x="24" y="218" font-size="17" fill="' + C.dim + '">edge only in the other trace</text>'
      : '<rect x="' + L + '" y="186" width="10" height="10" fill="' + C.bg + '" stroke="' + C.ink + '" stroke-width="2"/>' +
      '<text x="' + (L + 18) + '" y="196" fill="' + C.dim + '">no edge in this trace; the other trace has one at the same tick</text>';
    document.getElementById("wave").innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" shape-rendering="crispEdges" aria-label="UART pin traces for ' +
      hex(baseline.received) + ' and ' + hex(current.received) + ' on one tick ruler" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="' + F + '" fill="' + C.ink + '">' + s + '</svg>';
    const all = rows.flatMap(r => r.edges), off = all.filter(t => (t - 1) % 8 !== 0).length;
    document.getElementById("received").textContent = "Browser model: engine 1 received " + hex(current.received) + " · " + rows[1].perBit +
      " clocks per bit · " + rows[1].perTick + " clocks per tick · " + off + " of " + all.length + " edges off the 8-tick grid";
  }
  run();
  form.addEventListener("submit", run);
  form.hidden = false;
}

function mediaPlayer(media) {
  const controls = document.createElement("div");
  controls.className = "player";
  const button = document.createElement("button");
  button.type = "button";
  const seek = document.createElement("input");
  seek.type = "range";
  seek.min = 0;
  seek.step = 0.1;
  seek.value = 0;
  seek.setAttribute("aria-label", "Playback position");
  const time = document.createElement("span");
  const title = media.getAttribute("aria-label");
  const frames = Number(media.dataset.frames || 0);
  function stamp(seconds) {
    const whole = Math.floor(seconds || 0);
    return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
  }
  function position(duration) {
    if (frames && duration) return "frame " + Math.min(frames, 1 + Math.floor(media.currentTime / duration * frames)) + " / " + frames;
    return duration ? stamp(media.currentTime) + " / " + stamp(duration) : stamp(media.currentTime);
  }
  function update() {
    button.textContent = media.paused ? "Play" : "Pause";
    button.setAttribute("aria-label", button.textContent + " " + title);
    const duration = Number.isFinite(media.duration) ? media.duration : 0;
    seek.disabled = !duration;
    seek.max = duration;
    seek.value = media.currentTime;
    seek.style.setProperty("--played", (duration ? media.currentTime / duration * 100 : 0) + "%");
    time.textContent = position(duration);
    seek.setAttribute("aria-valuetext", time.textContent);
  }
  button.addEventListener("click", async () => {
    if (!media.paused) return media.pause();
    document.querySelectorAll("audio,video").forEach(other => { if (other !== media) other.pause(); });
    try { await media.play(); } catch { time.textContent = "Playback unavailable"; }
  });
  seek.addEventListener("input", () => { media.currentTime = Number(seek.value); });
  for (const event of ["loadedmetadata", "durationchange", "play", "pause", "ended", "timeupdate"]) media.addEventListener(event, update);
  controls.append(button, seek, time);
  media.after(controls);
  media.controls = false;
  if (media.tagName === "AUDIO") media.hidden = true;
  update();
}

serialPlayground();
document.querySelectorAll(".media audio, .media video, .listen audio, .listen-mini audio, .board-media video").forEach(mediaPlayer);
// Muted looping clips start on their own unless the reader asked for reduced motion; the poster stays otherwise.
const still = matchMedia("(prefers-reduced-motion: reduce)");
document.querySelectorAll("video[data-autoloop]").forEach(video => {
  // A loop starts when it comes into view and stops when it leaves, so a clip below the fold costs nothing until it is
  // seen. With data saving on, the poster stays until the reader asks (the layout loop plays on a click).
  const saving = navigator.connection && navigator.connection.saveData;
  let userPaused = false;
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(seen => {
      const inView = seen[seen.length - 1].isIntersecting;
      if (inView && !userPaused && !still.matches && !saving) video.play().catch(() => {});
      else if (!inView && !video.paused) video.pause();
    }, { rootMargin: "200px" }).observe(video);
  } else if (!still.matches && !saving) video.play().catch(() => {});
  still.addEventListener("change", () => { if (still.matches) video.pause(); });
  if (!("toggle" in video.dataset)) return;
  // The layout loop has no visible controls: a click, Enter or Space on it pauses or plays.
  const title = video.getAttribute("aria-label") || "layout animation";
  const label = () => video.setAttribute("aria-label", (video.paused ? "Play " : "Pause ") + title);
  const toggle = () => {
    userPaused = !video.paused;
    if (userPaused) video.pause();
    else video.play().catch(() => {});
  };
  video.tabIndex = 0;
  video.setAttribute("role", "button");
  video.addEventListener("click", toggle);
  video.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); } });
  video.addEventListener("play", label);
  video.addEventListener("pause", label);
  label();
});
// Landing hero: the layout turntable. The poster stays for reduced motion and without JS; a click, Enter or Space pauses.
document.querySelectorAll("[data-spin]").forEach(box => {
  if (still.matches) return;
  const base = box.dataset.spin;
  const video = document.createElement("video");
  Object.assign(video, {muted: true, loop: true, playsInline: true, preload: "auto", poster: base + "-poster.png"});
  video.setAttribute("muted", ""); video.setAttribute("aria-hidden", "true");
  for (const [ext, type] of [["webm", "video/webm"], ["mp4", "video/mp4"]]) {
    const source = document.createElement("source"); source.src = base + "." + ext; source.type = type; video.append(source);
  }
  box.append(video);
  box.setAttribute("role", "button"); box.tabIndex = 0;
  const label = () => box.setAttribute("aria-label", (video.paused ? "Play" : "Pause") + " the turning layout");
  const toggle = () => { if (video.paused) video.play().catch(() => {}); else video.pause(); };
  video.addEventListener("playing", () => { box.classList.add("playing"); box.classList.remove("paused"); label(); });
  video.addEventListener("pause", () => { box.classList.replace("playing", "paused"); label(); });
  box.addEventListener("click", toggle);
  box.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
  still.addEventListener("change", () => { if (still.matches) video.pause(); });
  label();
  video.play().catch(() => {});
});
function openLinkedSection() {
  let id = location.hash.slice(1);
  try { id = decodeURIComponent(id); } catch { return; }
  const section = document.getElementById(id);
  // A deep link can target an individual round inside a closed group.
  let revealed = false;
  for (let folder = section?.closest("details"); folder; folder = folder.parentElement?.closest("details")) {
    if (!folder.open) { folder.open = true; revealed = true; }
  }
  if (revealed) section.scrollIntoView();
  const manual = document.querySelector("[data-full-manual]");
  if (id && manual && !section) location.replace(manual.dataset.fullManual + location.hash);
}
openLinkedSection();
addEventListener("hashchange", openLinkedSection);


// ---- Evidence line (verification.html #evidence). The page ships every card open under the map; this closes them and
// makes each station a toggle, one card open at a time. On a wide screen the card opens in the panel under the map; on
// a phone it opens under its station. A deep link (#blind-rules) opens its card.
document.querySelectorAll("[data-subway]").forEach(map => {
  const heads = [...map.querySelectorAll(".layer-head")], stops = [...map.querySelectorAll("button.sw-st")];
  const panel = map.querySelector(".sw-panel"), phone = matchMedia("(max-width:700px)");
  const key = el => el.getAttribute("aria-controls");
  let open = null;
  const show = k => {
    open = k;
    heads.forEach(head => {
      const on = key(head) === k, layer = head.closest(".layer"), more = document.getElementById(key(head));
      head.setAttribute("aria-expanded", String(on));
      more.hidden = !on;
      layer.classList.toggle("open", on);
      if (on) (phone.matches ? stops.find(s => key(s) === k).parentNode : panel).append(layer);
    });
    stops.forEach(s => { const on = key(s) === k; s.classList.toggle("sel", on); s.setAttribute("aria-expanded", String(on)); });
  };
  // Bring the opened card into view: it opens under the map, which is below the fold for the upper rows. Scroll only as
  // far as needed, or to the card's top when it is taller than the window; no animation under reduced motion.
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const reveal = k => {
    const layer = heads.find(head => key(head) === k)?.closest(".layer");
    if (!layer) return;
    const r = layer.getBoundingClientRect();
    if (r.top >= 64 && r.bottom <= innerHeight - 12) return;
    layer.scrollIntoView({behavior: calm.matches ? "auto" : "smooth", block: r.height > innerHeight - 90 ? "start" : "nearest"});
  };
  map.classList.add("js");
  show(null);
  stops.forEach(s => s.addEventListener("click", () => {
    // Keep the tapped station where it was: on a phone, closing a card above it would otherwise move it.
    const y = s.getBoundingClientRect().top, k = open === key(s) ? null : key(s);
    show(k);
    scrollBy(0, s.getBoundingClientRect().top - y);
    reveal(k);
  }));
  // The open card's own head closes it and hands the focus back to its station.
  heads.forEach(head => head.addEventListener("click", () => { const s = stops.find(s => key(s) === key(head)); show(null); s.focus(); }));
  phone.addEventListener("change", () => show(open));
  const deep = () => {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch { return; }
    const layer = id && document.getElementById(id)?.closest(".layer");
    if (layer && map.contains(layer)) { show(key(layer.querySelector(".layer-head"))); layer.scrollIntoView({block: "center"}); }
  };
  deep();
  addEventListener("hashchange", deep);
});

// The Why page's video (front.why_video): nothing loads from YouTube until a click. The click (or Enter, or Space) swaps
// our poster for the youtube-nocookie player, which starts at once. Without JavaScript the poster is a plain link.
document.querySelectorAll("a.wv-frame[data-yt]").forEach(a => {
  const id = a.dataset.yt;
  if (!/^[\w-]{11}$/.test(id)) return;
  const play = e => {
    e.preventDefault();
    const f = document.createElement("iframe");
    f.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1";
    f.title = "Chronium: the story in 9 minutes";
    f.width = 854; f.height = 480;
    f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    f.allowFullscreen = true;
    f.referrerPolicy = "strict-origin-when-cross-origin";
    f.className = "wv-player";
    a.replaceWith(f);
    f.focus();
  };
  a.addEventListener("click", play);
  a.addEventListener("keydown", e => { if (e.key === " ") play(e); });
});
