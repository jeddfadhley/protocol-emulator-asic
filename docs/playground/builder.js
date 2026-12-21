// One wire on pin 8. Both compilers emit a small program and its packet RAM
// contents. Engine 0 starts after one recorded enable clock at idle.
(function (root) {
  "use strict";
  const PL = root.PEMU_PLAY || require("./play.js");
  const PIN = 8;
  const PRESETS = {
    "UART-like": { idle: 1, start: 0, startTicks: 8, shape: "level", bitTicks: 8,
      order: "lowest", bits: 8, parity: "none", stop: 1, stopTicks: 8, gap: 0 },
    "pulse width (like WS2812)": { idle: 0, start: 0, startTicks: 6, shape: "pulse", high0: 3, low0: 7, high1: 7, low1: 3,
      order: "highest", bits: 8, parity: "none", stop: 0, stopTicks: 6, gap: 2 },
    "pulse distance (like NEC IR)": { idle: 0, start: 1, startTicks: 16, shape: "pulse", high0: 2, low0: 2, high1: 2, low1: 6,
      order: "lowest", bits: 8, parity: "none", stop: 1, stopTicks: 2, gap: 8 },
  };

  function validate(d, text) {
    const between = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;
    if (d.shape !== undefined && !["level", "pulse"].includes(d.shape))
      throw Error("Choose a bit shape from the menu.");
    const lengths = d.shape === "level" ? [d.bitTicks] : [d.high0, d.low0, d.high1, d.low1];
    if (![...lengths, d.startTicks, d.stopTicks].every(n => between(n, 1, 32)))
      throw Error("Use whole lengths from 1 to 32 ticks.");
    if (!between(d.gap, 0, 32)) throw Error("Use a gap from 0 to 32 whole ticks.");
    if (![d.idle, d.start, d.stop].every(v => v === 0 || v === 1) || !between(d.bits, 5, 8)
        || !["lowest", "highest"].includes(d.order) || !["even", "odd", "none"].includes(d.parity))
      throw Error("Choose a level, bit count, order and parity from the menus.");
    if (d.shape !== "level" && d.high0 === d.high1 && d.low0 === d.low1)
      throw Error("The receiver cannot tell 0 from 1. Change a high or low length.");
    if (!text.length || text.length > 16 || /[^\x00-\x7f]/.test(text))
      throw Error("Type 1 to 16 ASCII characters. Try Hi!");
  }

  function frames(d, text) {
    const out = [];
    for (const ch of text) {
      const value = ch.charCodeAt(0);
      const chunks = [value & ((1 << d.bits) - 1)];
      if (d.bits < 7) chunks.push(value >> d.bits);
      if (d.order === "highest") chunks.reverse();
      for (const chunk of chunks) {
        const bits = Array.from({length: d.bits}, (_, k) => (chunk >> k) & 1);
        if (d.order === "highest") bits.reverse();
        if (d.parity !== "none") bits.push(bits.reduce((p, b) => p ^ b, Number(d.parity === "odd")));
        out.push(bits);
      }
    }
    return out;
  }

  // Equal pulse totals give three intervals: high, selected by data, low.
  // Level bits need only the data interval. One FIFO word per frame:
  // optional high prefix, one selector per bit, then the
  // next start level. On the last word that level is idle. Autopull then
  // stalls at the top of the loop without touching the pin.
  function fixed(d, data) {
    const pulse = d.shape !== "level";
    const hi = pulse ? Math.min(d.high0, d.high1) : 0;
    const lo = pulse ? Math.min(d.low0, d.low1) : 0;
    const middle = pulse ? Math.abs(d.high0 - d.high1) : d.bitTicks;
    const invert = Number(pulse && d.high0 > d.high1);
    const prefix = Number(pulse), count = data[0].length;
    const lines = [".program one_wire", "; Engine 0 drives pin 8. Each delay adds ticks."];
    function set(level, ticks, what) {
      if (ticks) lines.push(`    set pins, ${level} [${ticks - 1}]  ; ${what}`);
    }
    set(d.idle, 2, "idle");
    set(d.start, d.startTicks, "start");
    lines.push(".wrap_target");
    for (let i = 0; i < count; ++i) {
      const label = i === d.bits ? "parity" : "bit " + (i + 1);
      if (pulse) lines.push(`    ${i ? "set pins, 1" : "out pins, 1"} [${hi - 1}]  ; ${label} starts high`);
      lines.push(`    out pins, 1 [${middle - 1}]  ; ${pulse ? "stay high for a " + (1 - invert) : label}`);
      set(0, lo, "end low");
    }
    set(d.stop, d.stopTicks, "stop");
    set(d.idle, d.gap, "gap");
    lines.push(`    out pins, 1 [${d.startTicks - 1}]  ; next start or idle`, ".wrap");
    const words = data.map((bits, i) => {
      let word = prefix;
      bits.forEach((b, k) => { word |= (b ^ invert) << (k + prefix); });
      return word | (i + 1 === data.length ? d.idle : d.start) << (count + prefix);
    });
    return {lines, words, cfg: {out_base: PIN, set_base: PIN, set_count: 1, pull_thresh: count + prefix + 1}};
  }

  // Unequal totals need different paths. Each nibble selects a routine
  // within words 0..15. The last instruction drives the pin AND jumps,
  // so even a one-tick low works. Side-set leaves four delay bits.
  function variable(d, data) {
    const lines = [".program one_wire", ".side_set 1", "; Each group of four bits selects the next pulse on pin 8."];
    let pc = 0;
    function drive(level, ticks, op) {
      if (ticks > 16) { drive(level, 16, "nop"); ticks -= 16; }
      lines.push(`    ${op} side ${level} [${ticks - 1}]`);
      pc++;
    }
    function pulse(name, level, ticks, low) {
      const addr = pc;
      lines.push(name + ":");
      if (low) drive(1, ticks, "nop");
      drive(level, low || ticks, "out pc, 4");
      return addr;
    }
    drive(d.idle, 2, "out pc, 4");
    const start = pulse("start", d.start, d.startTicks);
    const bit = [pulse("zero", 0, d.high0, d.low0), pulse("one", 0, d.high1, d.low1)];
    const stop = pulse("stop", d.stop, d.stopTicks);
    const gap = d.gap && pulse("gap", d.idle, d.gap);
    const end = pc;
    if (end > 15) throw Error("The program needs more than 16 jump targets.");
    // Even an unused four-bit address must land inside the program.
    lines.push("idle:");
    for (; pc < 16; pc++) lines.push(`    jmp idle side ${d.idle}`);
    const tokens = [];
    for (const bits of data) {
      tokens.push(start, ...bits.map(b => bit[b]), stop);
      if (gap) tokens.push(gap);
    }
    tokens.push(end);
    const words = Array(Math.ceil(tokens.length / 4)).fill(0);
    tokens.forEach((a, i) => { words[i >> 2] |= a << (4 * (i % 4)); });
    return {lines, words, cfg: {side_base: PIN}};
  }

  function compile(d, text) {
    validate(d, text);
    const data = frames(d, text);
    const totals = d.shape === "level" ? [d.bitTicks, d.bitTicks] : [d.high0 + d.low0, d.high1 + d.low1];
    const timing = totals[0] === totals[1] ? "fixed" : "variable";
    const {lines, words, cfg} = (timing === "fixed" ? fixed : variable)(d, data);
    let ticks = 8; // four idle clocks at each end, including enable
    for (const bits of data) {
      ticks += d.startTicks + d.stopTicks + d.gap;
      for (const b of bits) ticks += totals[b];
    }
    const engine = {source: lines.join("\n") + "\n", cfg: PL.cfgOf({...cfg, out_right: true, autopull: true})};
    return {
      id: "custom", timing, totals, words, engines: [engine], pins: [[PIN, "Pin 8"]], pinSet: d.idle << PIN,
      summary: "Engine 0 sends your message on pin 8. Change the message or design in the builder above.",
      note: "The builder packs your message into packet memory. The chip feeds those words to the program as it runs.",
      setup(h) { h.ramWrite(0, words); h.dmaWide(0, 0, words.length); },
      clocks: () => ticks - 1, // Session already recorded enable
      expect: () => text, expectFrom: "the receiver read",
      decode(s) {
        // Stepping in the editor can extend the idle period after the capture.
        const r = decode(d, s.trace, Math.min(ticks, s.length));
        return {marks: r.marks, text: {label: "Decoded", value: r.text}, error: r.error};
      },
    };
  }

  // Receiver input is the complete capture, including its four idle ticks
  // at each end. No source, FIFO words, character count or sent text.
  function decode(d, trace, length = trace.length) {
    let wire = "";
    for (let i = 0; i < length; i++) wire += trace.bit(i, PIN);
    const idle = String(d.idle).repeat(4);
    const start = String(d.start).repeat(d.startTicks);
    const tail = String(d.stop).repeat(d.stopTicks) + String(d.idle).repeat(d.gap);
    const shapes = [0, 1].map(b => d.shape === "level" ? String(b).repeat(d.bitTicks)
      : "1".repeat(d["high" + b]) + "0".repeat(d["low" + b]));
    const width = d.bits + Number(d.parity !== "none");
    let at = 4, text = "";
    const marks = [];
    const fail = () => ({text, marks, error: `The signal breaks the pattern near tick ${at}.`});
    if (!wire.startsWith(idle)) return fail();
    while (at < wire.length - 4) {
      const from = at;
      let value = 0;
      for (let part = 0; part < (d.bits < 7 ? 2 : 1); part++) {
        if (!wire.startsWith(start, at)) return fail();
        at += start.length;
        let chunk = 0, ones = 0;
        for (let i = 0; i < width; i++) {
          const last = i === width - 1;
          const b = shapes.findIndex(shape => {
            if (!wire.startsWith(shape, at)) return false;
            if (shapes[0].length === shapes[1].length) return true;
            // Variable low pulses can merge with the stop, gap and start.
            // Look up to the next high, or match the exact end of capture.
            const next = at + shape.length;
            if (!last) return wire[next] === "1";
            return (next + tail.length + start.length + 4 < wire.length && wire.startsWith(tail + start + "1", next))
              || (next + tail.length + 4 === wire.length && wire.startsWith(tail + idle, next));
          });
          if (b < 0) return fail();
          at += shapes[b].length;
          ones += b;
          if (i < d.bits) chunk |= b << (d.order === "lowest" ? i : d.bits - i - 1);
        }
        if (d.parity !== "none" && ones % 2 !== Number(d.parity === "odd")) return fail();
        value = d.order === "lowest" ? value | (chunk << (part * d.bits)) : (value << d.bits) | chunk;
        if (!wire.startsWith(tail, at)) return fail();
        at += tail.length;
      }
      if (value > 127) return fail();
      text += String.fromCharCode(value);
      marks.push({pin: PIN, start: from, end: at - d.gap, label: String.fromCharCode(value)});
    }
    if (wire.slice(at) !== idle || !text) return fail();
    return {text, marks};
  }

  function run(ex) {
    const engine = ex.engines[0];
    const s = new PL.Session(ex, [engine.source, "", ""], [engine.cfg, {}, {}], {});
    s.run(ex.clocks());
    return s;
  }

  const api = {PRESETS, compile, decode, run};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU_BUILDER = api;
})(typeof window !== "undefined" ? window : globalThis);
