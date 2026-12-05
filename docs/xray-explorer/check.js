// Compare the explorer's JavaScript X-ray (xray.js on pemu.js) with the
// Python one: reads the cases written by sw/tests/test_xray_explorer.py
// and prints "OK ..." or the first difference. Run: node check.js cases.json
"use strict";
const fs = require("fs");
const X = require("./xray.js");

const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const fail = (msg) => { console.log(msg); process.exit(1); };
let cells = 0, shots = 0, frames = 0;

for (const m of cases.maps) {
  const bit = 8 * (m.div + 1);
  const grid = X.glitchCells(bit, m.k, m.positions, m.widths);
  const measured = new Array(grid.length), predicted = new Array(grid.length);
  const raw = [];
  for (const s of X.selfMap(grid, m.div)) {
    s.cells.forEach((i, j) => { measured[i] = s.measured[j]; predicted[i] = s.predicted[j]; });
    if (s.raw) raw.push([s.raw.bytes, s.raw.framing]);
  }
  grid.forEach((c, i) => {
    const key = `${c.p},${c.w}`;
    if (measured[i] !== m.measured[key]) fail(`k=${m.k} cell ${key}: measured js ${measured[i]} py ${m.measured[key]}`);
    // unplayable cells have no prediction in Python (null here)
    const want = key in m.predicted ? m.predicted[key] : null;
    if (predicted[i] !== want) fail(`k=${m.k} cell ${key}: predicted js ${predicted[i]} py ${want}`);
    cells++;
  });
  if (JSON.stringify(raw) !== JSON.stringify(m.shots)) fail(`k=${m.k}: shot bytes differ\n js ${JSON.stringify(raw)}\n py ${JSON.stringify(m.shots)}`);
  shots += raw.length;
}

for (const d of cases.devices) {
  const got = X.deviceFrame(d.spec, d.bit, d.probe, d.phase);
  if (JSON.stringify(got) !== JSON.stringify(d.rx)) fail(`device ${JSON.stringify(d)}: js ${JSON.stringify(got)}`);
  frames++;
}
console.log(`OK ${cells} map cells, ${shots} shots, ${frames} device frames`);
