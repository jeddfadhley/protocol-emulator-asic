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
  function run(event) {
    if (event) event.preventDefault();
    const current = simulate(parseInt(form.elements.byte.value, 16));
    const spacing = (current.frame.end - current.frame.start) / 10;
    const x = clocksFromStart => 72 + 47 * clocksFromStart / spacing;
    const grid = ["Start", "0", "1", "2", "3", "4", "5", "6", "7", "Stop"].map((name, i) => {
      const xx = x(i * spacing);
      return '<line x1="' + xx + '" y1="29" x2="' + xx + '" y2="152" stroke="#cbd4d4" stroke-dasharray="3 4"/>' +
        '<text x="' + (xx + 21) + '" y="19" text-anchor="middle">' + name + '</text>';
    });
    const rows = [baseline, current].map(({trace, frame, received}, i) => {
      const color = i === 0 ? "#a73159" : "#255e86";
      const y = level => 44 + i * 66 + (level ? 0 : 27);
      let path = "M60 " + y(trace.bit(frame.start - 1, pin));
      for (const [clock, level] of trace.edges(pin)) {
        if (clock >= frame.start && clock <= frame.end) path += "H" + x(clock - frame.start) + "V" + y(level);
      }
      path += "H" + x(frame.end - frame.start);
      return '<text x="0" y="' + y(0) + '" fill="' + color + '">' + hex(received) + '</text>' +
        '<path d="' + path + '" fill="none" stroke="' + color + '" stroke-width="3"/>';
    });
    document.getElementById("wave").innerHTML = '<svg viewBox="0 0 548 155" role="img" aria-label="UART pin traces for ' +
      hex(baseline.received) + ' and ' + hex(current.received) + '" font-family="monospace" font-size="15">' +
      grid.join("") + rows.join("") + '</svg>';
    document.getElementById("received").textContent = "Engine 1 received " + hex(current.received) + " · " + spacing + " clocks per bit";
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
  function stamp(seconds) {
    const whole = Math.floor(seconds || 0);
    return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
  }
  function update() {
    button.textContent = media.paused ? "Play" : "Pause";
    button.setAttribute("aria-label", button.textContent + " " + title);
    const duration = Number.isFinite(media.duration) ? media.duration : 0;
    seek.disabled = !duration;
    seek.max = duration;
    seek.value = media.currentTime;
    seek.style.setProperty("--played", (duration ? media.currentTime / duration * 100 : 0) + "%");
    time.textContent = duration ? stamp(media.currentTime) + " / " + stamp(duration) : stamp(media.currentTime);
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
