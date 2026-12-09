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
process.stdout.write(JSON.stringify(out));
