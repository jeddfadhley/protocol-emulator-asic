// Run playground examples (and presets.js presets) in node with recording on (play.js Session opts.record), as the page does
// for "Verify with the real model", and print each run's record as JSON for sw/tests/test_playground.py
// to replay on the Python model (docs/playground/verify_run.py). Run: node check_verify.js cap id...
"use strict";
const DATA = require("./data.js");
const PL = require("./play.js");
const PR = require("./presets.js");

const cap = parseInt(process.argv[2], 10) || null;
const out = {};
for (const id of process.argv.slice(3)) {
  const ex = PL.EXAMPLES.find((e) => e.id === id) || PR.EXAMPLES.find((e) => e.id === id);
  const inputs = Object.fromEntries((ex.inputs || []).map((i) => [i.id, i.value]));
  const sources = [0, 1, 2].map((e) => (ex.engines[e] ? (ex.engines[e].source || DATA.programs[ex.engines[e].prog]) : ""));
  const cfgs = [0, 1, 2].map((e) => (ex.engines[e] ? ex.engines[e].cfg : {}));
  const s = new PL.Session(ex, sources, cfgs, inputs, { record: true, cap });
  s.run(ex.clocks(inputs));
  out[id] = s.record();
}
process.stdout.write(JSON.stringify(out));
