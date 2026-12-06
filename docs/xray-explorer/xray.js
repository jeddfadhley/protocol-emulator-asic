// The timing X-ray in the browser: no DOM here, so node runs it too
// (check.js, from sw/tests/test_xray_explorer.py).
//
// A hand translation of the Python that makes PEMU's "self" X-ray maps:
//   Wave, Stim, uart_wave                 sw/pemu/more/xray.py
//   PemuLink.shot in "self" mode          sw/pemu/more/xray.py
//   ModelBench's host operations          sw/pemu/bench.py, sw/pemu/hostapi.py
//   uart_frame_wave, predict_uart_rx      sw/pemu/more/xray_fit.py
//   frame_stim, self_map, glitch_cells    sw/pemu/more/xray_study.py
//   UartEcho, drive                       sw/pemu/more/xray_devices.py
// The chip itself is the playground's pemu.js (checked clock by clock against
// the Python model) running the real replay.pasm and uart_rx.pasm.
(function (root) {
  "use strict";
  const P = root.PEMU || require("../playground/pemu.js");
  const DATA = root.PEMU_DATA || require("../playground/data.js");
  const PLAY = root.PEMU_PLAY || require("../playground/play.js");

  const STIM_PIN = 8;          // uo_out[0]
  const MIN_GAP = 8, MAX_GAP = 65535;  // replay's minimum gap (v5 pipe: 8)
  const SELF_DIV = 9;          // uart_rx at CLKDIV 9: 80 clocks a bit
  const PER_SHOT = 12;         // glitch frames packed into one shot
  const CLK_NS = 20;

  class ProbeError extends Error {}

  // Python's round(): halves go to the even neighbour.
  function pyRound(x) {
    const f = Math.floor(x), d = x - f;
    if (d < 0.5) return f;
    if (d > 0.5) return f + 1;
    return f % 2 === 0 ? f : f + 1;
  }

  // ------------------------------------------------------------ waveforms

  const byTimeLevel = (a, b) => a[0] - b[0] || a[1] - b[1];

  class Wave {
    constructor(idle) { this.idle = idle; this.points = []; }
    add(t, level) { this.points.push([t, level]); return this; }
    levelAt(t, pts) {
      let v = this.idle;
      for (const [pt, lv] of pts) { if (pt <= t) v = lv; else break; }
      return v;
    }
    invert(t0, t1) {           // invert the line over [t0, t1): a glitch
      const pts = this.points.slice().sort(byTimeLevel);
      const times = [...new Set(pts.map((p) => p[0]).concat([t0, t1]))].sort((a, b) => a - b);
      this.points = times.map((t) => {
        const v = this.levelAt(t, pts);
        return [t, t0 <= t && t < t1 ? v ^ 1 : v];
      });
      return this;
    }
    edges() {                  // toggle times, whole clocks; two on one clock cancel
      const pts = this.points.slice().sort(byTimeLevel);
      const out = [];
      let level = this.idle;
      for (const [t, v] of pts) if (v !== level) { out.push(Math.floor(t + 0.5)); level = v; }
      const merged = [];
      for (const t of out) {
        if (merged.length && merged[merged.length - 1] === t) merged.pop(); else merged.push(t);
      }
      return merged;
    }
  }

  class Stim {
    constructor(level0, edges) {
      this.level0 = level0; this.edges = edges;
      let prev = 0;
      for (const t of edges) {
        const gap = t - prev;
        if (gap < MIN_GAP || gap > MAX_GAP) throw new ProbeError(`edge gap ${gap} clocks`);
        prev = t;
      }
    }
    words() {                  // record's format: word 0 = the level after the first edge
      const out = [1 - this.level0];
      let prev = 0;
      for (const t of this.edges) { out.push(t - prev); prev = t; }
      return out;
    }
    get end() { return this.edges.length ? this.edges[this.edges.length - 1] : 0; }
  }

  function uartWave(w, t0, byte, bit) {
    const bits = [0];
    for (let i = 0; i < 8; i++) bits.push((byte >> i) & 1);
    bits.forEach((b, i) => w.add(t0 + i * bit, b));
    w.add(t0 + 9 * bit, 1);
  }

  // A glitch probe ("G", k, a, wd): 0xFF, line low over [k + a, k + a + wd) bits.
  function frameWave(w, t0, probe, bit) {
    const [, k, a, wd] = probe;
    uartWave(w, t0, 0xff, bit);
    w.invert(t0 + (k + a) * bit, t0 + (k + a + wd) * bit);
  }

  function frameStim(frames, bit, gap = 13.0) {
    const w = new Wave(1);
    let t = pyRound(3 * bit);
    for (const [probe, off] of frames) {
      frameWave(w, t + off, probe, bit);
      t += pyRound(gap * bit);
    }
    return new Stim(1, w.edges());
  }

  // Cells of a glitch map: (position, width) in clocks inside frame bit k,
  // widths outer, positions inner (as xray_study.glitch_cells).
  function glitchCells(bit, k, positions, widths) {
    const out = [];
    for (const wd of widths) for (const p of positions) out.push({ p, w: wd, probe: ["G", k, p / bit, wd / bit] });
    return out;
  }

  // ------------------------------------------------------------ the chip

  // The bench: pemu.js's Core with ModelBench's clocking (one bus operation
  // per clock, a read takes two) and PemuLink's "self" mode.
  class ChipBench {
    constructor() {
      this.core = new P.Core();
      this.cycles = 0;
      this.mode = null;
    }
    cycle(bus) {
      const c = this.core;
      const uio = ((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xff;
      this.cycles++;
      return c.clock(0, uio, bus);
    }
    write(addr, wdata) { this.cycle({ we: true, addr, wdata }); }
    read(addr, pop = true) {
      this.cycle({ pre: true, addr });  // v5: the SPI slave's pre-read
      const r = this.cycle({ re: true, addr });
      this.cycle({ rc: pop, addr });
      return r;
    }
    run(n) {
      const c = this.core;
      for (let i = 0; i < n; i++) {
        c.clock(0, ((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xff, null);
      }
      this.cycles += n;
    }
    setup(e, prog, cfg) {
      this.write(P.A_IMEM_SEL, 1 << e);
      prog.code.forEach((w, i) => this.write(i, w));
      PLAY.configWrites(e, prog, PLAY.cfgOf(cfg)).forEach(([a, v]) => this.write(a, v));
    }
    setMode(div) {
      if (this.mode === div) return;
      this.write(P.A_CTRL, 0);
      this.setup(1, P.assemble(DATA.programs.replay),
        { clkdiv: 0, out_base: STIM_PIN, out_count: 1, out_right: true, autopull: true });
      this.setup(0, P.assemble(DATA.programs.uart_rx),
        { clkdiv: div, in_base: STIM_PIN, jmp_pin: STIM_PIN, in_right: true });
      this.write(P.A_PIN_SET, 1 << STIM_PIN);
      if (this.mode === null) this.run(2000);
      this.mode = div;
    }
    // One shot: replay plays `stim` on pin 8, uart_rx reads pin 8 back
    // through the loopback. Returns {bytes, framing}.
    shot(stim, div) {
      this.setMode(div);
      const words = stim.words(), n = words.length, cap = P.RAM_WORDS - n;
      const ctrl = (en, loop, restart, flush) => en | (loop ? 4 : 0) | restart << 4 | flush << 8;
      this.write(P.A_CTRL, ctrl(0, false, 0, 3));
      this.write(P.A_RAM_ADDR, 0);
      words.forEach((w) => this.write(P.A_RAM_DATA, w));
      this.write(P.A_FLAG_CLR, 1);
      this.write(P.A_DMA0 + 1, P.dmaWord(0, n, false));
      this.write(P.A_DMA0, P.dmaWord(n, cap, true));
      this.write(P.A_CTRL, ctrl(3, true, 3, 0));
      this.run(stim.end + selfTail(div) + 12);
      this.write(P.A_CTRL, ctrl(0, true, 0, 0));
      const addr = this.read(P.A_DMA0, false) & 127;
      const count = ((addr - n) % P.RAM_WORDS + P.RAM_WORDS) % P.RAM_WORDS;
      this.write(P.A_RAM_ADDR, n);
      const got = [];
      for (let i = 0; i < count; i++) got.push(this.read(P.A_RAM_DATA) & 0xff);
      const framing = !!(this.read(P.A_FLAGS, false) & 1);
      return { bytes: got, framing };
    }
  }

  const selfTail = (div) => 100 * (div + 1);
  const START = -10;           // replay's starting level in the stim timeline (xray_fit.START)

  // uart_rx's answer from its instruction timing alone (xray_fit.predict_uart_rx).
  function predictUartRx(stim, div, prevLevel = 1) {
    const edges = stim.edges;
    const limit = stim.end + selfTail(div);
    const line = (u) => {
      if (u < START + 1) return prevLevel;
      let n = 0;
      for (const e of edges) { if (e + 1 <= u) n++; else break; }
      return stim.level0 ^ (n & 1);
    };
    const tick = (j) => div - 17 + j * (div + 1);
    const firstTick = (j, level) => {
      while (tick(j) <= limit) { if (line(tick(j)) === level) return j; j++; }
      return null;
    };
    const out = [];
    let fe = false, j = 0;
    for (;;) {
      const w = firstTick(j, 0);
      if (w === null || tick(w + 79) > limit) return { bytes: out, framing: fe };
      let value = 0;
      for (let b = 0; b < 8; b++) value |= line(tick(w + 12 + 8 * b)) << b;
      if (line(tick(w + 76))) { out.push(value); j = w + 79; }
      else {
        fe = true;
        const h = firstTick(w + 79, 1);
        if (h === null) return { bytes: out, framing: fe };
        j = h + 2;
      }
    }
  }

  // xray_study._cell_results for glitch cells (n is the packing, not the
  // group's length, exactly as there).
  function cellResults(group, n, r) {
    return group.map((_, j) => {
      if (n === 1) return r.bytes.length === 1 && r.bytes[0] === 0xff && !r.framing;
      return r.bytes.length === group.length ? r.bytes[j] === 0xff : null;
    });
  }

  // PEMU's own uart_rx, cell by cell, as xray_study.self_map. A generator:
  // each step plays one shot and yields {cells: [index...], measured,
  // predicted} so a page can paint as it goes.
  function* selfMap(cells, div = SELF_DIV, bench = new ChipBench(), phase = 0) {
    const bit = 8 * (div + 1);
    const keep = [];
    const skipped = [];
    cells.forEach((c, i) => {
      try { frameStim([[c.probe, 0]], bit); keep.push(i); } catch (e) {
        if (!(e instanceof ProbeError)) throw e;
        skipped.push(i);
      }
    });
    if (skipped.length) yield { cells: skipped, measured: skipped.map(() => null), predicted: skipped.map(() => null) };
    for (let s = 0; s < keep.length; s += PER_SHOT) {
      const group = keep.slice(s, s + PER_SHOT);
      let stim;
      try { stim = frameStim(group.map((i) => [cells[i].probe, phase]), bit); } catch (e) {
        if (!(e instanceof ProbeError)) throw e;
        yield { cells: group, measured: group.map(() => null), predicted: group.map(() => null) };
        continue;
      }
      const r = bench.shot(stim, div);
      const want = predictUartRx(stim, div);
      yield { cells: group, measured: cellResults(group, PER_SHOT, r), predicted: cellResults(group, PER_SHOT, want),
        raw: r, want };
    }
  }

  // ------------------------------------------------------------ simulated receivers

  // xray_devices.UartEcho's receiver: n ticks of its own clock a bit, the bit
  // is the majority of the samples at ticks `taps`; it starts counting on the
  // first tick that sees the line low. Hidden parameters; invented values.
  class UartDevice {
    constructor(bit, { n = 16, taps = [7, 8, 9], err = 0, verify = true, phase = 0 } = {}) {
      Object.assign(this, { bit, n, taps, err, verify });
      this.period = bit / n / (1 + err);
      this.t = 0;
      this.nextTick = phase * this.period;
      this.state = "idle"; this.count = 0; this.votes = []; this.byte = 0;
      this.rx = [];             // [byte, framing error]
    }
    tick(level) {
      if (this.state === "idle" && level === 0) { this.state = "rx"; this.count = 0; this.votes = []; }
      if (this.state !== "rx") return;
      const k = Math.floor(this.count / this.n), sub = this.count % this.n;
      if (this.taps.includes(sub)) {
        this.votes.push(level);
        if (sub === this.taps[this.taps.length - 1]) {
          const b = this.votes.reduce((a, v) => a + v, 0) * 2 > this.votes.length ? 1 : 0;
          this.votes = [];
          if (k === 0) { if (this.verify && b === 1) this.state = "idle"; }
          else if (k <= 8) this.byte = (this.byte >> 1) | (b << 7);
          else { this.rx.push([this.byte, b === 0]); this.state = "idle"; }
        }
      }
      this.count++;
    }
  }

  // xray_devices.drive: a tick between clocks c-1 and c sees the line at c.
  function drive(dev, level0, edges, tEnd) {
    let level = level0, k = 0;
    for (;;) {
      const c = Math.max(dev.t, Math.ceil(dev.nextTick));
      if (c >= tEnd) break;
      while (k < edges.length && edges[k] <= c) { level ^= 1; k++; }
      dev.t = c;
      while (dev.nextTick <= c) { dev.tick(level); dev.nextTick += dev.period; }
      dev.t = c + 1;
    }
    dev.t = tEnd;
  }

  const DEVICES = {
    "16x-3vote": { label: "16 ticks a bit, 3-sample vote", n: 16, taps: (m) => [m - 1, m, m + 1], m: 8, verify: true },
    "16x-1sample": { label: "16 ticks a bit, one sample", n: 16, taps: (m) => [m], m: 8, verify: false },
    "8x-1sample": { label: "8 ticks a bit, one sample", n: 8, taps: (m) => [m], m: 4, verify: false },
  };

  // The bytes one device receives from one frame, its clock at `phase`.
  function deviceFrame(spec, bit, probe, phase) {
    const stim = frameStim([[probe, 0]], bit);
    const dev = new UartDevice(bit, Object.assign({}, spec, { phase }));
    // run past the frame's stop bit (0xFF's last edge can be long before it)
    drive(dev, 1, stim.edges, pyRound(3 * bit) + pyRound(14 * bit));
    return dev.rx;
  }

  // A device's map: each cell is the fraction of `reps` frames (the clock
  // at evenly spread phases) for which it received 0xFF.
  function* deviceMap(cells, spec, bit, reps = 8) {
    for (let i = 0; i < cells.length; i++) {
      let pass = 0, ok = true;
      for (let r = 0; r < reps; r++) {
        let rx;
        try { rx = deviceFrame(spec, bit, cells[i].probe, (r + 0.5) / reps); } catch (e) {
          if (!(e instanceof ProbeError)) throw e;
          ok = false; break;
        }
        if (rx.some(([b]) => b === 0xff)) pass++;
      }
      yield { cells: [i], measured: [ok ? pass / reps : null] };
    }
  }

  const api = { STIM_PIN, SELF_DIV, PER_SHOT, CLK_NS, ProbeError, pyRound, Wave, Stim, uartWave, frameWave,
    frameStim, glitchCells, ChipBench, selfTail, predictUartRx, cellResults, selfMap, UartDevice, drive,
    DEVICES, deviceFrame, deviceMap };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU_XRAY = api;
})(typeof window !== "undefined" ? window : globalThis);
