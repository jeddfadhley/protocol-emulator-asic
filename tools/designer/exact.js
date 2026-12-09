// Run a design on the exact chip model (docs/playground/pemu.js, the
// JavaScript copy of model.py checked clock by clock by
// sw/tests/test_playground.py) and decode the VGA wires the way a monitor
// does. Same decoding as docs/playground/vga_render.js on the video2 branch:
// from each HSYNC fall, pixel x is the wires 288 + 2x + 1 clocks later.
// Used by worker.js (browser) and test_designer.js (node).
(function (root) {
  "use strict";
  const LINE = 1600, H0 = 288, W = 640, H = 480, VSYNC = 3, HSYNC = 7, V_SYNC = 2, V_BACK = 33, V_TOTAL = 525;

  // writes: [[addr, value], ...] host register writes, one per clock.
  // Returns {frames: [Uint8Array(640*480)], problems, clocks}.
  function runExact(P, writes, nframes, onProgress) {
    const core = new P.Core();
    const wires = (c) => ((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xff;
    core.reset();
    for (const [addr, value] of writes) core.clock(0xff, wires(core), { we: true, addr, wdata: value });
    const frames = Array.from({ length: nframes }, () => new Uint8Array(W * H));
    const problems = [];
    const buf = new Uint8Array(LINE + 4);
    let n = 0, prevHs = -1, frame = -1, line = -1, done = 0, clocks = 0, prevVs = -1;
    const limit = (nframes + 2) * V_TOTAL * LINE;

    function endLine() {
      if (n !== LINE && frame >= 0) problems.push(`line of ${n} clocks`);
      const vs = (buf[0] >> VSYNC) & 1;
      if (prevVs === 1 && vs === 0) {
        if (frame >= 0 && line !== V_TOTAL) problems.push(`frame of ${line} lines`);
        frame++; line = 0;
      }
      prevVs = vs;
      if (frame >= 0) {
        const y = line - V_SYNC - V_BACK;
        if (y >= 0 && y < H && frame < nframes) {
          const out = frames[frame];
          for (let x = 0; x < W; x++) {
            const a = buf[H0 + 2 * x], b = buf[H0 + 2 * x + 1];
            if ((a ^ b) & 0x77) problems.push(`frame ${frame} line ${y} pixel ${x} changes mid-pixel`);
            out[y * W + x] = b & 0x77;
          }
          for (let t = 0; t < LINE; t++) {
            if ((t < H0 || t >= H0 + 2 * W) && (buf[t] & 0x77)) { problems.push(`colour in the blanking, frame ${frame} line ${y}`); break; }
          }
          if (y === H - 1) { done = frame + 1; if (onProgress) onProgress(done, nframes); }
        }
        line++;
      }
    }

    while (done < nframes && clocks < limit) {
      const w = wires(core);
      const hs = (w >> HSYNC) & 1;
      if (prevHs === 1 && hs === 0) { if (n) endLine(); n = 0; }
      prevHs = hs;
      if (n < buf.length) buf[n] = w;
      n++;
      core.clock(0xff, w, null);
      clocks++;
    }
    if (done < nframes) problems.push(`only ${done} of ${nframes} frames seen (no clean VGA sync?)`);
    return { frames: frames.slice(0, done), problems: problems.slice(0, 20), nproblems: problems.length, clocks };
  }

  const api = { runExact };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.EXACT = api;
})(typeof self !== "undefined" ? self : globalThis);
