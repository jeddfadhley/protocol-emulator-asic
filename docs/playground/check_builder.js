// Run with node check_builder.js. Keep failures reproducible.
"use strict";
const assert = require("node:assert/strict");
const B = require("./builder.js");
const PL = require("./play.js");
const {timing} = require("./data.js");
const presets = Object.values(B.PRESETS);
let seed = 0x12345678;
function random(n) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return Math.floor(seed * n / 4294967296);
}
const length = () => 1 + random(32);
const message = () => Array.from({length: 1 + random(16)}, () => String.fromCharCode(random(128))).join("");
let fixed = 0, variable = 0;
function check(d, text) {
  const ex = B.compile(d, text);
  const s = B.run(ex);
  const r = B.decode(d, s.trace);
  const context = JSON.stringify({d, text, error: r.error});
  assert.equal(r.error, undefined, context);
  assert.equal(r.text, text, context);
  assert.equal(r.marks.length, text.length, context);
  const totals = d.shape === "level" ? [d.bitTicks, d.bitTicks] : [d.high0 + d.low0, d.high1 + d.low1];
  assert.deepEqual(ex.totals, totals, context);
  assert.equal(ex.timing, totals[0] === totals[1] ? "fixed" : "variable", context);
  if (d.shape === "level") {
    const frame = d.startTicks + (d.bits + Number(d.parity !== "none")) * d.bitTicks + d.stopTicks + d.gap;
    assert.equal(s.length, 8 + text.length * (d.bits < 7 ? 2 : 1) * frame, context);
  }
  if (ex.timing === "fixed") fixed++; else variable++;
  assert.ok(ex.words.length <= 1024 && s.progs[0].code.length <= 512);
  return s.trace;
}
for (const d of presets) {
  check(d, "Hi");
  const ex = B.compile(d, "Hi"), session = B.run(ex);
  const verdict = timing.find(v => v.source === ex.engines[0].source);
  assert.equal(verdict?.kind, ex.timing === "fixed" ? "qualifies" : "flagged");
  session.run(100);
  assert.equal(ex.decode(session).text.value, "Hi");
  assert.equal(ex.decode(session).error, undefined);
  for (let t = session.length - 100; t < session.length; t++) assert.equal(session.trace.bit(t, 8), d.idle);
  check(d, "0123456789ABCDEF");
  check(d, message());
}
const count = 600;
for (let i = 0; i < count; i++) {
  const d = {idle: random(2), start: random(2), stop: random(2), gap: random(33),
    startTicks: length(), stopTicks: length(), bits: 5 + random(4),
    order: random(2) ? "lowest" : "highest", parity: ["none", "odd", "even"][random(3)],
    shape: "pulse", high0: length(), high1: length(), low0: length(), low1: length()};
  if (i % 3 === 0) {
    // Exercise equal totals in both directions.
    d.low0 = d.high1;
    d.low1 = d.high0;
  } else if (i % 3 === 1) d.high1 = d.high0;
  if (d.high0 === d.high1 && d.low0 === d.low1) { i--; continue; }
  check(d, message());
  // Hidden pulse lengths must not affect level bits or their timing.
  check({...d, shape: "level", bitTicks: length()}, message());
}
// Merged stop, idle and start levels, zero gap, one-tick pulses, and
// routines that take all 16 possible jump destinations.
for (let mask = 0; mask < 8; mask++) {
  for (const gap of [0, 32]) {
    const d = {...presets[2], start: mask & 1, stop: mask >> 1 & 1, idle: mask >> 2,
      gap, high0: 1, low0: 1, high1: 1, low1: 32, bits: 5, parity: "odd"};
    check(d, "\x00A~\x7f");
    for (const bitTicks of [1, 32]) check({...d, shape: "level", bitTicks}, "\x00A~\x7f");
    check({...d, startTicks: 32, stopTicks: 32, high0: 32, high1: 31, low0: 32}, "ABCDEFGHIJKLMNOP");
  }
}
// Check the wire independently of the decoder. UART 8N1, LSB first,
// including adjacent frames and long runs with no transitions.
function signal(trace) {
  return Array.from({length: trace.length}, (_, i) => trace.bit(i, 8)).join("");
}
const uart = B.PRESETS["UART-like"];
const levels = bits => Array.from(bits, b => b.repeat(8)).join("");
assert.equal(signal(check(uart, "A\x00\x7f")),
  "1111" + levels("0100000101" + "0000000001" + "0111111101") + "1111");
const d = {...uart, parity: "odd"};
const wire = signal(check(d, "A"));
assert.equal(wire, "1111" + levels("01000001011") + "1111");
function damaged(signal) {
  const tr = new PL.Trace();
  for (const b of signal) tr.push(Number(b) << 8);
  assert.ok(B.decode(d, tr).error);
}
damaged(wire.slice(0, -1));
damaged(wire.slice(0, 76) + "00000000" + wire.slice(84));  // wrong parity
damaged(wire.slice(0, 5) + "1" + wire.slice(6));
damaged(wire.slice(0, 15) + "0" + wire.slice(16));  // mid-bit glitch
damaged(wire.slice(0, 84) + "0" + wire.slice(85));  // bad stop
for (const change of [{low1: 7, high1: 3}, {high0: 0}, {low1: 33}])
  assert.throws(() => B.compile({...presets[1], ...change}, "Hi"));
for (const change of [{shape: "other"}, {bitTicks: 0}, {bitTicks: 33}, {bitTicks: 1.5}, {gap: -1}, {bits: 4}, {startTicks: 1.5}])
  assert.throws(() => B.compile({...d, ...change}, "Hi"));
for (const invalid of ["", "A".repeat(17), "é"]) assert.throws(() => B.compile(d, invalid));
console.log(`OK: ${presets.length} presets, ${count} random designs per shape, ${fixed + variable} round trips (${fixed} fixed, ${variable} variable), 5 damaged traces, 13 invalid inputs`);
