// Pictures of PEMU playing: a piano roll of the song (each voice in its own
// colour; notes the voicing leaves out drawn hollow), a playhead that
// follows the audio, and a scope of what the pins do at that moment (one
// square wave per voice, or the sound card's bit stream and the RC
// filter's output). Needs midi2pemu.js. No libraries: two canvases.
(function (root) {
  "use strict";
  const M = root.Midi2Pemu;
  const COLORS = ["#B4315C", "#1B7A5A", "#2D5F9A", "#8A5A12"];   // melody, bass, inner, inner
  const NAMES = ["melody", "bass", "inner", "inner 2"];
  const INK = "#17191C", RULE = "#CFD5D6", MUTED = "#6B7378", PAPER = "#FFFFFF";
  const FONT = '600 11px -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';

  // the pictures' own styles (the listen page has none of its own for them)
  if (typeof document !== "undefined" && !document.getElementById("pemu-viz-css")) {
    const st = document.createElement("style");
    st.id = "pemu-viz-css";
    st.textContent = ".pemu-viz{margin:6px 0 4px}" +
      ".pv-legend{display:flex;flex-wrap:wrap;gap:2px 16px;font:500 12.5px Archivo,-apple-system,sans-serif;color:#4A5157;margin:0 0 6px}" +
      ".pv-legend i{display:inline-block;width:14px;height:8px;margin-right:6px;vertical-align:1px}" +
      ".pv-legend i.pv-hollow{border:1px solid #9AA3A8;background:transparent}" +
      ".pv-legend i.pv-line{height:2px;vertical-align:3px}" +
      ".pv-roll,.pv-scope{display:block;width:100%;border:1px solid #CFD5D6;background:#fff}" +
      ".pv-roll{cursor:pointer}.pv-scope{margin-top:6px}";
    document.head.appendChild(st);
  }

  function sizeCanvas(c, h) {
    const dpr = root.devicePixelRatio || 1, w = c.clientWidth || 600;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    }
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    return [g, w, h];
  }

  // A song for the pictures: { song (readMidi's shape), mode "voices" | "dac",
  // voices, arp, conv (convert's result, voices mode) }.
  function Viz(el, opt) {
    this.el = el;
    this.opt = opt;
    el.classList.add("pemu-viz");
    el.innerHTML = "";
    this.legend = document.createElement("div");
    this.legend.className = "pv-legend";
    this.roll = document.createElement("canvas");
    this.roll.className = "pv-roll";
    this.scope = document.createElement("canvas");
    this.scope.className = "pv-scope";
    this.cap = document.createElement("div");
    this.cap.className = "pv-cap";
    el.append(this.legend, this.roll, this.scope, this.cap);
    this.time = -1;
    this.setup();
    this.background = null;
    this.roll.addEventListener("click", e => {
      if (!opt.seek) return;
      const r = this.roll.getBoundingClientRect();
      opt.seek((e.clientX - r.left - 34) / (r.width - 42) * this.length);
    });
    this.draw(0);
    root.addEventListener("resize", () => { this.background = null; this.draw(this.time); });
  }

  Viz.prototype.setup = function () {
    const { song, mode } = this.opt;
    const stepS = 60 / (song.bpm * song.steps_per_beat);
    this.stepS = stepS;
    const all = song.notes.map(n => n[2]);
    this.lo = Math.min(...all) - 1;
    this.hi = Math.max(...all) + 1;
    if (mode === "dac") {
      this.perf = song.raw;
      this.length = Math.max(...this.perf.map(p => p[1])) + 0.3;
      this.peak = M.mixPeak(this.perf);
      this.legend.innerHTML = '<span><i style="background:' + INK + '"></i>every note, mixed by the host</span>' +
        '<span><i class="pv-line" style="background:' + COLORS[0] + '"></i>pin after the RC filter</span>';
    } else {
      const v = this.opt.voices;
      this.voicing = M.voicing(song.notes, v, this.opt.arp);
      this.tick = this.opt.conv.tick_us;
      this.length = song.notes.reduce((m, n) => Math.max(m, n[0] + n[1]), 0) * stepS + 0.3;
      // each voice's notes over time, from the host's writes: [t s, x] per voice
      this.tracks = Array.from({ length: v }, () => []);
      for (const [t, vv, w] of this.opt.conv.events) if (vv < v) this.tracks[vv].push([t / 1e6, w & 4095]);
      let h = "";
      for (let i = 0; i < v; i++) h += '<span><i style="background:' + COLORS[i] + '"></i>voice ' + i + ": " + NAMES[i] + " (pin " + M.VOICE_PINS[i] + ")</span>";
      this.legend.innerHTML = h + '<span><i class="pv-hollow"></i>left out</span>';
    }
  };

  Viz.prototype.x = function (t, w) { return 34 + (w - 42) * t / this.length; };
  Viz.prototype.y = function (n, h) { return 8 + (h - 22) * (this.hi - n) / (this.hi - this.lo); };

  Viz.prototype.drawRoll = function () {
    const H = 150;
    const [g, w, h] = sizeCanvas(this.roll, H);
    const key = w + "x" + h;
    if (this.background && this.background.key === key) {
      g.putImageData(this.background.img, 0, 0);
      return [g, w, h];
    }
    g.fillStyle = PAPER; g.fillRect(0, 0, w, h);
    const rowH = (h - 22) / (this.hi - this.lo);
    g.font = FONT;
    for (let n = Math.ceil(this.lo); n <= this.hi; n++) {          // C lines
      if (n % 12) continue;
      const y = this.y(n, h);
      g.strokeStyle = RULE; g.lineWidth = 1;
      g.beginPath(); g.moveTo(34, y + 0.5); g.lineTo(w - 8, y + 0.5); g.stroke();
      g.fillStyle = MUTED; g.fillText("C" + (n / 12 - 1), 4, y + 4);
    }
    for (let s = 0; s < this.length; s += 1) {                     // seconds
      const x = this.x(s, w);
      g.fillStyle = MUTED; g.fillRect(Math.round(x), h - 12, 1, 4);
      if (s % 5 === 0) g.fillText(s + " s", x + 3, h - 2);
    }
    const bar = Math.max(1.5, rowH - 1);
    if (this.opt.mode === "dac") {
      for (const [s, e, n, vel] of this.perf) {
        g.globalAlpha = 0.35 + 0.65 * vel / 127;
        g.fillStyle = INK;
        g.fillRect(this.x(s, w), this.y(n, h) - bar / 2, Math.max(1, this.x(e, w) - this.x(s, w) - 1), bar);
      }
      g.globalAlpha = 1;
    } else {
      for (const [st, len, parts, dropped] of this.voicing) {
        const x0 = this.x(st * this.stepS, w), x1 = this.x((st + len) * this.stepS, w);
        g.strokeStyle = "#9AA3A8"; g.lineWidth = 1;
        for (const n of dropped) g.strokeRect(x0 + 0.5, this.y(n, h) - bar / 2 + 0.5, Math.max(1, x1 - x0 - 1), bar - 1);
        parts.forEach((p, v) => {
          g.fillStyle = COLORS[v];
          for (const n of p) g.fillRect(x0, this.y(n, h) - bar / 2, Math.max(1, x1 - x0 - 0.6), bar);
        });
      }
    }
    this.background = { key, img: g.getImageData(0, 0, this.roll.width, this.roll.height) };
    return [g, w, h];
  };

  Viz.prototype.note = function (v, t) {            // tone's X for voice v at song time t
    let x = 0;
    for (const [tt, xx] of this.tracks[v]) { if (tt > t) break; x = xx; }
    return x;
  };

  Viz.prototype.drawScope = function (t) {
    const H = this.opt.mode === "dac" ? 120 : 26 * this.opt.voices + 22;
    const [g, w, h] = sizeCanvas(this.scope, H);
    g.fillStyle = "#FBFCFC"; g.fillRect(0, 0, w, h);
    g.strokeStyle = RULE; g.strokeRect(0.5, 0.5, w - 1, h - 1);
    g.font = FONT;
    const left = 92, span = w - left - 10;
    if (this.opt.mode === "dac") {
      const nBits = 64, win = M.dacWindow(this.perf, this.peak, Math.max(t, 0), 4096);
      // the bits: one per tick, 64 of them (82 µs)
      g.fillStyle = MUTED; g.fillText("pin 7", 8, 22); g.fillText("82 µs, 1 bit a tick", 8, 36);
      g.strokeStyle = INK; g.lineWidth = 1.4; g.beginPath();
      for (let i = 0; i < nBits; i++) {
        const x0 = left + span * i / nBits, x1 = left + span * (i + 1) / nBits, y = win.bits[i] ? 12 : 40;
        if (i === 0) g.moveTo(x0, y); else g.lineTo(x0, y);
        g.lineTo(x1, y);
      }
      g.stroke();
      // after the RC filter: 5.2 ms
      g.fillStyle = MUTED; g.fillText("after R C", 8, 76); g.fillText("5.2 ms", 8, 90);
      const n = win.rc.length;
      g.strokeStyle = "rgba(23,25,28,0.18)"; g.lineWidth = 3; g.beginPath();
      for (let i = 0; i < n; i += 4) {
        const x = left + span * i / n, y = 86 - 34 * (win.mix[i]) / 0.6;
        if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
      }
      g.stroke();
      g.strokeStyle = COLORS[0]; g.lineWidth = 1.3; g.beginPath();
      for (let i = 0; i < n; i += 4) {
        const x = left + span * i / n, y = 86 - 34 * (win.rc[i] * 2 - 1) / 0.6;
        if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
      }
      g.stroke();
      return;
    }
    const tick = this.opt.conv.tick_us * 1e-6, winS = 0.012;
    for (let v = 0; v < this.opt.voices; v++) {
      const y0 = 10 + v * 26, x = this.note(v, t);
      g.fillStyle = COLORS[v];
      g.fillText("pin " + M.VOICE_PINS[v], 8, y0 + 12);
      g.fillStyle = MUTED;
      if (!x) { g.fillText("quiet", 46, y0 + 12); }
      else {
        const f = 1 / (2 * (x + 4) * tick);
        g.fillText(M.noteName(Math.round(69 + 12 * Math.log2(f / 440))), 46, y0 + 12);
      }
      g.strokeStyle = COLORS[v]; g.lineWidth = 1.4; g.beginPath();
      const half = x ? (x + 4) * tick : 0;
      const phase = half ? (t % (2 * half)) : 0;
      for (let i = 0; i <= span; i++) {
        const s = phase + winS * i / span;
        const hi = half ? Math.floor(s / half) % 2 === 1 : false;
        const y = y0 + (hi ? 2 : 18);
        if (i === 0) g.moveTo(left + i, y); else g.lineTo(left + i, y);
      }
      g.stroke();
    }
    g.fillStyle = MUTED; g.fillText("12 ms", w - 46, h - 6);
  };

  Viz.prototype.draw = function (t) {
    this.time = t;
    const [g, w, h] = this.drawRoll();
    if (t > 0) {
      const x = this.x(t, w);
      g.fillStyle = "rgba(23,25,28,0.06)"; g.fillRect(34, 0, x - 34, h - 14);
      g.fillStyle = INK; g.fillRect(Math.round(x), 0, 1.5, h - 14);
    }
    this.drawScope(t);
  };

  // Follow a clock: getTime() -> song seconds (or null when stopped).
  Viz.prototype.follow = function (getTime) {
    const tick = () => {
      const t = getTime();
      if (t !== null && Math.abs(t - this.time) > 1e-3) this.draw(t);
      this.raf = root.requestAnimationFrame(tick);
    };
    if (this.raf) root.cancelAnimationFrame(this.raf);
    this.raf = root.requestAnimationFrame(tick);
  };

  // Hook a Viz to an <audio> element whose song time 0 is at `offset` s.
  function attachAudio(viz, audio, offset) {
    viz.opt.seek = t => { audio.currentTime = Math.max(0, t + offset); viz.draw(t); };
    viz.follow(() => audio.currentTime > 0 ? audio.currentTime - offset : null);
  }

  // A song from PEMU_SONGS (songs.js): a MIDI file, or notes on a grid.
  function songFrom(entry) {
    if (entry.midi) {
      const bin = atob(entry.midi), u = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
      return M.readMidi(u, entry.bars ? entry.bars.split("-").map(Number) : null, 4);
    }
    const stepS = 60 / (entry.bpm * entry.steps_per_beat);
    const notes = [];
    for (const [s, n, ps] of entry.chords) for (const p of ps) notes.push([s, n, p]);
    return { bpm: entry.bpm, steps_per_beat: entry.steps_per_beat, notes,
      raw: notes.map(([s, n, p]) => [s * stepS, (s + n) * stepS, p, 90]) };
  }

  // The listen page: every <div class="pemu-viz" data-song data-mode
  // data-voices data-audio data-offset> gets its pictures.
  function attachAll() {
    document.querySelectorAll("div[data-song][data-audio]").forEach(el => {
      const entry = root.PEMU_SONGS[el.dataset.song];
      const audio = document.getElementById(el.dataset.audio);
      if (!entry || !audio) return;
      const song = songFrom(entry), mode = el.dataset.mode || "voices";
      const voices = +(el.dataset.voices || 3);
      const opt = { song, mode, voices };
      if (mode !== "dac") opt.conv = M.convert(song, voices);
      attachAudio(new Viz(el, opt), audio, +(el.dataset.offset || 0));
    });
  }

  root.PemuViz = { Viz, attachAudio, attachAll, songFrom, COLORS };
})(typeof window !== "undefined" ? window : globalThis);
