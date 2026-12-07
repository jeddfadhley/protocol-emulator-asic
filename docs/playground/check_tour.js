// Run every step of the guided tour (tour.js) in node and print what it
// measures, as JSON, for sw/tests/test_playground.py to check.
"use strict";
const DATA = require("./data.js");
const PL = require("./play.js");
const T = require("./tour.js");

const run = (ex, inputs, sources) => {
  const s = new PL.Session(ex, sources || ex.engines.map((e) => (e ? (e.source || DATA.programs[e.prog]) : "")),
    ex.engines.map((e) => (e ? e.cfg : {})), inputs);
  s.run(ex.clocks(inputs));
  return s;
};

const out = { steps: T.STEPS.map((s) => ({ id: s.id, title: s.title, words: s.text.split(/\s+/).length, links: (s.links || []).length })) };

// 1: every edge of every frame is made by exactly one instruction run, and
// each instruction's runs fall on whole ticks of the frame.
const a = T.anatomy("Hi");
const onPin = a.session.trace.edges(T.TX).filter(([t]) => t > 0).map(([t]) => t);
const claimed = Object.values(a.by).flat().filter((x) => x.edge).map((x) => x.clock).sort((x, y) => x - y);
const ticks = {};
a.ins.forEach((i) => { ticks[i.text] = (a.by[i.pc] || []).map((r) => r.tick); });
out.program = { instructions: a.ins.length, edges: onPin.length, claimedAll: JSON.stringify(onPin) === JSON.stringify(claimed),
  ticks, glossed: a.ins.every((i) => T.gloss(i.text).length > 0) };

// 2: overlays, including the bytes with the fewest and most edges
const rnd = (seed) => () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x80000000);
const r = rnd(7);
const bytes = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80].concat(Array.from({ length: 26 }, () => Math.floor(r() * 256)));
const ov = T.overlay(bytes, 3);
const decoded = ov.runs.map((x) => PL.decodeUart(x.trace, T.TX, ov.cpb).map((f) => f.value)[0]);
out.data = { runs: ov.runs.length, edges: ov.count, ok: ov.ok, sameStart: ov.sameStart, onGrid: ov.onGrid,
  gridTicks: ov.times.map((t) => (t - ov.t0) / (ov.cpb / 8)), decoded: JSON.stringify(decoded) === JSON.stringify(bytes),
  distinctTraces: new Set(ov.runs.map((x) => x.edges.join(","))).size };

// 3: speeds
out.speed = [0, 3, 53, 433].map((div) => {
  const ex = T.uartExample({ div, text: "Hi" });
  const s = run(ex, { text: "Hi" });
  return { div, bitClocks: T.bitClocks(s.trace), baud: T.baud(div), text: ex.decode(s).text.value };
});

// 4: two engines
const ind = T.independence("Hi");
out.two = { same: ind.same, edges: ind.edges, spi: ind.spi, sent: T.SPI_BYTES };

// 5: the challenge
const blink = (src) => { const ex = T.blinkExample(); return T.blinkPeriod(run(ex, {}, [src, ""]).trace); };
out.own = { start: blink(T.BLINK), halved: blink(T.BLINK.replace(/\[7\]/g, "[3]")),
  uneven: blink(T.BLINK.replace("side 1 [7]", "side 1 [1]").replace("side 0 [7]", "side 0 [5]")),
  stuck: blink(".program s\n.side_set 1\n    nop side 1\n"), target: T.BLINK_TARGET };

console.log(JSON.stringify(out));
