// The playground's presets: links that load a shipped program with its settings and data
// (index.html?preset=NAME). Each preset runs a program from sw/programs/ (Maple Bus: from
// stranger/maple_bus/) exactly as it is in the repo: the page adds settings and data only.
// No DOM here: check_presets.js runs every preset in node for sw/tests/test_playground.py.
//
// Three kinds:
//  - EXAMPLES: loaded into the editor like the page's own examples (play.js), with a decoder;
//  - ALIASES: a preset name for one of the page's own examples;
//  - DARES: loaded into "Try to make data move an edge" (dare.js), which runs at once.
(function (root) {
  "use strict";
  const P = root.PEMU || require("./pemu.js");
  const DATA = root.PEMU_DATA || require("./data.js");
  const PL = root.PEMU_PLAY || require("./play.js");
  const DR = root.PEMU_DARE || require("./dare.js");

  const bytesOf = (s) => [...s].map((ch) => ch.charCodeAt(0) & 0xff);
  const hexBytes = (s, max) => (s.match(/[0-9a-fA-F]{1,2}/g) || []).slice(0, max).map((h) => parseInt(h, 16));
  const hx = (v) => v.toString(16).toUpperCase().padStart(2, "0");
  const UART_DIV = 3, UART_CPB = 8 * (UART_DIV + 1);   // as the page's serial example

  // ---------------------------------------------------------------- UART receive: the page sends

  // The levels the page drives on the RX pin, one per bit: idle, then 8N1 frames LSB first.
  function uartLevels(bytes) {
    const out = [1, 1];
    bytes.forEach((b) => { out.push(0); for (let k = 0; k < 8; k++) out.push((b >> k) & 1); out.push(1); });
    return out.concat([1, 1]);
  }

  // ---------------------------------------------------------------- I2C

  // i2c_master's word for one byte (sw/pemu/scenarios.py i2c_word).
  const i2cWord = (data, start, stop) => (start ? 1 << 15 : 0) | ((~data & 0xff) << 7) | (stop ? 1 << 5 : 0);

  // START, bytes (9 clocks each: 8 data, MSB first, then ACK) and STOP, read from SDA and SCL.
  function decodeI2c(tr, sda, scl) {
    const ev = [];
    let cur = null;
    for (let i = 1; i < tr.n; i++) {
      const a = tr.vals[i - 1], b = tr.vals[i], t = tr.times[i];
      const c0 = (a >> scl) & 1, c1 = (b >> scl) & 1, d0 = (a >> sda) & 1, d1 = (b >> sda) & 1;
      if (c0 && c1 && d0 !== d1) {            // SDA changes while SCL is high: START or STOP
        ev.push({ kind: d1 ? "stop" : "start", t });
        cur = null;
      } else if (!c0 && c1) {                 // SCL rises: a bit
        if (!cur) { cur = { kind: "byte", t, bits: [] }; ev.push(cur); }
        cur.bits.push(d1);
        if (cur.bits.length === 9) {
          cur.value = cur.bits.slice(0, 8).reduce((v, x) => (v << 1) | x, 0);
          cur.ack = cur.bits[8] === 0;
          cur.end = t;
          cur = null;
        }
      }
    }
    return ev.filter((e) => e.kind !== "byte" || e.bits.length === 9);
  }

  // ---------------------------------------------------------------- CAN (sw/pemu/can.py)

  function crc15(bits) {
    let crc = 0;
    for (const b of bits) {
      const fb = b ^ ((crc >> 14) & 1);
      crc = (crc << 1) & 0x7fff;
      if (fb) crc ^= 0x4599;
    }
    return crc;
  }
  const bitsOf = (v, n) => Array.from({ length: n }, (_, i) => (v >> (n - 1 - i)) & 1);
  function canFields(ident, data) {
    const bits = [0, ...bitsOf(ident, 11), 0, 0, 0, ...bitsOf(data.length, 4)];
    data.forEach((b) => bits.push(...bitsOf(b, 8)));
    return bits.concat(bitsOf(crc15(bits), 15));
  }
  function stuff(bits) {
    const out = [];
    let run = 0, last = null;
    for (const b of bits) {
      out.push(b);
      run = b === last ? run + 1 : 1;
      last = b;
      if (run === 5) { out.push(1 - b); last = 1 - b; run = 1; }
    }
    return out;
  }
  // can_tx's words: the bit count - 1, then [level, monitor] pairs, LSB first (can.py tx_words).
  function canWords(ident, data) {
    const body = stuff(canFields(ident, data));
    const levels = body.concat([1, 1, 1, 1, 1, 1, 1, 1, 1, 1]);
    const ackSlot = body.length + 1;
    const words = [levels.length - 1];
    for (let i = 0; i < levels.length; i += 8) {
      let w = 0;
      for (let k = 0; k < 8 && i + k < levels.length; k++) {
        const mon = levels[i + k] === 1 && i + k !== ackSlot ? 1 : 0;
        w |= (levels[i + k] | mon << 1) << (2 * k);
      }
      words.push(w);
    }
    return words;
  }
  // The bus levels on `pin`, one per bit from the start of frame, sampled mid-bit, destuffed and
  // read as a standard frame: its fields with the ticks they span, or an error.
  function decodeCan(tr, pin, bitClocks) {
    const sof = tr.edges(pin).find(([t, l]) => t > 0 && l === 0);
    if (!sof) return { error: "no start of frame" };
    const t0 = sof[0], lv = [];
    for (let t = t0 + (bitClocks >> 1); t < tr.length; t += bitClocks) lv.push(tr.bit(t, pin));
    const raw = [], at = [];
    let run = 0, last = null, i = 0, need = null;
    while (need === null || raw.length < need) {
      if (i >= lv.length) return { error: "frame cut short" };
      const b = lv[i++];
      if (run === 5) {
        if (b === last) return { error: "stuff error" };
        run = 1; last = b; continue;
      }
      run = b === last ? run + 1 : 1; last = b;
      raw.push(b); at.push(i - 1);
      if (raw.length === 19) {
        const dlc = Math.min(raw.slice(15, 19).reduce((v, x) => (v << 1) | x, 0), 8);
        need = 19 + (raw[12] ? 0 : 8 * dlc) + 15;
      }
    }
    if (run === 5) i++;                       // a stuff bit after the CRC
    const num = (a, b) => raw.slice(a, b).reduce((v, x) => (v << 1) | x, 0);
    const ident = num(1, 12), dlc = Math.min(num(15, 19), 8);
    const data = Array.from({ length: raw[12] ? 0 : dlc }, (_, k) => num(19 + 8 * k, 27 + 8 * k));
    const crc = num(need - 15, need), crcOk = crc15(raw.slice(0, need - 15)) === crc;
    const span = (a, b) => [t0 + at[a] * bitClocks, t0 + (at[b - 1] + 1) * bitClocks];
    const fields = [["SOF", span(0, 1)], ["ID " + ident.toString(16).toUpperCase(), span(1, 12)],
      ["DLC " + dlc, span(15, 19)], ...data.map((d, k) => [hx(d), span(19 + 8 * k, 27 + 8 * k)]),
      ["CRC " + crc.toString(16).toUpperCase().padStart(4, "0"), span(need - 15, need)]];
    const ackAt = t0 + (i + 1) * bitClocks;
    const ack = lv[i + 1] === 0;
    fields.push([ack ? "ACK" : "no ACK", [ackAt, ackAt + bitClocks]]);
    return { ident, data, crc, crcOk, ack, fields };
  }

  // ---------------------------------------------------------------- Maple Bus

  // Bits from the two clock-data lines after the start pattern: in phase 1 SDCKA falls and the
  // bit is on SDCKB, in phase 2 SDCKB falls and the bit is on SDCKA. -> [{t, bit}]
  function decodeMapleBits(tr, a, b) {
    const out = [];
    let phase = "idle", pulses = 0;
    for (let i = 1; i < tr.n; i++) {
      const p = tr.vals[i - 1], v = tr.vals[i], t = tr.times[i];
      const aFell = ((p >> a) & 1) && !((v >> a) & 1), bFell = ((p >> b) & 1) && !((v >> b) & 1);
      const aRose = !((p >> a) & 1) && ((v >> a) & 1);
      if (phase === "idle") { if (aFell && ((v >> b) & 1)) { phase = "start"; pulses = 0; } continue; }
      if (phase === "start") {
        if (bFell) pulses++;
        if (aRose && pulses >= 4) phase = "data";
        continue;
      }
      // the two phases alternate: SDCKB also changes in phase 1, when it carries the bit
      if (aFell && !(out.length & 1)) out.push({ t, bit: (v >> b) & 1 });
      else if (bFell && (out.length & 1)) out.push({ t, bit: (v >> a) & 1 });
    }
    return out;
  }
  const MAPLE_HDR = [0x3f, 0x2c, 0x51];     // source AP, destination AP, command
  function mapleFrame(inp) {
    const data = hexBytes(inp.data || "", 32);
    while (data.length % 4) data.push(0);
    return [data.length / 4, ...MAPLE_HDR, ...data];
  }

  // ---------------------------------------------------------------- examples

  const EXAMPLES = [
    {
      id: "uart-send",
      title: "UART send",
      summary: "Engine 0 runs the shipped UART transmitter on pin 8. The page decodes the pin.",
      engines: [{ prog: "uart_tx", cfg: { clkdiv: UART_DIV, out_base: 8, set_base: 8, set_count: 1, out_right: true, x: 7 } }, null],
      pinSet: 1 << 8,
      inputs: [{ id: "text", label: "Text to send", value: "Hello, judges" }],
      setup: (h, inp) => h.send(0, bytesOf(inp.text)),
      clocks: (inp) => (inp.text.length + 2) * 10 * UART_CPB,
      expect: (inp) => inp.text, expectFrom: "the decoder read",
      pins: [[8, "TX (pin 8)"]],
      note: "sw/programs/uart_tx.pasm as shipped. Each TX FIFO word sends its low byte: a low start bit, 8 data bits, least significant first, and a high stop bit, 8 ticks each. Change the text and run again: the edges move only to the ticks the program fixes.",
      decode(s) {
        const frames = PL.decodeUart(s.trace, 8, UART_CPB);
        const text = frames.map((f) => String.fromCharCode(f.value)).join("");
        return {
          marks: frames.map((f) => ({ start: f.start, end: f.end, pin: 8, label: f.value >= 32 && f.value < 127 ? String.fromCharCode(f.value) : "0x" + hx(f.value), bad: !f.ok })),
          text: { label: "Decoded from pin 8", value: text },
        };
      },
    },
    {
      id: "uart-receive",
      title: "UART receive",
      summary: "The page plays a UART sender into pin 15; engine 0 runs the shipped UART receiver.",
      engines: [{ prog: "uart_rx", cfg: { clkdiv: UART_DIV, in_base: 15, jmp_pin: 15, in_right: true } }, null],
      drain: [true, false],
      inputs: [{ id: "text", label: "Text the page sends", value: "Sent by the page" }],
      setup: (h, inp, s) => { s.rxLevels = uartLevels(bytesOf(inp.text)); },
      // the sender: one bit per 32 clocks on ui_in[7] (pin 15), set when the host's work runs
      service(s) {
        const k = Math.floor(s.length / UART_CPB), lv = s.rxLevels;
        s.ui = 0x7f | ((k < lv.length ? lv[k] : 1) << 7);
      },
      clocks: (inp) => uartLevels(bytesOf(inp.text)).length * UART_CPB,
      expect: (inp) => inp.text, expectFrom: "engine 0 read",
      pins: [[15, "RX (pin 15, driven by the page)"]],
      note: "sw/programs/uart_rx.pasm as shipped. The page is the sender: it drives pin 15 (ui_in[7]) with 8N1 frames of the text, 8 ticks per bit, and reads each byte engine 0 pushes into its RX FIFO.",
      decode(s) {
        const frames = PL.decodeUart(s.trace, 15, UART_CPB);
        return {
          marks: frames.map((f) => ({ start: f.start, end: f.end, pin: 15, label: f.value >= 32 && f.value < 127 ? String.fromCharCode(f.value) : "0x" + hx(f.value), bad: !f.ok })),
          text: { label: "Engine 0 received", value: s.received[0].map((w) => String.fromCharCode(w & 0xff)).join("") },
        };
      },
    },
    {
      id: "i2c",
      title: "I2C write",
      summary: "Engine 0 runs the shipped I2C master: START, an address, data bytes, STOP, on two open-drain pins.",
      engines: [{ prog: "i2c_master", cfg: { clkdiv: 1, out_base: 0, set_base: 0, set_count: 1, side_base: 1, in_base: 0, timeout: 400 } }, null],
      drain: [true, false],
      inputs: [{ id: "addr", label: "Address (hex, 7-bit)", value: "50" },
               { id: "bytes", label: "Bytes to write (hex)", value: "C4 1A 07" }],
      setup: (h, inp) => {
        const addr = (parseInt(inp.addr, 16) || 0) & 0x7f, data = hexBytes(inp.bytes, 16);
        h.send(0, [i2cWord(addr << 1, true, !data.length), ...data.map((b, i) => i2cWord(b, false, i === data.length - 1))]);
      },
      clocks: (inp) => (hexBytes(inp.bytes, 16).length + 1) * 9 * 20 * 2 + 400,
      pins: [[0, "SDA (pin 0)"], [1, "SCL (pin 1)"]],
      note: "sw/programs/i2c_master.pasm as shipped, SDA on pin 0 and SCL on pin 1. Open drain: the program pulls a line low by driving its direction, and a pull-up holds it high otherwise. Each TX word is one byte with its START and STOP flags. No device is attached, so nobody pulls SDA low on the ninth clock and every byte reads NACK.",
      decode(s) {
        const ev = decodeI2c(s.trace, 0, 1);
        let first = true;
        const marks = [], words = [];
        ev.forEach((e) => {
          if (e.kind !== "byte") { marks.push({ start: e.t, end: e.t + 8, pin: 0, label: e.kind === "start" ? "S" : "P" }); words.push(e.kind === "start" ? "START" : "STOP"); first = e.kind === "start"; return; }
          const label = first ? `${hx(e.value >> 1)} ${e.value & 1 ? "R" : "W"}` : hx(e.value);
          marks.push({ start: e.t, end: e.end, pin: 0, label: label + (e.ack ? " ACK" : " NACK") });
          words.push(label, e.ack ? "ACK" : "NACK");
          first = false;
        });
        return { marks, text: { label: "Decoded from SDA and SCL", value: words.join(" ") } };
      },
    },
    {
      id: "can",
      title: "CAN frame",
      summary: "Engine 0 runs the shipped CAN transmitter; the page adds the CRC and stuff bits and decodes the bus.",
      engines: [{ prog: "can_tx", cfg: { clkdiv: 1, out_base: 0, set_base: 0, set_count: 1, in_base: 0, jmp_pin: 0,
        out_right: true, in_right: true, autopull: true, pull_thresh: 16, timeout: 275 } }, null],
      pinOE: 1 << 0, pinSet: 1 << 0, drain: [true, false],
      inputs: [{ id: "id", label: "ID (hex, 11-bit)", value: "123" },
               { id: "data", label: "Data (hex, up to 8 bytes)", value: "DE AD BE EF" }],
      setup: (h, inp) => h.send(0, canWords((parseInt(inp.id, 16) || 0) & 0x7ff, hexBytes(inp.data, 8))),
      clocks: (inp) => (canWords((parseInt(inp.id, 16) || 0) & 0x7ff, hexBytes(inp.data, 8)).length * 8 + 30) * 50,
      pins: [[0, "TXD = RXD (pin 0)"]],
      note: "sw/programs/can_tx.pasm as shipped, CLKDIV 1: one bit is 25 ticks. The engine has no ALU, so the host builds the bit stream with its CRC-15 and stuff bits, as sw/pemu/can.py does; the engine keeps the bit timing, reads the bus back at the sample point and gives way if it loses arbitration. Pin 0 is both TXD and RXD, as through a transceiver. No other node is on the bus, so the ACK slot stays recessive.",
      decode(s) {
        const r = decodeCan(s.trace, 0, 50);
        if (r.error) return { text: { label: "Decoded from the bus", value: r.error } };
        return {
          marks: r.fields.map(([label, [a, b]]) => ({ start: a, end: b, pin: 0, label })),
          text: { label: "Decoded from the bus", value: `ID ${r.ident.toString(16).toUpperCase()} · data ${r.data.map(hx).join(" ") || "none"} · CRC ${r.crcOk ? "correct" : "wrong"} · ${r.ack ? "acknowledged" : "no ACK (no other node)"}` },
        };
      },
    },
    {
      id: "maple",
      title: "Maple Bus",
      summary: "The Dreamcast controller bus. An agent wrote this transmitter in an earlier blind test. It uses the CRC unit to work out the XOR checksum.",
      engines: [{ source: DATA.stranger.maple_tx, cfg: { clkdiv: 4, set_base: 8, set_count: 1, out_base: 9, out_count: 1,
        crc_out: true, crc_poly: 0x0100 } }, null],
      pinSet: 1 << 8 | 1 << 9,
      inputs: [{ id: "data", label: "Data bytes (hex, padded to a multiple of 4)", value: "23 7B F1 05" }],
      setup: (h, inp) => {
        const raw = mapleFrame(inp);
        h.send(0, Array.from({ length: raw.length / 2 }, (_, i) => raw[2 * i] << 8 | raw[2 * i + 1]));
      },
      clocks: (inp) => (8 * (mapleFrame(inp).length + 1) + 40) * 6 * 5 + 600,
      pins: [[8, "SDCKA (pin 8)"], [9, "SDCKB (pin 9)"]],
      note: "stranger/maple_bus/maple_tx.pasm as written, the transmitter behind the site's Maple Bus result. The host sends the frame bytes (size, source, destination, command, data); the engine sends the start pattern, the bytes, the checksum and the end pattern. The checksum is the XOR of the bytes: the instruction set has no XOR, so the host sets the CRC unit's polynomial to x⁸ + 1 (CRCPOLY 0x0100) and the program shifts the CRC out as the last byte.",
      decode(s) {
        const raw = mapleFrame(s.inputs), bits = decodeMapleBits(s.trace, 8, 9);
        const n = raw.length + 1, names = ["size", "src", "dst", "cmd"];
        const marks = [], got = [];
        for (let k = 0; k < n && 8 * k + 7 < bits.length; k++) {
          const v = bits.slice(8 * k, 8 * k + 8).reduce((x, b) => (x << 1) | b.bit, 0);
          got.push(v);
          marks.push({ start: bits[8 * k].t, end: bits[8 * k + 7].t, pin: 9,
            label: (k === n - 1 ? "check " : k < 4 ? names[k] + " " : "") + hx(v) });
        }
        const xor = raw.reduce((a, b) => a ^ b, 0);
        const ck = got.length === n ? hx(got[n - 1]) : "not sent yet";
        return { marks, text: { label: "Decoded from SDCKA and SDCKB",
          value: `${got.slice(0, -1).map(hx).join(" ")} · checksum on the wire ${ck} · XOR of the bytes, worked out by the page: ${hx(xor)}` } };
      },
    },
  ];

  // Preset names for the page's own examples (play.js EXAMPLES).
  const ALIASES = { uart: "uart", ws2812: "leds" };

  // ---------------------------------------------------------------- dares

  const ONEWIRE_CFG = { out_base: 0, set_base: 0, set_count: 1, in_base: 0, jmp_pin: 0, out_right: true, in_right: true, x: 0 };
  const DARES = [
    {
      id: "dare", title: "Change the data, the edges stay put", prog: "uart_tx", cfg: DR.CFG, pins: DR.PINS, seeds: [1, 2],
      setup: DR.SETUP,
      lead: "sw/programs/uart_tx.pasm as shipped, run twice, each time with different random bytes. Press the button for new data.",
    },
    {
      id: "dare-flagged", title: "A program the timing tool flags", prog: "onewire", cfg: ONEWIRE_CFG, pins: [0], seeds: [3, 4],
      words: [0x0001, (~0xcc & 0xff) << 1],    // in the editor: a reset, then one byte (0xCC)
      setup: "Engine 0 · DQ on pin 0, open drain (the program drives its direction) · input and jmp pin 0 · X = 0 at start. " +
        "Data: 256 random FIFO words, and random input levels every 32 ticks.",
      lead: "sw/programs/onewire.pasm as shipped. Bit 0 of each word asks for a bus reset, so the data decides when the next slot starts. Press the button for new data.",
    },
  ];

  // The "try it" strip: one-click presets for a first visit.
  const TRY = [
    ["dare", "Change the data: the edges stay put"],
    ["dare-flagged", "Watch the tool flag a data-dependent line"],
    ["can", "Send a CAN frame"],
    ["maple", "XOR from a CRC unit (Maple Bus)"],
  ];

  // The editor's view of a dare: its program and settings, with `words` for data (as dare.js, engine 0 only).
  function dareExample(d) {
    return PL.EXAMPLES.concat(EXAMPLES).find((e) => e.engines[0] && e.engines[0].prog === d.prog && e.id !== "uart") || {
      id: d.id, title: d.title, summary: d.lead, engines: [{ prog: d.prog, cfg: d.cfg }, null],
      setup: (h) => h.send(0, d.words || []), clocks: () => DR.CLOCKS,
      pins: d.pins.map((n) => [n, "Pin " + n]), decode: () => ({}),
    };
  }

  const find = (id) => EXAMPLES.find((e) => e.id === id) || DARES.find((d) => d.id === id) || null;
  const sourceOf = (d) => DATA.programs[d.prog];

  const api = { EXAMPLES, ALIASES, DARES, TRY, find, dareExample, sourceOf, canWords, decodeCan, decodeI2c, decodeMapleBits, mapleFrame, uartLevels };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU_PRESETS = api;
})(typeof window !== "undefined" ? window : globalThis);
