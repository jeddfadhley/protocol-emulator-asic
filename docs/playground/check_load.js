// Programs of 64, 65 and 512 words and the 363-word usb_ls_hid, loaded on each engine as the page loads
// them (play.js Session): print, as JSON, how many instruction-memory words differ from the assembled
// words, and each run's record for verify_run.py to replay. Run: node check_load.js (sw/tests/test_playground.py).
"use strict";
const DATA = require("./data.js");
const PL = require("./play.js");

const fill = (n) => ".program fill\n" + Array(n - 1).fill("nop").join("\n") + "\nset pins, 1\n";
const progs = { w64: fill(64), w65: fill(65), w512: fill(512), usb_ls_hid: DATA.programs.usb_ls_hid };
const ex = PL.EXAMPLES.find((e) => e.id === "blink");
const out = {};
for (const [name, src] of Object.entries(progs)) {
  for (const e of [0, 1, 2]) {
    const sources = [0, 1, 2].map((i) => (i === e ? src : ""));
    const s = new PL.Session(ex, sources, [{}, {}, {}], {}, { record: true });
    s.run(200);
    const code = s.progs[e].code;
    out[`${name}/${e}`] = { words: code.length, differ: code.filter((w, i) => s.core.imem[e][i] !== w).length, rec: s.record() };
  }
}
process.stdout.write(JSON.stringify(out));
