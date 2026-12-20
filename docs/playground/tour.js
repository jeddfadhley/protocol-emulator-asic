// The playground's guided tour: its steps, the examples each step runs, and
// the measurements the tour panel shows. No DOM here: check_tour.js runs
// every step in node for sw/tests/test_playground.py.
(function (root) {
  "use strict";
  const P = root.PEMU || require("./pemu.js");
  const DATA = root.PEMU_DATA || require("./data.js");
  const PL = root.PEMU_PLAY || require("./play.js");

  const TX = 12, SCK = 8, MOSI = 9, LED = 8;
  const SITE = "../";
  const bytesOf = (s) => [...s].map((ch) => ch.charCodeAt(0) & 0xff);
  const label = (v) => (v >= 32 && v < 127 ? String.fromCharCode(v) : "0x" + v.toString(16).padStart(2, "0"));

  // ------------------------------------------------------------ examples

  // uart_tx on engine 0 (pin 12), and uart_rx reading it back on engine 1
  // through the loopback unless rx is false. `div` is the clock divider.
  function uartExample({ div = 3, text = "Hi", bytes = null, rx = true, summary = "" } = {}) {
    const tx = { prog: "uart_tx", cfg: { clkdiv: div, out_base: TX, set_base: TX, set_count: 1, out_right: true, x: 7 } };
    const ex = {
      id: "tour-uart", title: "Serial (tour)", tour: true, div,
      summary: summary || "Engine 0 runs uart_tx, the serial-port program. Each byte is a low start bit, 8 data bits and a high stop bit.",
      engines: [tx, rx ? { prog: "uart_rx", cfg: { clkdiv: div, in_base: TX, jmp_pin: TX, in_right: true } } : null],
      loopback: rx, pinSet: 1 << TX, drain: [false, rx],
      inputs: bytes ? [] : [{ id: "text", label: "Text to send", value: text }],
      setup: (h, inp) => h.send(0, bytes || bytesOf(inp.text)),
      clocks(inp, cfgs) {
        const d = cfgs ? Math.max(...cfgs.slice(0, rx ? 2 : 1).map((c) => (c && c.clkdiv) || 0)) : this.div;
        return ((bytes ? bytes.length : inp.text.length) + 2) * 10 * 8 * (d + 1);
      },
      pins: [[TX, "TX (pin 12)"]],
      note: "",
      decode(s) {
        const cpb = 8 * (s.cfgs[0].clkdiv + 1);
        const out = { marks: PL.decodeUart(s.trace, TX, cpb).map((f) => ({ start: f.start, end: f.end, pin: TX, label: label(f.value), bad: !f.ok })) };
        if (rx) out.text = { label: "Engine 1 read back", value: s.received[1].map((w) => String.fromCharCode(w & 0xff)).join("") };
        return out;
      },
    };
    return ex;
  }

  // SPI bytes on MOSI, read at each SCK rise, 8 bits MSB first.
  function decodeSpi(tr) {
    const rises = tr.edges(SCK).filter(([t, l]) => l === 1 && t > 0).map(([t]) => t);
    const out = [];
    for (let i = 0; i + 8 <= rises.length; i += 8) {
      let v = 0;
      for (let k = 0; k < 8; k++) v = (v << 1) | tr.bit(rises[i + k], MOSI);
      const bit = i + 8 < rises.length ? rises[i + 8] - rises[i + 7] : rises[i + 7] - rises[i + 6];
      out.push({ start: rises[i] - bit / 2, end: rises[i + 7] + bit / 2, value: v });
    }
    return out;
  }

  const SPI_BYTES = [0xA5, 0x3C, 0x0F, 0xC3, 0x5A, 0x99];
  function dualExample(text = "Hi") {
    const ex = uartExample({ text, rx: false });
    return Object.assign(ex, {
      id: "tour-dual", title: "Serial + SPI (tour)",
      summary: "Engine 0 runs uart_tx (serial) and engine 1 runs spi_master (SPI), at the same time and on separate pins.",
      engines: [ex.engines[0], { prog: "spi_master", cfg: { clkdiv: 3, out_base: MOSI, side_base: SCK, in_base: 15,
        autopull: true, autopush: true, pull_thresh: 8, push_thresh: 8 } }],
      drain: [false, true],
      setup: (h, inp) => { h.send(0, bytesOf(inp.text)); h.send(1, SPI_BYTES.map((b) => b << 8)); },
      pins: [[TX, "UART TX (12)"], [SCK, "SPI SCK (8)"], [MOSI, "SPI MOSI (9)"]],
      decode(s) {
        const marks = PL.decodeUart(s.trace, TX, 8 * (s.cfgs[0].clkdiv + 1)).map((f) => ({ start: f.start, end: f.end, pin: TX, label: label(f.value), bad: !f.ok }));
        decodeSpi(s.trace).forEach((b) => marks.push({ start: b.start, end: b.end, pin: MOSI, label: "0x" + b.value.toString(16).toUpperCase().padStart(2, "0") }));
        return { marks };
      },
    });
  }

  const BLINK = ".program blink\n; An LED on pin 8 (side-set): on for 8 ticks, off for 8.\n.side_set 1\n.wrap_target\n" +
    "    nop  side 1 [7]   ; LED on: 1 tick + 7 extra\n    nop  side 0 [7]   ; LED off: 1 tick + 7 extra\n.wrap\n";
  function blinkExample() {
    return {
      id: "tour-blink", title: "Blink (tour)", tour: true,
      summary: "Your program runs on engine 0. Pin 8 is the LED.",
      engines: [{ source: BLINK, cfg: { side_base: LED } }, null],
      clocks: () => 200,
      pins: [[LED, "LED (pin 8)"]],
      note: "",
      decode() { return {}; },
    };
  }

  // ------------------------------------------------------------ measuring

  // Run `s` for n clocks exactly as Session.run does, and record every
  // instruction engine `e` completes: [{clock, pc}]. An instruction runs on
  // a tick when the engine has no delay left; it completes unless it stalls.
  function runRecorded(s, n, e = 0) {
    const g = s.core.engines[e];
    const issues = [];
    const clock = s.clock;
    s.clock = function (bus) {
      const pc = g.pc, delay = g.delay, time = g.time;
      const r = clock.call(s, bus);
      if (s.recording && g.time !== time && delay === 0 && !g.stalled) issues.push({ clock: s.trace.length - 1, pc });
      return r;
    };
    try { s.run(n); } finally { delete s.clock; }
    return issues;
  }

  // What each instruction of engine e did to `pin`: for every pc, the runs
  // of it [{clock, tick, edge, level}], with ticks counted from `t0`.
  function instructionEdges(s, issues, pin, t0, div) {
    const tr = s.trace;
    const by = {};
    issues.forEach(({ clock, pc }) => {
      const level = tr.bit(clock, pin);
      const edge = clock > 0 && level !== tr.bit(clock - 1, pin);
      (by[pc] = by[pc] || []).push({ clock, tick: (clock - t0) / (div + 1), edge, level });
    });
    return by;
  }

  // Plain-English notes for the lines of uart_tx, by what the line says.
  const GLOSS = [
    [/^pull\b/, "Wait for the next byte from the host. The line stays high (idle)."],
    [/^set pins, 0/, "Start bit: pull TX low. [7] holds it for 8 ticks in all."],
    [/^out pins, 1/, "Put the next data bit on TX. It makes an edge only when the bit differs from the last one."],
    [/^jmp x--/, "Loop for 8 bits. [6] pads each bit to exactly 8 ticks."],
    [/^set pins, 1/, "Stop bit: TX high, so the next start bit is always a falling edge."],
    [/^set x, 7/, "Reset the bit counter for the next byte."],
  ];
  function gloss(text) {
    const t = text.replace(/;.*/, "").trim();
    const g = GLOSS.find(([re]) => re.test(t));
    return g ? g[1] : "";
  }

  // The instructions of a program as {pc, line, text}.
  function instructions(source) {
    const p = P.assemble(source);
    const src = source.split(/\r\n|\r|\n/);
    return p.lines.map((ln, pc) => ({ pc, line: ln, text: src[ln - 1].replace(/;.*/, "").replace(/^\s*\w+:\s*/, "").trim().replace(/\s+/g, " ") }));
  }

  // Step 1's run: "Hi" sent once, with every instruction's edges.
  function anatomy(text = "Hi", src = DATA.programs.uart_tx, cfg = null) {
    const ex = uartExample({ text, rx: false });
    if (cfg) ex.div = cfg.clkdiv;
    const inputs = { text };
    const s = new PL.Session(ex, [src, ""], [cfg || ex.engines[0].cfg, {}], inputs);
    const issues = runRecorded(s, ex.clocks(inputs));
    const ins = instructions(src);
    const start = ins.find((i) => /^set pins, 0/.test(i.text));
    const first = start && issues.find((i) => i.pc === start.pc);
    const edges = s.trace.edges(TX).filter(([t]) => t > 0);
    const t0 = first ? first.clock : (edges.length ? edges[0][0] : 0);
    return { ex, session: s, issues, t0, div: ex.div, by: instructionEdges(s, issues, TX, t0, ex.div), ins };
  }

  // Step 2: one run per byte, the same program each time: `src` and `cfg`
  // are the editor's (the stock uart_tx by default). Returns the traces and
  // whether every edge of every run lies on the bit grid of run 0. Every run
  // must start with a falling edge (the start bit): no signal checks nothing.
  function overlay(bytes, div = 3, src = DATA.programs.uart_tx, cfg = null) {
    const runs = bytes.map((b) => {
      const ex = uartExample({ div, bytes: [b], rx: false });
      const s = new PL.Session(ex, [src, ""], [cfg || ex.engines[0].cfg, {}], {});
      s.run(ex.clocks({}));
      const e = s.trace.edges(TX).filter(([t]) => t > 0);
      return { byte: b, trace: s.trace, session: s, edges: e.map(([t]) => t), fall: e.length > 0 && e[0][1] === 0 };
    });
    const cpb = 8 * (div + 1);
    const t0 = runs[0].edges[0];
    const all = new Set();
    runs.forEach((r) => r.edges.forEach((t) => all.add(t)));
    const times = [...all].sort((a, b) => a - b);
    const sameStart = runs.every((r) => r.edges[0] === t0);
    const onGrid = times.every((t) => (t - t0) % cpb === 0 && t - t0 <= 9 * cpb);
    const count = runs.reduce((n, r) => n + r.edges.length, 0);
    const empty = runs.some((r) => !r.edges.length), started = runs.every((r) => r.fall);
    return { runs, t0, cpb, times, sameStart, onGrid, empty, started, ok: !empty && started && sameStart && onGrid, count };
  }

  // Step 3: the shortest gap between TX edges. One bit only when some bit
  // differs from the next: the reader's text may not have one ("0" has no
  // single-bit run), so the page measures CAL, whose bits alternate.
  const CAL = 0x55;
  function bitClocks(tr) {
    const e = tr.edges(TX).filter(([t]) => t > 0).map(([t]) => t);
    let best = Infinity;
    for (let i = 1; i < e.length; i++) best = Math.min(best, e[i] - e[i - 1]);
    return best === Infinity ? null : best;
  }
  // One bit, in clocks, of the editor's program sending CAL on its own (null: no two edges).
  function calBitClocks(div = 3, src = DATA.programs.uart_tx, cfg = null) {
    const ex = uartExample({ div, bytes: [CAL], rx: false });
    const s = new PL.Session(ex, [src, ""], [Object.assign({}, cfg || ex.engines[0].cfg, { clkdiv: div }), {}], {});
    s.run(ex.clocks({}));
    return bitClocks(s.trace);
  }
  const baud = (div) => PL.CLK_HZ / (8 * (div + 1));

  // Step 4: the UART edges with and without engine 1 busy on SPI. `sources`
  // and `cfgs` are the editor's (engine 0's UART, engine 1's SPI); the stock
  // programs by default. The solo run is the same engine 0 with engine 1 off.
  function independence(text = "Hi", sources = null, cfgs = null) {
    const run = (ex) => {
      const inputs = { text };
      const src = ex.engines.map((e, i) => (!e ? "" : sources && sources[i] != null ? sources[i] : DATA.programs[e.prog]));
      const cfg = ex.engines.map((e, i) => (!e ? {} : cfgs && cfgs[i] ? cfgs[i] : e.cfg));
      const s = new PL.Session(ex, src, cfg, inputs);
      s.run(ex.clocks(inputs, cfg));
      return s;
    };
    const solo = run(uartExample({ text, rx: false })), dual = run(dualExample(text));
    const a = solo.trace.edges(TX).map(([t, l]) => t + ":" + l).join(" ");
    const b = dual.trace.edges(TX).map(([t, l]) => t + ":" + l).join(" ");
    return { same: a === b, edges: solo.trace.edges(TX).length - 1, spi: decodeSpi(dual.trace).map((x) => x.value) };
  }

  // Step 5: the LED's period in clocks, if it blinks steadily.
  function blinkPeriod(tr) {
    const rises = tr.edges(LED).filter(([t, l]) => l === 1 && t > 0).map(([t]) => t);
    if (rises.length < 3) return null;
    const p = rises[1] - rises[0];
    return rises.every((t, i) => i === 0 || t - rises[i - 1] === p) ? p : null;
  }
  const BLINK_TARGET = 8;

  // ------------------------------------------------------------ steps

  const STEPS = [
    { id: "program", title: "UART transmitter",
      text: "Chronium has no serial-port circuit. The six-instruction program on the left sends serial data. Click an instruction, here or in the editor, to see the edges it makes on the TX pin and the tick each one lands on." },
    { id: "data", title: "UART bit boundaries",
      text: "The same program sent eight random bytes, one run each, drawn on top of each other. The bits differ, yet every edge falls on the same 8-tick grid. For this UART program, a shared schedule of byte pushes gives the same permitted write times for every byte value." },
    { id: "speed", title: "Change the speed",
      text: "The program counts ticks, not seconds. One number, the clock divider, sets how long a tick is: the chip's 50 MHz clock divided by (divider + 1). Change it and the same program talks at a new speed. Try 53: about 115,200 baud, a PC serial port's speed." },
    { id: "two", title: "Two engines at once",
      text: "This example uses two of the three engines. Here engine 0 sends serial text while engine 1 sends bytes over SPI, the clock-and-data bus used by sensors and memory chips. Compare the serial trace in this example with its single-engine run." },
    { id: "own", title: "Make your own",
      text: "This program blinks an LED on pin 8: on for 8 ticks, then off for 8. Each [7] means \"wait 7 extra ticks\". Your challenge: make it blink twice as fast. Edit the program on the left; it reruns as you type." },
    { id: "next", title: "Where next",
      text: "Inspect the measurements, try another program or read the timing proof.",
      links: [
        ["https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/timing-table.md", "Timing table", "The timing tool's verdict on every shipped program."],
        [SITE + "writeup.html", "The write-up", "How Chronium works and how it was checked."],
        [SITE + "verification.html#timing-proof", "Timing proof", "Assumptions and pad assertions."],
        [SITE + "results.html", "Blind protocols", "Programs written from the manual alone."],
        [SITE + "demos.html", "Demos", "Video and a DMX-to-WS2812 bridge on the same engines."],
        ["#vga", "Keep playing", "A VGA picture made by two programs."],
      ] },
  ];

  const api = { STEPS, TX, SCK, MOSI, LED, BLINK, BLINK_TARGET, SPI_BYTES, uartExample, dualExample, blinkExample,
    decodeSpi, runRecorded, instructionEdges, instructions, gloss, anatomy, overlay, bitClocks, calBitClocks, CAL, baud,
    independence, blinkPeriod, bytesOf };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU_TOUR = api;
})(typeof window !== "undefined" ? window : globalThis);
