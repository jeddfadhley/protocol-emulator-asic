// "Verify with the real model": a module worker that loads Pyodide (CPython compiled to WebAssembly)
// and the repo's own Python model, then replays one recorded playground run on it, or runs the timing
// tool on one program. The page starts it only when the reader asks. Everything Python here is the
// repo's own code (model.zip, written by docs/playground/verify_bundle.py from this commit's sw/pemu)
// plus docs/playground/verify_run.py, the glue.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let py = null, glue = null;
const say = (m) => postMessage(m);

async function init(zipUrl) {
  say({ type: "stage", text: "Downloading Python (Pyodide, about 6 MB on first use)", pct: 10 });
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  py = await loadPyodide({ indexURL: PYODIDE });
  say({ type: "stage", text: "Loading the Python model", pct: 80 });
  const zip = await (await fetch(zipUrl)).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/w" });
  py.runPython("import sys; sys.path[:0] = ['/w']");
  glue = py.pyimport("verify_run");
  say({ type: "ready", python: py.runPython("import sys; sys.version.split()[0]"), pyodide: py.version });
}

onmessage = async (e) => {
  const m = e.data;
  try {
    if (m.type === "init") await init(m.zip);
    else if (m.type === "timing") say({ type: "timing", id: m.id, key: m.key, result: JSON.parse(glue.live_verdict(JSON.stringify(m.req))) });
    else if (m.type === "replay") {
      const t0 = performance.now();
      const out = JSON.parse(glue.replay(JSON.stringify(m.req), (n) => say({ type: "progress", id: m.id, clocks: n })));
      say({ type: "replay", id: m.id, ms: performance.now() - t0, result: out });
    }
  } catch (err) {
    say({ type: "error", id: m.id, text: String((err && err.message) || err) });
  }
};
