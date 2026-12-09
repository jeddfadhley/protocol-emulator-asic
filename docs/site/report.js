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
    const W = 760, H = 310, L = 96, R = 736, T0 = -3, T1 = 81;
    const x = t => (L + (R - L) * (t - T0) / (T1 - T0)).toFixed(1);
    const union = [...new Set(rows.flatMap(r => r.edges))].sort((p, q) => p - q);
    const names = ["S", "0", "1", "2", "3", "4", "5", "6", "7", "P"];
    let s = '<rect width="' + W + '" height="' + H + '" fill="' + C.bg + '"/>';
    for (let i = 0; i < 11; i++) {
      const t = 1 + 8 * i;
      s += '<path d="M' + x(t) + ' 52V246" stroke="' + C.guide + '" stroke-dasharray="2 4"/><text x="' + x(t) + '" y="270" text-anchor="middle">' + t + '</text>';
      if (i < 10) s += '<text x="' + x(t + 4) + '" y="40" text-anchor="middle" fill="' + C.dim + '">' + names[i] + '</text>';
    }
    s += '<text x="' + (L - 14) + '" y="270" text-anchor="end" fill="' + C.dim + '">tick</text><text x="' + (L - 14) + '" y="40" text-anchor="end" fill="' + C.dim + '">bit</text>';
    s += '<path d="M' + L + ' 250H' + R + '" stroke="' + C.dim + '"/>';
    for (let t = 0; t <= T1; t++) s += '<path d="M' + x(t) + ' 250v' + ((t - 1) % 8 === 0 ? 6 : 3) + '" stroke="' + C.dim + '"/>';
    [baseline, current].forEach((result, k) => {
      const top = 66 + 96 * k, hi = top, lo = top + 54, own = new Set(rows[k].edges);
      let level = 1, path = "M" + L + " " + hi;
      for (const t of rows[k].edges) { level ^= 1; path += "H" + x(t) + "V" + (level ? hi : lo); }
      s += '<path d="' + path + 'H' + R + '" fill="none" stroke="' + C.s[k] + '" stroke-width="3"/>' +
        '<text x="14" y="' + (top + 26) + '" font-weight="bold" font-size="18">' + hex(result.received) + '</text>' +
        '<rect x="14" y="' + (top + 36) + '" width="26" height="4" fill="' + C.s[k] + '"/>';
      level = 1;
      for (const t of union) {
        if (own.has(t)) { level ^= 1; continue; }
        s += '<rect x="' + (x(t) - 5).toFixed(1) + '" y="' + ((level ? hi : lo) - 5) + '" width="10" height="10" fill="' + C.bg + '" stroke="' + C.s[k] + '" stroke-width="2"/>';
      }
    });
    s += '<rect x="' + L + '" y="288" width="10" height="10" fill="' + C.bg + '" stroke="' + C.ink + '" stroke-width="2"/>' +
      '<text x="' + (L + 18) + '" y="298" fill="' + C.dim + '">no edge in this trace; the other trace has one at the same tick</text>';
    document.getElementById("wave").innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" shape-rendering="crispEdges" aria-label="UART pin traces for ' +
      hex(baseline.received) + ' and ' + hex(current.received) + ' on one tick ruler" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="14" fill="' + C.ink + '">' + s + '</svg>';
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
document.querySelectorAll(".media audio, .media video").forEach(mediaPlayer);
// Muted looping clips start on their own unless the reader asked for reduced motion; the poster stays otherwise.
const still = matchMedia("(prefers-reduced-motion: reduce)");
document.querySelectorAll("video[data-autoloop]").forEach(video => {
  if (!still.matches) video.play().catch(() => {});
  still.addEventListener("change", () => { if (still.matches) video.pause(); });
});
if (window.PemuBand) PemuBand.attachAll();
function openLinkedSection() {
  const id = location.hash.slice(1);
  const section = document.getElementById(id);
  if (section && section.tagName === "DETAILS") section.open = true;
  const manual = document.querySelector("[data-full-manual]");
  if (id && manual && !section) location.replace(manual.dataset.fullManual + location.hash);
}
openLinkedSection();
addEventListener("hashchange", openLinkedSection);
