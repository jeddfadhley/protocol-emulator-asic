// The band's pictures on the listen page: a piano roll of Smooth Grooves
// coloured by part and engine (chords on engine 0; melody, bass and
// counter-melody on engine 1; drum hits on engine 2 as markers), a playhead
// that follows the audio, and a scope of the ten pins at that moment. The
// data (band-smooth-grooves.js) comes from the band's own plan
// (sw/board/band2viz.py). No libraries: two canvases. Light colours only.
(function (root) {
  "use strict";
  const INK = "#E9E7EC", RULE = "#34303A", MUTED = "#ABA6B2", PAPER = "#1C1920";
  const FONT = '600 11px -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
  const PART = {
    chord: { color: "#7FB2FF", label: "chords (engine 0, pins 0-3)" },
    melody: { color: "#FF7AC8", label: "melody (engine 1, pins 4 and 7)" },
    bass: { color: "#5FD3A6", label: "bass (engine 1, pin 5)" },
    counter: { color: "#FFAA55", label: "counter-melody (engine 1, pin 6)" },
  };
  const DRUM = { 1: "kick", 2: "snare", 3: "hat" };
  const DRUM_INK = "#C9A0FF";
  const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

  if (typeof document !== "undefined" && !document.getElementById("pemu-band-css")) {
    const st = document.createElement("style");
    st.id = "pemu-band-css";
    st.textContent = ".band-viz{margin:8px 0 4px;color-scheme:light}" +
      ".bv-legend{display:flex;flex-wrap:wrap;gap:2px 14px;font:500 13px system-ui,-apple-system,sans-serif;color:#ABA6B2;margin:0 0 6px}" +
      ".bv-legend i{display:inline-block;width:14px;height:8px;margin-right:5px;vertical-align:1px}" +
      ".bv-legend i.bv-dot{width:9px;height:9px;border-radius:50%}" +
      ".bv-roll,.bv-scope{display:block;width:100%;max-width:100%;border:0;background:#1C1920}" +
      ".bv-roll{cursor:pointer;touch-action:manipulation}.bv-scope{margin-top:6px}" +
      ".bv-cap{font:500 13px system-ui,-apple-system,sans-serif;color:#ABA6B2;margin-top:4px}";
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

  function duty(env, ms) {                      // band.py duty_at
    const [attack, d0, tau, d1] = env;
    if (ms < attack) return 0.10 + (d0 - 0.10) * ms / attack;
    return d1 + (d0 - d1) * Math.exp(-(ms - attack) / tau);
  }

  function Band(el, data, audio) {
    this.el = el; this.d = data; this.audio = audio;
    el.classList.add("band-viz");
    el.innerHTML = "";
    this.legend = document.createElement("div"); this.legend.className = "bv-legend";
    this.roll = document.createElement("canvas"); this.roll.className = "bv-roll";
    this.scope = document.createElement("canvas"); this.scope.className = "bv-scope";
    this.cap = document.createElement("div"); this.cap.className = "bv-cap";
    this.compact = "compact" in el.dataset;       // compact: shorter roll, no pin scope (demo grid)
    if (this.compact) el.append(this.legend, this.roll); else el.append(this.legend, this.roll, this.scope, this.cap);
    this.length = data.length_s;
    const all = [];
    data.voices.forEach(v => v.notes.forEach(n => all.push(n[2])));
    this.lo = Math.min(...all) - 1; this.hi = Math.max(...all) + 1;
    let h = "";
    for (const k of ["chord", "melody", "bass", "counter"]) {
      if (data.voices.some(v => v.part === k)) h += '<span><i style="background:' + PART[k].color + '"></i>' + PART[k].label + "</span>";
    }
    h += '<span><i class="bv-dot" style="background:' + DRUM_INK + '"></i>drums (engine 2, pins 8-9)</span>';
    this.legend.innerHTML = h;
    this.cap.textContent = "Tap the roll to jump. The scope shows 12 ms of each pin at the playhead.";
    this.time = 0; this.background = null;
    this.roll.addEventListener("click", e => {
      const r = this.roll.getBoundingClientRect();
      const t = Math.max(0, Math.min(this.length, (e.clientX - r.left - this.L) / (r.width - this.L - 8) * this.length));
      audio.currentTime = t + data.offset_s;
      this.draw(t);
    });
    root.addEventListener("resize", () => { this.background = null; this.draw(this.time); });
    this.draw(0);
    const tick = () => {
      const t = audio.currentTime > 0 ? audio.currentTime - data.offset_s : null;
      if (t !== null && Math.abs(t - this.time) > 1e-3) this.draw(t);
      root.requestAnimationFrame(tick);
    };
    root.requestAnimationFrame(tick);
  }

  Band.prototype.L = 30;
  Band.prototype.x = function (t, w) { return this.L + (w - this.L - 8) * t / this.length; };

  Band.prototype.drawRoll = function () {
    const narrow = (this.roll.clientWidth || 600) < 480;
    const box = this.compact && this.el.closest(".vis");
    const fit = box ? Math.floor(box.getBoundingClientRect().bottom - this.roll.getBoundingClientRect().top - 4) : 0;
    const H = this.compact ? Math.max(150, Math.min(fit, 320)) : narrow ? 190 : 230, DR = 34;          // DR: the drum lane at the bottom
    const [g, w, h] = sizeCanvas(this.roll, H);
    const key = w + "x" + h;
    if (this.background && this.background.key === key) { g.putImageData(this.background.img, 0, 0); return [g, w, h]; }
    const top = 6, bot = h - DR - 16;
    const y = n => top + (bot - top) * (this.hi - n) / (this.hi - this.lo);
    g.fillStyle = PAPER; g.fillRect(0, 0, w, h);
    g.font = FONT;
    for (let n = Math.ceil(this.lo); n <= this.hi; n++) {
      if (n % 12) continue;
      g.strokeStyle = RULE; g.lineWidth = 1;
      g.beginPath(); g.moveTo(this.L, Math.round(y(n)) + 0.5); g.lineTo(w - 8, Math.round(y(n)) + 0.5); g.stroke();
      g.fillStyle = MUTED; g.fillText("C" + (n / 12 - 1), 3, y(n) + 4);
    }
    const bar = Math.max(2, (bot - top) / (this.hi - this.lo) - 0.8);
    const order = ["chord", "counter", "bass", "melody"];      // the melody on top
    for (const part of order) {
      for (const v of this.d.voices) {
        if (v.part !== part) continue;
        g.fillStyle = PART[part].color;
        g.globalAlpha = part === "chord" ? 0.75 : 1;
        for (const [s, e, n] of v.notes) {
          const x0 = this.x(s / 1000, w), x1 = this.x(e / 1000, w);
          g.fillRect(x0, y(n) - bar / 2, Math.max(1, x1 - x0 - 0.5), bar);
        }
      }
    }
    g.globalAlpha = 1;
    // the drum lane: kick (circle), snare (square), hat (tick); dropped hits hollow
    const ly = { 1: bot + 10 + DR * 0.62, 2: bot + 10 + DR * 0.34, 3: bot + 10 + DR * 0.08 };
    g.strokeStyle = RULE; g.beginPath(); g.moveTo(this.L, bot + 6.5); g.lineTo(w - 8, bot + 6.5); g.stroke();
    g.fillStyle = MUTED;
    if (!narrow) { g.fillText("kick", 0, ly[1] + 4); g.fillText("snr", 0, ly[2] + 4); g.fillText("hat", 0, ly[3] + 4); }
    else g.fillText("drm", 0, ly[2] + 4);
    const mark = (t, k, hollow) => {
      const x = this.x(t / 1000, w), yy = ly[k];
      g.fillStyle = DRUM_INK; g.strokeStyle = DRUM_INK; g.lineWidth = 1;
      g.beginPath();
      if (k === 1) g.arc(x, yy, 3.6, 0, 2 * Math.PI);
      else if (k === 2) g.rect(x - 3, yy - 3, 6, 6);
      else { g.moveTo(x, yy - 3.5); g.lineTo(x, yy + 3.5); g.lineWidth = 1.6; g.stroke(); return; }
      if (hollow) { g.globalAlpha = 0.6; g.stroke(); g.globalAlpha = 1; } else g.fill();
    };
    for (const [t, k] of this.d.dropped) mark(t, k, true);
    for (const [t, k] of this.d.drums) mark(t, k, false);
    for (let s = 0; s < this.length; s++) {
      const x = this.x(s, w);
      g.fillStyle = MUTED; g.fillRect(Math.round(x), h - 12, 1, 4);
      if (s % 5 === 0) g.fillText(s + " s", x + 3, h - 2);
    }
    this.background = { key, img: g.getImageData(0, 0, this.roll.width, this.roll.height) };
    return [g, w, h];
  };

  // Each pin's level over [t, t + win] s, as [time s, level] edges.
  Band.prototype.pinWave = function (pin, t, win) {
    const ms = t * 1000, out = [];
    if (pin <= 7) {
      const v = this.d.voices.find(v => v.pin === pin || (v.pins && v.pins.includes(pin)));
      const vv = v || (pin === 6 ? this.d.voices.find(v => v.part === "bass") : null);
      if (!vv) return { edges: [[t, 0]], label: "quiet" };
      const n = vv.notes.find(n => n[0] <= ms && ms < n[1]);
      if (!n) return { edges: [[t, 0]], label: "quiet", part: vv.part };
      const env = this.d.envelopes[vv.part] || this.d.envelopes.chord;
      const f = 440 * Math.pow(2, (n[2] - 69) / 12), per = 1 / f;
      const into = t - n[0] / 1000;
      let c = Math.floor(into / per) * per + n[0] / 1000;  // the start of the current cycle
      while (c < t + win) {
        const hi = duty(env, (c - n[0] / 1000) * 1000) * per;
        out.push([c, 1], [c + hi, 0]);
        c += per;
      }
      return { edges: out, label: NAMES[n[2] % 12] + (Math.floor(n[2] / 12) - 1), part: vv.part };
    }
    // the drums
    const hit = this.d.drums.filter(([s, k]) => s <= ms + win * 1000 && (pin === 8 ? k === 1 : k !== 1)).pop();
    const len = hit ? (hit[1] === 1 ? this.d.kick.us : this.d.noise_us[hit[1]]) / 1e6 : 0;
    if (!hit || hit[0] / 1000 + len < t) return { edges: [[t, 0]], label: "quiet", drum: true };
    const s0 = hit[0] / 1000;
    if (pin === 8) {
      let c = s0, hh = this.d.kick.h0;
      while (hh < this.d.kick.hmax && c < t + win) {
        out.push([c, 1], [c + hh / 1e6, 0]);
        c += 2 * hh / 1e6; hh += this.d.kick.dh;
      }
      return { edges: out, label: "kick", drum: true };
    }
    // noise: one sample every 137 (snare) or 61 (hat) ticks, high for a shrinking part of it
    const samp = hit[1] === 2 ? 137e-6 : 61e-6, w0 = hit[1] === 2 ? 62 : 36;
    let c = Math.max(s0, s0 + Math.floor((t - s0) / samp) * samp), i = Math.round((c - s0) / samp);
    let seed = (i * 2654435761) >>> 0;
    while (c < Math.min(t + win, s0 + len)) {
      seed = (seed * 1103515245 + 12345) >>> 0;
      const wTicks = Math.max(0, w0 - Math.floor(i / 15));
      if (seed & 0x10000) out.push([c, 1], [c + wTicks * 1e-6, 0]);
      c += samp; i++;
    }
    out.push([c, 0]);
    return { edges: out, label: DRUM[hit[1]], drum: true };
  };

  Band.prototype.drawScope = function (t) {
    if (this.compact) return;
    const rowH = 17, H = 10 * rowH + 18;
    const [g, w, h] = sizeCanvas(this.scope, H);
    g.fillStyle = "#1C1920"; g.fillRect(0, 0, w, h);
    g.strokeStyle = RULE; g.lineWidth = 1; g.strokeRect(0.5, 0.5, w - 1, h - 1);
    g.font = FONT;
    const narrow = w < 480, left = narrow ? 64 : 104, span = w - left - 10, win = 0.012;
    for (let pin = 0; pin < 10; pin++) {
      const y0 = 6 + pin * rowH, { edges, label, part, drum } = this.pinWave(pin, Math.max(t, 0), win);
      const col = drum ? DRUM_INK : (PART[part] || {}).color || MUTED;
      g.fillStyle = col; g.fillText("pin " + pin, 6, y0 + 11);
      if (!narrow) { g.fillStyle = MUTED; g.fillText(label, 52, y0 + 11); }
      g.strokeStyle = col; g.lineWidth = 1.2; g.beginPath();
      const X = s => left + span * Math.min(1, Math.max(0, (s - t) / win));
      const Y = lv => y0 + (lv ? 2 : 12);
      let lv = 0;
      for (const [s, l] of edges) if (s <= t) lv = l;
      g.moveTo(left, Y(lv));
      for (const [s, l] of edges) {
        if (s <= t || s >= t + win) continue;
        g.lineTo(X(s), Y(lv)); g.lineTo(X(s), Y(l)); lv = l;
      }
      g.lineTo(left + span, Y(lv)); g.stroke();
    }
    g.fillStyle = MUTED; g.fillText("12 ms", w - 44, h - 4);
  };

  Band.prototype.draw = function (t) {
    this.time = t;
    const [g, w, h] = this.drawRoll();
    if (t > 0) {
      const x = this.x(t, w);
      g.fillStyle = "rgba(233,231,236,0.08)"; g.fillRect(this.L, 0, x - this.L, h - 14);
      g.fillStyle = INK; g.fillRect(Math.round(x), 0, 1.5, h - 14);
    }
    this.drawScope(t);
  };

  function attachAll() {
    if (!root.PEMU_BAND) return;
    document.querySelectorAll("div[data-band][data-audio]").forEach(el => {
      const audio = document.getElementById(el.dataset.audio);
      if (audio) new Band(el, root.PEMU_BAND, audio);
    });
  }

  root.PemuBand = { Band, attachAll };
})(typeof window !== "undefined" ? window : globalThis);
