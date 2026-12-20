// The playground's dare: "make data move an edge". The visitor's program runs
// on engine 0 twice, each time with different random data (FIFO words and
// input pins), and the page compares the ticks on which the program writes
// its pins. No DOM here: check_dare.js runs it in node for
// sw/tests/test_playground.py.
//
// This is a random test of two runs, not a proof. A pin write is counted
// where an instruction that can write pins (out/set/mov to pins or pindirs,
// or any instruction when side-set is on) completes, whatever value it
// writes and whether or not a skip cancelled it: data may change *whether*
// a pin changes. Data moved an edge only if a pin really changes (an edge
// in the trace) on a tick where the other run writes no pin: write ticks
// that differ with no such edge are reported (writesMoved) but the verdict
// stays "held". The line responsible is the instruction running on the
// first tick where the two engines' program counters or stall states part.
// The pins a wait (or an armed `wake pin`) reads are the environment, not data
// (docs/timing-soundness.md): both runs get the same random levels on them.
(function (root) {
  "use strict";
  const P = root.PEMU || require("./pemu.js");
  const PL = root.PEMU_PLAY || require("./play.js");

  const CLOCKS = 2000;
  const PINS = [8, 9, 10, 11];        // the dedicated outputs the dare shows
  const CFG = { out_base: 8, out_count: 1, set_base: 8, set_count: 1, side_base: 9,
    in_base: 15, jmp_pin: 15, out_right: true, x: 7 };
  const SETUP = "Engine 0 · out and set on pin 8 · side-set on pin 9 · input and jmp pin 15 · X = 7 at start. " +
    "Data: 256 random FIFO words, and random input levels every 32 ticks. Pins that a wait reads get the same levels in both runs.";

  const PRESETS = [
    { id: "uart", title: "UART (try it)",
      source: ".program uart_tx\n; 8N1 UART, LSB first, 8 ticks per bit (sw/programs/uart_tx.pasm)\n.wrap_target\n    pull                    ; wait for a byte\n    set pins, 0      [7]    ; start bit\nbitloop:\n    out pins, 1             ; data bit\n    jmp x--, bitloop [6]\n    set pins, 1      [5]    ; stop bit\n    set x, 7\n.wrap\n" },
    { id: "led", title: "Branch, same length",
      source: ".program bits\n; A WS2812-style bit: the branch on X decides the level, not the time.\n.side_set 1\n.wrap_target\n    pull               side 0\n    set y, 7           side 0\nbit:\n    out x, 1           side 0 [2]\n    jmp !x, zero       side 1 [1]\n    jmp next           side 1 [4]  ; a 1: 5 ticks\nzero:\n    nop                side 0 [4]  ; a 0: also 5 ticks\nnext:\n    jmp y--, bit       side 0\n.wrap\n" },
    { id: "count", title: "Loop counted by data",
      source: ".program late\n; The loop runs (data & 15) + 1 times, so the falling edge moves.\n.wrap_target\n    pull\n    out x, 4                ; X = low 4 bits of the word\n    set pins, 1\nhold:\n    jmp x--, hold\n    set pins, 0      [7]\n.wrap\n" },
  ];

  function rng(seed) {                      // mulberry32
    return () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Can this instruction word write pins or pin directions (any value)?
  function writesPins(word, sideCount) {
    if (sideCount) return true;
    const op = word >> 13, dst = (word >> 5) & 7;
    if (op === 3 || op === 7) return dst === 0 || dst === 4;          // out, set
    if (op === 5) return dst === 0 || (((word >> 3) & 3) !== 3 && dst === 4);   // mov
    return false;
  }

  // The pins a wait reads (wait gpio, wait pin, wait edge, and JMP_PIN for an armed `wake pin`).
  function waitPins(prog, cfg = CFG) {
    const c = PL.cfgOf(cfg), pins = new Set();
    prog.code.forEach((w) => {
      const op = w >> 13, src = (w >> 5) & 3, idx = w & 15;
      if (op === 1 && src === 0) pins.add(idx);
      else if (op === 1 && src === 1) pins.add((c.in_base + idx) & 15);
      else if (op === 1 && src === 3) pins.add((c.in_base + (idx & 7)) & 15);
      else if (op === 7 && ((w >> 5) & 7) === 5 && (w & 15) === 6) pins.add(c.jmp_pin & 15);
    });
    return [...pins].sort((a, b) => a - b);
  }
  const ENV_SEED = 0x5eed;   // the outside levels on the pins waits read: one draw, used by both runs

  // One run of `source` with the random data drawn from `seed`. `cfg`: the engine settings
  // (CFG unless a preset gives its own, as the playground's ?preset=dare-flagged does). `held`: the
  // input pins whose levels come from ENV_SEED instead (the pins waits read), the same in every run.
  function runOnce(source, seed, clocks = CLOCKS, cfg = CFG, held = []) {
    const r = rng(seed), env = rng(ENV_SEED);
    const mask = held.reduce((m, p) => (p >= 8 ? m | 1 << (p - 8) : m), 0);   // ui_in is pins 8-15
    const words = Array.from({ length: 256 }, () => Math.floor(r() * 65536));
    const ui = Array.from({ length: Math.ceil(clocks / 32) + 64 },
      () => (Math.floor(r() * 256) & ~mask) | (Math.floor(env() * 256) & mask));
    const ex = {
      engines: [{}, null], drain: [true, false],
      setup: (h) => h.send(0, words),
      service: (s) => { s.ui = ui[Math.floor(s.length / 32)]; },
    };
    const s = new PL.Session(ex, [source, null], [cfg, {}], {});
    const eng = s.core.engines[0], prog = s.progs[0], orig = eng.execute;
    const rec = { writes: [], state: [], exec: [] };
    let last = 0;
    eng.execute = function (pinIn, flags, imem, fx, mac) {
      const t = s.trace.length, d0 = this.delay, word = imem[this.fetchIndex()];
      if (d0 === 0) last = this.pc;
      orig.call(this, pinIn, flags, imem, fx, mac);
      if (d0 === 0 && !this.stalled && writesPins(word, prog.side_count)) rec.writes.push(t);
      rec.state[t] = this.pc * 4096 + this.delay * 2 + this.stalled;
      rec.exec[t] = last;
    };
    s.run(clocks);
    rec.trace = s.trace;
    rec.prog = prog;
    return rec;
  }

  const sourceLine = (source, n) => (source.split(/\r\n|\r|\n/)[n - 1] || "").split(/;|\/\//)[0].trim();

  // Run twice and compare. -> a verdict object for the page. opts.cfg and opts.pins: a preset's
  // own engine settings and the pins whose edges it shows (CFG and PINS otherwise).
  function dare(source, seeds = [1, 2], clocks = CLOCKS, opts = {}) {
    const cfg = opts.cfg || CFG, pins = opts.pins || PINS;
    let a, b, held;
    try {
      held = waitPins(P.assemble(source, "engine 0"), cfg);
      a = runOnce(source, seeds[0], clocks, cfg, held);
      b = runOnce(source, seeds[1], clocks, cfg, held);
    } catch (exc) {
      if (exc instanceof P.AsmError) return { kind: "error", line: exc.line || null, text: exc.message };
      throw exc;
    }
    const wa = new Set(a.writes), wb = new Set(b.writes);
    let moved = null;
    for (let t = 0; t < clocks; t++) if (wa.has(t) !== wb.has(t)) { moved = t; break; }
    let parted = null;
    for (let t = 0; t < clocks; t++) if (a.state[t] !== b.state[t]) { parted = t; break; }
    const lineOf = (t) => (t === null ? null : a.prog.lines[a.exec[t]] || null);
    const edges = (rec) => pins.flatMap((p) => rec.trace.edges(p).filter(([t]) => t > 0).map(([t]) => [t, p]));
    const ea = edges(a), eb = edges(b);
    const key = (e) => e[0] + ":" + e[1];
    const sb = new Set(eb.map(key)), sa = new Set(ea.map(key));
    const differ = ea.filter((e) => !sb.has(key(e))).length + eb.filter((e) => !sa.has(key(e))).length;
    // the first edge in either run on a tick where the other run writes no pin
    const off = [...ea.map((e) => [e[0], e[1], 0]).filter((e) => !wb.has(e[0])),
      ...eb.map((e) => [e[0], e[1], 1]).filter((e) => !wa.has(e[0]))].sort((x, y) => x[0] - y[0])[0] || null;
    const line = lineOf(parted);
    const out = {
      kind: off === null ? "held" : "moved", writesMoved: off === null ? moved : null, clocks, writes: a.writes.length, edges: [ea.length, eb.length], differ,
      parted, line, text: line ? sourceLine(source, line) : "", moved,
      edge: off ? { tick: off[0], pin: off[1], run: off[2] + 1 } : null, held,
      traces: [a.trace, b.trace],
    };
    // A data-dependent branch whose two paths take equal time (WS2812): reported, not counted.
    out.branched = off === null && parted !== null;
    return out;
  }

  const api = { CLOCKS, PINS, CFG, SETUP, PRESETS, dare, runOnce, writesPins, waitPins };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU_DARE = api;
})(typeof window !== "undefined" ? window : globalThis);
