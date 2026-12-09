// Render VGA frames with pemu.js (the JavaScript copy of the cycle-accurate
// model) for sw/pemu/video.py, which writes the job and reads the result.
//
//   node vga_render.js JOB.json
//
// JOB: {"writes": [[addr, value], ...], "frames": N, "out": "frames.bin"}.
// The writes are the host's register writes, one per clock; then the core
// runs until N whole frames have been seen. The 8 uio wires are decoded as a
// monitor would (as vga.decode in the Python package): from each HSYNC edge,
// pixel x is the wires 288 + 2x + 1 clocks later. out gets N x 480 x 640
// bytes (bits 0-2 high R G B, 4-6 low R G B). stdout: a JSON report.
"use strict";
const fs = require("fs");
const P = require("./pemu.js");

const LINE = 1600, H0 = 288, W = 640, H = 480, VSYNC = 3, HSYNC = 7, V_SYNC = 2, V_BACK = 33, V_TOTAL = 525;
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const core = new P.Core();
const wires = (c) => ((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xff;

const t0 = Date.now();
core.reset();
for (const [addr, value] of job.writes) core.clock(0xff, wires(core), { we: true, addr, wdata: value });

const out = Buffer.alloc(job.frames * H * W);
const problems = [];
const buf = new Uint8Array(LINE + 4);
let n = 0, prevHs = -1, frame = -1, line = -1, done = 0, clocks = 0, prevVs = -1;
const limit = (job.frames + 2) * V_TOTAL * LINE;

function endLine() {
  // a whole line is in buf[0..n): check it and keep its pixels if visible
  if (n !== LINE && frame >= 0) problems.push(`line of ${n} clocks`);
  const vs = (buf[0] >> VSYNC) & 1;
  if (prevVs === 1 && vs === 0) {        // the first vsync line: a frame starts
    if (frame >= 0 && line !== V_TOTAL) problems.push(`frame of ${line} lines`);
    frame++; line = 0;
  }
  prevVs = vs;
  if (frame >= 0) {
    const y = line - V_SYNC - V_BACK;
    if (y >= 0 && y < H && frame < job.frames) {
      const base = (frame * H + y) * W;
      for (let x = 0; x < W; x++) {
        const a = buf[H0 + 2 * x], b = buf[H0 + 2 * x + 1];
        if ((a ^ b) & 0x77) problems.push(`frame ${frame} line ${y} pixel ${x} changes mid-pixel`);
        out[base + x] = b & 0x77;
      }
      for (let t = 0; t < LINE; t++) {
        if ((t < H0 || t >= H0 + 2 * W) && (buf[t] & 0x77)) { problems.push(`colour in the blanking, frame ${frame} line ${y}`); break; }
      }
      if (y === H - 1) done = frame + 1;
    }
    line++;
  }
}

while (done < job.frames && clocks < limit) {
  const w = wires(core);
  const hs = (w >> HSYNC) & 1;
  if (prevHs === 1 && hs === 0) { if (n) endLine(); n = 0; }
  prevHs = hs;
  if (n < buf.length) buf[n] = w;
  n++;
  core.clock(0xff, w, null);
  clocks++;
}
fs.writeFileSync(job.out, out);
console.log(JSON.stringify({ frames: done, clocks, ms: Date.now() - t0, problems: problems.slice(0, 20), nproblems: problems.length }));
