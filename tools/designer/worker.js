// Web Worker: runs the exact chip model off the page's thread.
// message in:  {writes, frames}   message out: {progress} ... then {done, frames, problems}
/* global importScripts, PEMU, EXACT */
importScripts("../../docs/playground/pemu.js", "exact.js");
self.onmessage = (ev) => {
  const { writes, frames } = ev.data;
  const t0 = Date.now();
  try {
    const r = EXACT.runExact(PEMU, writes, frames, (k, n) => self.postMessage({ progress: k, of: n, ms: Date.now() - t0 }));
    self.postMessage({ done: true, frames: r.frames, problems: r.problems, nproblems: r.nproblems, ms: Date.now() - t0 },
      r.frames.map((f) => f.buffer));
  } catch (e) {
    self.postMessage({ done: true, error: String(e && e.message || e) });
  }
};
