// Quick checks for the video designer. Run from the repo root:
//
//   node tools/designer/test_designer.js [--chip PATH] [--frames N]
//
// 1. The default design is valid, and saving then loading it gives the same design.
// 2. Bad designs are refused with a clear message.
// 3. The sketch follows the chip's pixel rules (video2's stored frame hashes of
//    sw/designs/synthwave.json) and draws the extras (car, palm row, moving grid).
// 4. The exact chip model (pemu.js running the programs built by
//    sw/pemu/video.py, through serve.py --writes) gives the same frames as
//    the sketch, for the part of the default design the chip draws today
//    (SCENE.chipDesign). Skipped, with the reason, when the checkout has no
//    scene programs. --chip points at another checkout (e.g. ../pemu-video2).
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
  assert.deepStrictEqual(S.engine2Check(c.scene).problems, [], "engine 2 layout");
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
  assert.match(bad((d) => { d.scene.grid.speed = 3; }).join(), /slow, medium, fast/);
  assert.match(bad((d) => { d.scene.sun.radius = 200; }).join(), /outside 8..126/);
  assert.match(bad((d) => { d.scene.car.rows[0] = "#"; }).join(), /every row must be/);
  assert.match(bad((d) => { d.scene.sunn = 1; }).join(), /unknown field "sunn"/);
  assert.match(bad((d) => { d.scene.road.dash = { colour: "#FFFF55" }; }).join(), /low green and low blue/);
  assert.match(bad((d) => { d.scene.road.dash = { width: 4 }; }).join(), /width 2, per_square 1/);
  assert.match(bad((d) => { d.scene.road.vanish = 600; }).join(), /outside 160..480/);
  assert.match(bad((d) => { d.scene.palms.cell = 5; }).join(), /must be even/);
  assert.match(bad((d) => { d.scene.car.cell = 6; }).join(), /cells of 4 pixels/);
  assert.match(bad((d) => { d.scene.title.rows[0] = "#".repeat(21) + "#." + ".".repeat(21); }).join(), /cells 21 and 22/);
  { const d = JSON.parse(text); d.scene.palms.x = -600; const c = S.compile(d).scene;
    assert.ok(S.engine2Check(c).problems.some((m) => /starts at pixel/.test(m)), "palm off the screen refused"); }
  { const d = JSON.parse(text); d.scene.palms.near = 1; const c = S.compile(d).scene;
    assert.ok(S.engine2Check(c).problems.length, "palms over the car refused"); }
});

test("the sketch follows scene.py: video2's stored frame hashes", () => {
  const p = path.join(chip, "sw", "designs", "synthwave.json");
  if (!fs.existsSync(p)) return "skipped: no sw/designs/synthwave.json in " + chip;
  const d = JSON.parse(fs.readFileSync(p, "utf8"));
  const c = S.compile(d);
  assert.deepStrictEqual(c.errors, []);
  const crypto = require("crypto");
  d.check.frames.forEach((k, i) => assert.strictEqual(crypto.createHash("sha256").update(S.render(c.scene, k)).digest("hex"), d.check.sha256[i], `frame ${k}`));
  return `${d.check.frames.length} frames identical`;
});

test("the sketch draws the scene", () => {
  const c = S.compile(def).scene, f0 = S.render(c, 0);
  const at = (f, x, y) => f[y * 640 + x];
  const s = def.scene, [cx, cy] = s.sun.centre;
  assert.notStrictEqual(at(f0, cx, cy), at(f0, 5, 20), "sun differs from sky");
  // car: the light bar row is the light colour on both sides
  const k = s.car, top = k.bottom - k.rows.length * k.cell + 1, r = k.rows.findIndex((x) => x.includes("o"));
  const col = k.rows[r].indexOf("o"), x = 320 - (k.rows[0].length - col) * k.cell + 2, y = top + r * k.cell + 2;
  assert.strictEqual(at(f0, x, y), c.car.light & 0x77, "light bar");
  assert.strictEqual(at(f0, 639 - x, y), c.car.light & 0x77, "mirrored light bar");
  const pl = S.palmPlacements(c, 0);
  assert.ok(pl.length >= 2 && pl[0].cell > pl[pl.length - 1].cell, "palms get smaller with distance");
  for (const v of new Set(f0)) assert.strictEqual(v & 0x88, 0, "only colour wires");
  const f8 = S.render(c, 8);
  let moved = 0; for (let yy = s.horizon; yy < 480; yy++) if (at(f0, 600, yy) !== at(f8, 600, yy)) moved++;
  assert.ok(moved > 0, "the grid moves");
  return `${new Set(f0).size} colours; palm cells ${pl.map((p) => p.cell).join(", ")}; ${moved} ground lines change by frame 8`;
});

// ----- the exact chip model -----
const chipPart = S.chipDesign(def);
function exactCheck() {
  let out;
  try {
    const tmp = path.join(require("os").tmpdir(), `designer-chip-${process.pid}.json`);
    fs.writeFileSync(tmp, JSON.stringify(chipPart.design));
    out = execFileSync("python3", [path.join(here, "serve.py"), "--writes", tmp, "--chip", chip], { encoding: "utf8", maxBuffer: 1 << 28 });
    fs.unlinkSync(tmp);
  } catch (e) {
    out = e.stdout || "";
    if (e.status !== 3 && e.status !== 2) throw new Error(`serve.py --writes failed: ${e.message}`);
  }
  const r = JSON.parse(out);
  if (!r.ok && r.waiting) return { skip: r.waiting };
  if (!r.ok) throw new Error("the build command refused the default design: " + r.error);
  const P = require(path.join(fs.existsSync(path.join(chip, "docs", "playground", "pemu.js")) ? chip : root, "docs", "playground", "pemu.js"));
  const { runExact } = require("./exact.js");
  const t0 = Date.now();
  const res = runExact(P, r.writes, nframes);
  if (res.nproblems) throw new Error(`VGA timing: ${res.problems[0]} (${res.nproblems} problems)`);
  const c = S.compile(chipPart.design).scene;
  const diffs = res.frames.map((f, k) => { const s = S.render(c, k); let n = 0; for (let i = 0; i < s.length; i++) if (s[i] !== f[i]) n++; return n; });
  if (diffs.some((d) => d)) throw new Error(`pixels differing from the sketch per frame: ${diffs.join(", ")}`);
  return { msg: `${res.frames.length} frames identical in ${((Date.now() - t0) / 1000).toFixed(1)} s; not on the chip yet, so not compared: ${chipPart.left.join(", ")}` };
}
try {
  const r = exactCheck();
  if (r.skip) console.log(`SKIP  exact chip model frame = sketch: waiting for the chip programs (${r.skip})`);
  else console.log(`ok    exact chip model frame = sketch: ${r.msg}`);
} catch (e) { failed++; console.log(`FAIL  exact chip model frame = sketch: ${e.message}`); }

console.log(failed ? `${failed} FAILED` : "all passed");
process.exit(failed ? 1 : 0);
