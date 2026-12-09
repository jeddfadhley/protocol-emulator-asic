// Quick checks for the video designer. Run from the repo root:
//
//   node tools/designer/test_designer.js [--chip PATH] [--frames N]
//
// 1. The default design is valid, and saving then loading it gives the same design.
// 2. Bad designs are refused with a clear message.
// 3. The sketch draws what the design says (sun, silhouettes, grid moving).
// 4. The exact chip model (pemu.js running the programs built by
//    sw/pemu/video.py, through serve.py --writes) gives the same frames as
//    the sketch. Skipped, with the reason, until the chip programs draw
//    scenes (branch video2). --chip points at another checkout.
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { execFileSync } = require("child_process");
const S = require("./scene.js");

const here = __dirname, root = path.resolve(here, "..", "..");
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const chip = path.resolve(arg("--chip", process.env.CHRONIUM_CHIP || root));
const nframes = Number(arg("--frames", 2));
const defPath = path.join(here, "designs", "chronium-sunset-drive.json");
let failed = 0;
function test(name, fn) {
  try { const r = fn(); console.log(`ok    ${name}${r ? ": " + r : ""}`); } catch (e) { failed++; console.log(`FAIL  ${name}: ${e.message}`); }
}

const text = fs.readFileSync(defPath, "utf8");
const def = JSON.parse(text);

test("default design is valid", () => {
  const c = S.compile(def);
  assert.deepStrictEqual(c.errors, []);
  const over = S.budget(c.scene).filter((b) => b.over);
  assert.deepStrictEqual(over.map((b) => b.name), [], "budget over");
  return `${def.title}, budget: ` + S.budget(c.scene).slice(0, 1).map((b) => `${b.name} ${b.used}/${b.limit}`).join("");
});

test("save then load gives the same design and the same frames", () => {
  const again = JSON.parse(JSON.stringify(def, null, 2));
  assert.deepStrictEqual(again, def);
  const a = S.compile(def).scene, b = S.compile(again).scene;
  for (const k of [0, 5, 37]) assert.ok(Buffer.from(S.render(a, k)).equals(Buffer.from(S.render(b, k))), `frame ${k}`);
});

test("bad designs are refused", () => {
  const bad = (f) => { const d = JSON.parse(text); f(d); return S.compile(d).errors; };
  assert.match(bad((d) => { d.scene.grid.colour = "#123456"; }).join(), /not one of the 64 colours \(nearest #005555\)/);
  assert.match(bad((d) => { d.scene.sky.stops.pop(); }).join(), /must include 0 and 299/);
  assert.match(bad((d) => { d.scene.sun.radius = 200; }).join(), /outside 4..127/);
  assert.match(bad((d) => { d.scene.silhouettes.rows[0] = "#"; }).join(), /64 characters/);
  assert.match(bad((d) => { d.scene.sunn = 1; }).join(), /unknown field "sunn"/);
});

test("the sketch draws the scene", () => {
  const c = S.compile(def).scene, f0 = S.render(c, 0);
  const at = (f, x, y) => f[y * 640 + x];
  const [cx, cy] = def.scene.sun.centre;
  // the sun's top line is near its first stop colour; silhouettes are black
  assert.notStrictEqual(at(f0, cx, cy - def.scene.sun.radius + 3), at(f0, 5, cy - def.scene.sun.radius + 3), "sun differs from sky");
  const rows = def.scene.silhouettes.rows, top = def.scene.silhouettes.top;
  const r = rows.findIndex((s) => s.includes("#")), col = rows[r].indexOf("#");
  assert.strictEqual(at(f0, col * 5 + 2, top + r * 5 + 2), 0, "left silhouette cell black");
  assert.strictEqual(at(f0, (127 - col) * 5 + 2, top + r * 5 + 2), 0, "mirrored cell black");
  const colours = new Set(f0);
  for (const v of colours) assert.strictEqual(v & 0x88, 0, "only colour wires");
  const f8 = S.render(c, 8);
  let moved = 0; for (let y = def.scene.horizon; y < 480; y++) if (at(f0, 2, y) !== at(f8, 2, y)) moved++;
  assert.ok(moved > 0, "the grid moves");
  return `${colours.size} colours in frame 0; ${moved} ground lines change by frame 8`;
});

// ----- the exact chip model -----
function exactCheck() {
  let out;
  try {
    out = execFileSync("python3", [path.join(here, "serve.py"), "--writes", defPath, "--chip", chip], { encoding: "utf8", maxBuffer: 1 << 28 });
  } catch (e) {
    out = e.stdout || "";
    if (e.status !== 3 && e.status !== 2) throw new Error(`serve.py --writes failed: ${e.message}`);
  }
  const r = JSON.parse(out);
  if (!r.ok && r.waiting) return { skip: r.waiting };
  if (!r.ok) throw new Error("the build command refused the default design: " + r.error);
  const P = require(path.join(root, "docs", "playground", "pemu.js"));
  const { runExact } = require("./exact.js");
  const t0 = Date.now();
  const res = runExact(P, r.writes, nframes);
  if (res.nproblems) throw new Error(`VGA timing: ${res.problems[0]} (${res.nproblems} problems)`);
  const c = S.compile(def).scene;
  const diffs = res.frames.map((f, k) => { const s = S.render(c, k); let n = 0; for (let i = 0; i < s.length; i++) if (s[i] !== f[i]) n++; return n; });
  if (diffs.some((d) => d)) throw new Error(`pixels differing from the sketch per frame: ${diffs.join(", ")}`);
  return { msg: `${res.frames.length} frames identical in ${((Date.now() - t0) / 1000).toFixed(1)} s` };
}
try {
  const r = exactCheck();
  if (r.skip) console.log(`SKIP  exact chip model frame = sketch: waiting for the chip programs (${r.skip})`);
  else console.log(`ok    exact chip model frame = sketch: ${r.msg}`);
} catch (e) { failed++; console.log(`FAIL  exact chip model frame = sketch: ${e.message}`); }

console.log(failed ? `${failed} FAILED` : "all passed");
process.exit(failed ? 1 : 0);
