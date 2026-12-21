// Run with node check_builder.js. Keep failures reproducible.
"use strict";
const assert = require("node:assert/strict");
const B = require("./builder.js");
const PL = require("./play.js");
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
  assert.equal(ex.timing, d.high0 + d.low0 === d.high1 + d.low1 ? "fixed" : "variable", context);
  if (ex.timing === "fixed") fixed++; else variable++;
  assert.ok(ex.words.length <= 1024 && s.progs[0].code.length <= 512);
  return s.trace;
}
for (const d of presets) {
  check(d, "Hi");
  const ex = B.compile(d, "Hi"), session = B.run(ex);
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
    high0: length(), high1: length(), low0: length(), low1: length()};
  if (i % 3 === 0) {
    // Exercise equal totals in both directions.
    d.low0 = d.high1;
    d.low1 = d.high0;
  } else if (i % 3 === 1) d.high1 = d.high0;
  if (d.high0 === d.high1 && d.low0 === d.low1) { i--; continue; }
  check(d, message());
}
// Merged stop, idle and start levels, zero gap, one-tick pulses, and
// routines that take all 16 possible jump destinations.
for (let mask = 0; mask < 8; mask++) {
  for (const gap of [0, 32]) {
    const d = {...presets[2], start: mask & 1, stop: mask >> 1 & 1, idle: mask >> 2,
      gap, high0: 1, low0: 1, high1: 1, low1: 32, bits: 5, parity: "odd"};
    check(d, "\x00A~\x7f");
    check({...d, startTicks: 32, stopTicks: 32, high0: 32, high1: 31, low0: 32}, "ABCDEFGHIJKLMNOP");
  }
}
// A known byte and parity bit, checked without the receiver.
const d = {...presets[0], parity: "odd"};
const trace = check(d, "A");
const wire = Array.from({length: trace.length}, (_, i) => trace.bit(i, 8)).join("");
const expected = "1111" + "00000000" + "100000101".split("").map(b => b === "1" ? "11111110" : "10000000").join("") + "111111111111";
assert.equal(wire, expected);
function damaged(signal) {
  const tr = new PL.Trace();
  for (const b of signal) tr.push(Number(b) << 8);
  assert.ok(B.decode(d, tr).error);
}
damaged(wire.slice(0, -1));
damaged(wire.slice(0, 76) + "10000000" + wire.slice(84));  // wrong parity
damaged(wire.slice(0, 5) + "1" + wire.slice(6));
for (const change of [{low1: 7, high1: 1}, {high0: 0}, {low1: 33}, {gap: -1}, {bits: 4}, {startTicks: 1.5}])
  assert.throws(() => B.compile({...d, ...change}, "Hi"));
for (const invalid of ["", "A".repeat(17), "é"]) assert.throws(() => B.compile(d, invalid));
console.log(`OK: ${presets.length} presets, ${count} random designs, ${fixed + variable} round trips (${fixed} fixed, ${variable} variable), 3 damaged traces, 9 invalid inputs`);
