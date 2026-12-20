// Run the playground's dare (dare.js) in node and print, as JSON, its verdict
// on every preset and on every shipped program, for sw/tests/test_playground.py.
// A "held" verdict must never come with an edge off the other run's write ticks.
"use strict";
const DATA = require("./data.js");
const D = require("./dare.js");

const brief = (r) => ({ kind: r.kind, line: r.line, text: r.text, edge: r.edge, branched: !!r.branched });
const out = { presets: {}, shipped: {} };
for (const p of D.PRESETS) out.presets[p.id] = brief(D.dare(p.source));
for (const [name, src] of Object.entries(DATA.programs)) {
  try { out.shipped[name] = brief(D.dare(src, [3, 4], 1500)); } catch (exc) { out.shipped[name] = { kind: "skipped", why: String(exc.message || exc) }; }
}
// review 14 Dec: the counted loop with both writes driving 0 writes on
// different ticks but never changes a pin: no edge moved
const count = D.PRESETS.find((p) => p.id === "count").source;
out.noEdge = Object.assign(brief(D.dare(count.replace("set pins, 1", "set pins, 0"))),
  { writesMoved: D.dare(count.replace("set pins, 1", "set pins, 0")).writesMoved });
// GPT review 20 Dec: a wait on an outside pin, then constant writes. The pin a wait reads is the
// environment, the same in both runs, so no edge moves; a jmp on that pin is still a data branch.
out.waitOutside = brief(D.dare(".program w\nwait 1 pin 0\nset pins, 1\nset pins, 0\n"));
out.waitHeld = D.dare(".program w\nwait 1 pin 0\nset pins, 1\nset pins, 0\n").held;
out.jmpOutside = brief(D.dare(".program w\njmp pin, a\nset pins, 1\na:\nset pins, 0\n"));
process.stdout.write(JSON.stringify(out));
