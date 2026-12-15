// Run every preset (presets.js) in node as the page runs it and print, as JSON, what its decoder
// read and, for the dares, the verdict, for sw/tests/test_playground.py.
"use strict";
const DATA = require("./data.js");
const PL = require("./play.js");
const DR = require("./dare.js");
const PR = require("./presets.js");

const out = { examples: {}, dares: {}, try: PR.TRY.map(([id]) => id), aliases: PR.ALIASES };
for (const ex of PR.EXAMPLES) {
  const inputs = Object.fromEntries((ex.inputs || []).map((i) => [i.id, i.value]));
  const sources = [0, 1, 2].map((e) => (ex.engines[e] ? (ex.engines[e].source || DATA.programs[ex.engines[e].prog]) : ""));
  const cfgs = [0, 1, 2].map((e) => (ex.engines[e] ? ex.engines[e].cfg : {}));
  const s = new PL.Session(ex, sources, cfgs, inputs);
  s.run(ex.clocks(inputs));
  const d = ex.decode(s);
  out.examples[ex.id] = { inputs, text: d.text ? d.text.value : null, marks: (d.marks || []).map((m) => m.label),
    expect: ex.expect ? ex.expect(inputs) : null, clocks: s.length, sources, received: s.received[0] };
}
for (const d of PR.DARES) {
  const r = DR.dare(PR.sourceOf(d), d.seeds, DR.CLOCKS, { cfg: d.cfg, pins: d.pins });
  out.dares[d.id] = { kind: r.kind, line: r.line, text: r.text, edge: r.edge, writes: r.writes, edges: r.edges, prog: d.prog };
}
process.stdout.write(JSON.stringify(out));
