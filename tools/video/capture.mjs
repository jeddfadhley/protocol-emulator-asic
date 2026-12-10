// Frame-exact screen captures of the site for the demo video. No dependencies: Node 22+ (global WebSocket) and Chrome.
//
//   node tools/video/capture.mjs --base http://127.0.0.1:18799 --out DIR [shot ...]
//
// The page's clock is virtual: performance.now, Date.now, requestAnimationFrame, setTimeout/setInterval, CSS animations
// and <video> elements advance by exactly 1/60 s per captured frame, however long Chrome takes to draw it. So every MP4
// is a true 60 fps recording at 1920x1080 even on a loaded Mac. Scrolling and the mouse are driven per frame too.
// Headless screenshots have no cursor, so a pixel arrow is drawn into the page where the mouse is.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); if (i < 0) return d; const v = args[i + 1]; args.splice(i, 2); return v; };
const BASE = opt("--base", "http://127.0.0.1:18799");
const OUT = opt("--out", "captures");
const FPS = +opt("--fps", "60");
const W = 1920, H = 1080;
const CHROME = opt("--chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
fs.mkdirSync(OUT, { recursive: true });

// ---------- the virtual clock, installed before any page script ----------
const SHIM = `(() => {
  const V = window.__v = { now: 0, raf: [], timers: [], id: 1 };
  const realRAF = window.requestAnimationFrame.bind(window), realST = window.setTimeout.bind(window);
  const base = Date.now();
  performance.now = () => V.now;
  Date.now = () => Math.floor(base + V.now);
  window.requestAnimationFrame = cb => { const id = V.id++; V.raf.push([id, cb]); return id; };
  window.cancelAnimationFrame = id => { V.raf = V.raf.filter(r => r[0] !== id); };
  const add = (cb, ms, a, every) => { const id = V.id++; ms = Math.max(0, +ms || 0);
    V.timers.push({ id, at: V.now + ms, cb, a, every: every ? Math.max(1, ms) : 0 }); return id; };
  window.setTimeout = (cb, ms, ...a) => add(cb, ms, a, false);
  window.setInterval = (cb, ms, ...a) => add(cb, ms, a, true);
  window.clearTimeout = window.clearInterval = id => { V.timers = V.timers.filter(t => t.id !== id); };
  HTMLMediaElement.prototype.play = function () { realST(() => this.dispatchEvent(new Event("playing")), 0); return Promise.resolve(); };
  V.step = async dt => {
    const end = V.now + dt;
    for (let guard = 0; guard < 10000; guard++) {
      let next = null;
      for (const t of V.timers) if (t.at <= end && (!next || t.at < next.at)) next = t;
      if (!next) break;
      V.now = Math.max(V.now, next.at);
      if (next.every) next.at += next.every; else V.timers = V.timers.filter(t => t !== next);
      try { typeof next.cb === "function" ? next.cb(...next.a) : 0; } catch (e) { console.error(e); }
    }
    V.now = end;
    for (const a of document.getAnimations()) {
      if (a.__vt === undefined) { a.pause(); a.__vt = +a.currentTime || 0; } else a.__vt += dt;
      try { a.currentTime = a.__vt; } catch (e) {}
    }
    const seeks = [];
    for (const v of document.querySelectorAll("video")) {
      if (v.readyState < 1) continue;
      if (v.__vt === undefined) { v.pause(); v.__vt = 0; } else v.__vt += dt / 1000;
      let t = v.__vt; if (v.loop && v.duration) t %= v.duration; else if (v.duration) t = Math.min(t, v.duration - 0.001);
      if (Math.abs(v.currentTime - t) > 1e-4) seeks.push(new Promise(r => { v.addEventListener("seeked", r, { once: true }); realST(r, 400); v.currentTime = t; }));
    }
    await Promise.all(seeks);
    const q = V.raf; V.raf = [];
    for (const [, cb] of q) try { cb(V.now); } catch (e) { console.error(e); }
    await new Promise(r => realRAF(() => r()));
  };
  V.cursor = (x, y, show) => {
    let c = document.getElementById("__cursor");
    if (!c) { c = document.createElement("div"); c.id = "__cursor";
      c.style.cssText = "position:fixed;left:0;top:0;width:24px;height:36px;z-index:2147483647;pointer-events:none;image-rendering:pixelated;";
      c.innerHTML = '<svg width="24" height="36" viewBox="0 0 12 18" shape-rendering="crispEdges"><path fill="#000" d="M0 0h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1H8v1h1v2h1v2H8v1H7v-2H6v-2H5v1H4v1H3v1H2v1H1v1H0z"/><path fill="#fff" d="M1 2h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1h1v1H7v3h1v2H7v-2H6v-2H5v-1H4v1H3v1H2v1H1z"/></svg>';
      document.documentElement.append(c); }
    c.style.display = show ? "block" : "none"; c.style.transform = "translate(" + x + "px," + y + "px)";
  };
})();`;

// ---------- Chrome and CDP ----------
async function launch() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "cap-chrome-"));
  const proc = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`,
    `--window-size=${W},${H}`, "--hide-scrollbars", "--mute-audio", "--no-first-run", "--no-default-browser-check",
    "--force-device-scale-factor=1", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--font-render-hinting=none", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const port = await new Promise((res, rej) => {
    let buf = "";
    proc.stderr.on("data", d => { buf += d; const m = buf.match(/DevTools listening on ws:\/\/[^:]+:(\d+)\//); if (m) res(m[1]); });
    proc.on("exit", c => rej(new Error("chrome exited " + c)));
  });
  const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const page = list.find(t => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r, { once: true }));
  let id = 0; const wait = new Map(); const handlers = [];
  ws.addEventListener("message", e => {
    const m = JSON.parse(e.data);
    if (m.id && wait.has(m.id)) { const { res, rej } = wait.get(m.id); wait.delete(m.id); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); }
    else if (m.method) handlers.forEach(h => h(m));
  });
  const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; wait.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
  const close = async () => { try { ws.close(); } catch (e) {} if (proc.exitCode === null && proc.signalCode === null) {
      const gone = new Promise(r => { proc.once("exit", r); setTimeout(r, 4000); }); proc.kill("SIGTERM"); await gone; }
    try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); } catch (e) {} };
  return { send, handlers, close };
}

async function session() {
  const c = await launch();
  await c.send("Page.enable"); await c.send("Runtime.enable");
  c.handlers.push(m => { if (m.method === "Runtime.exceptionThrown") console.error("page:", m.params.exceptionDetails.text, m.params.exceptionDetails.exception?.description?.slice(0, 200)); });
  await c.send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false });
  await c.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }, { name: "prefers-color-scheme", value: "light" }] });
  await c.send("Page.addScriptToEvaluateOnNewDocument", { source: SHIM });
  const ev = async (expr) => { const r = await c.send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(expr.slice(0, 80) + ": " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text)); return r.result.value; };
  const go = async (url) => {
    const loaded = new Promise(r => { const h = m => { if (m.method === "Page.loadEventFired") { c.handlers.splice(c.handlers.indexOf(h), 1); r(); } }; c.handlers.push(h); });
    await c.send("Page.navigate", { url: BASE + "/" + url });
    await loaded;
    await ev("document.fonts.ready.then(() => 1)");
    await ev("document.documentElement.style.scrollBehavior = 'auto'; 1");
    for (let i = 0; i < 30; i++) await ev("__v.step(1000/60)");   // settle half a virtual second before recording
  };
  return { c, ev, go };
}

class Recorder {
  // clip: [x, y, w, h] in viewport CSS pixels, drawn at 1920 wide (a sharp zoom, not an upscale)
  constructor(s, name, clip = null) {
    this.s = s; this.name = name; this.n = 0; this.mouse = null; this.clip = clip;
    this.ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
      "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", String(FPS),
      path.join(OUT, name + ".mp4")], { stdio: ["pipe", "inherit", "inherit"] });
    this.done = new Promise(r => this.ff.on("exit", r));
  }
  async frame() {
    await this.s.ev(`__v.step(${1000 / FPS})`);
    const p = { format: "jpeg", quality: 94, optimizeForSpeed: true };
    if (this.clip) { const [x, y, w, h] = this.clip; const sy = await this.s.ev("scrollY");
      p.clip = { x, y: y + sy, width: w, height: h, scale: W / w }; }
    const { data } = await this.s.c.send("Page.captureScreenshot", p);
    const buf = Buffer.from(data, "base64");
    if (!this.ff.stdin.write(buf)) await new Promise(r => this.ff.stdin.once("drain", r));
    this.n++;
  }
  async hold(sec) { for (let i = 0, n = Math.round(sec * FPS); i < n; i++) await this.frame(); }
  // f(t) for t in [0,1] each frame, eased
  async tween(sec, f, ease = easeInOut) { const n = Math.max(1, Math.round(sec * FPS)); for (let i = 1; i <= n; i++) { await f(ease(i / n)); await this.frame(); } }
  async scrollTo(y, sec, ease) {
    const y0 = await this.s.ev("scrollY");
    await this.tween(sec, t => this.s.ev(`scrollTo(0, ${y0 + (y - y0) * t}); 1`), ease);
  }
  async move(x, y) {
    this.mouse = [x, y];
    await this.s.c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, pointerType: "mouse" });
    await this.s.ev(`__v.cursor(${x}, ${y}, true); 1`);
  }
  async glide(x, y, sec) {
    const [x0, y0] = this.mouse || [W / 2, H + 40];
    await this.tween(sec, t => this.move(Math.round(x0 + (x - x0) * t), Math.round(y0 + (y - y0) * t)));
  }
  async click() {
    const [x, y] = this.mouse;
    for (const type of ["mousePressed", "mouseReleased"]) await this.s.c.send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1, pointerType: "mouse" });
  }
  async hideCursor() { await this.s.ev("__v.cursor(0, 0, false); 1"); this.mouse = null; }
  async end() { this.ff.stdin.end(); await this.done; console.log(`${this.name}.mp4: ${this.n} frames, ${(this.n / FPS).toFixed(2)} s`); }
}
// a 16:9 box of the viewport around a pinned element, at least 960 wide
async function stageClip(s, sel) {
  const b = await box(s, sel);
  let w = Math.max(960, Math.ceil(b[2] + 48)), h = Math.round(w * 9 / 16);
  if (h < b[3] + 32) { h = Math.ceil(b[3] + 32); w = Math.round(h * 16 / 9); }
  const x = Math.round(b[0] + b[2] / 2 - w / 2), y = Math.round(Math.min(Math.max(0, b[1] + b[3] / 2 - h / 2), H - h));
  return [x, y, w, h];
}
const easeInOut = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const linear = t => t;

const top = (s, sel) => s.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); return e ? e.getBoundingClientRect().top + scrollY : null; })()`);
const box = (s, sel) => s.ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()`);
const centre = async (s, sel) => { const b = await box(s, sel); if (!b) throw new Error("no element " + sel); return [Math.round(b[0] + b[2] / 2), Math.round(b[1] + b[3] / 2)]; };

// ---------- the shots ----------
const SHOTS = {
  // Write-up: the claim scroll moment. The pinned stage draws the usual transmitter's drifting edges, then the shipped
  // one's edges staying on the dashed ticks, as the section's track scrolls past.
  async "claim-scroll"(s) {
    await s.go("writeup.html");
    const t0 = await top(s, "#sc-claim");
    const h = await s.ev(`document.querySelector("#sc-claim").offsetHeight`);
    const r = new Recorder(s, "claim-scroll");
    await s.ev(`scrollTo(0, ${t0 - 300}); 1`);
    await r.hold(0.6);
    await r.scrollTo(t0 + h - 1080 + 40, 11, linear);
    await r.hold(1.5);
    await r.end();
  },
  // Results: the oscilloscope follows the squares as the stage scrolls, then a hover picks single decoders.
  async "results-scope"(s) {
    await s.go("results.html");
    const sel = ".scrolly";
    const t0 = await top(s, sel);
    const h = await s.ev(`document.querySelector(${JSON.stringify(sel)}).offsetHeight`);
    const r = new Recorder(s, "results-scope");
    await s.ev(`scrollTo(0, ${t0 - 200}); 1`);
    await r.hold(0.5);
    await r.scrollTo(t0 + h - 1080 - 40, 12, linear);
    await r.hold(0.8);
    // hover across a few passed squares
    const cells = await s.ev(`[...document.querySelectorAll(".sc-stage .sg-grid li.pass")].map(li => { const b = li.getBoundingClientRect(); return [Math.round(b.left + b.width / 2), Math.round(b.top + b.height / 2)]; }).filter(p => p[1] > 0 && p[1] < innerHeight)`);
    const pick = [0.1, 0.35, 0.6, 0.85].map(f => cells[Math.floor(f * (cells.length - 1))]).filter(Boolean);
    for (const [x, y] of pick) { await r.glide(x, y, 0.6); await r.hold(1.1); }
    await r.glide(1900, 1060, 0.5);
    await r.hideCursor();
    await r.hold(0.8);
    await r.end();
  },
  // Landing: the hero with the layout spin, held.
  async "landing"(s) {
    await s.go("index.html");
    const r = new Recorder(s, "landing");
    await r.hold(8);
    await r.end();
  },
  // A sweep down the landing page and on through the write-up, results, playground: what the site is, fast.
  async "page-sweep"(s) {
    const r0 = [];
    for (const [page, sec] of [["index.html", 6], ["results.html", 5], ["verification.html", 4]]) {
      await s.go(page);
      const r = new Recorder(s, "sweep-" + page.replace(".html", ""));
      const max = await s.ev("document.documentElement.scrollHeight - innerHeight");
      await r.hold(0.4);
      await r.scrollTo(Math.min(max, 1080 * 6), sec, easeInOut);
      await r.hold(0.3);
      await r.end();
      r0.push(path.join(OUT, "sweep-" + page.replace(".html", "") + ".mp4"));
    }
    const list = path.join(OUT, "sweep-list.txt");
    fs.writeFileSync(list, r0.map(f => `file '${path.resolve(f)}'`).join("\n"));
    await new Promise(res => spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", list, "-c", "copy", path.join(OUT, "page-sweep.mp4")], { stdio: "inherit" }).on("exit", res));
    r0.forEach(f => fs.rmSync(f)); fs.rmSync(list);
    console.log("page-sweep.mp4 joined");
  },
  // Landing: "Change byte B and compare the two traces". Each byte redraws the second trace on the same tick ruler.
  async "byte-b"(s) {
    await s.go("index.html");
    const t0 = await top(s, "#timing");
    await s.ev(`scrollTo(0, ${t0 - 90}); 1`);
    for (let i = 0; i < 10; i++) await s.ev("__v.step(1000/60)");
    const fig = await box(s, "#timing .bench");
    const r = new Recorder(s, "byte-b", [Math.round(fig[0] - 156), Math.round(fig[1] - 120), 960, 540]);
    await r.hold(0.8);
    for (const v of ["A7", "00", "FF", "3C"]) {
      await r.glide(...(await centre(s, "#byte")), 0.6); await r.click();
      await s.ev(`document.querySelector("#byte").select(); 1`);
      await r.hold(0.2);
      for (const ch of v) { await s.c.send("Input.insertText", { text: ch }); await r.hold(0.18); }
      await r.glide(...(await centre(s, "#byte-form button")), 0.45); await r.click();
      await r.hold(2.0);
    }
    await r.glide(1900, 1060, 0.4); await r.hideCursor(); await r.hold(0.3);
    await r.end();
  },
  // Playground dare: the UART preset holds (same ticks on both random data sets); the data-counted loop moves an edge.
  async "playground-dare"(s) {
    await s.go("playground/index.html");
    await s.ev(`document.querySelector("#tour")?.remove(); document.querySelector("#tour-led")?.remove(); 1`);
    const t0 = await top(s, "#dare");
    await s.ev(`scrollTo(0, ${t0 - 120}); 1`);
    for (let i = 0; i < 10; i++) await s.ev("__v.step(1000/60)");
    const pan = await box(s, "#dare");
    const r = new Recorder(s, "playground-dare", [Math.round(pan[0] + pan[2] / 2 - 680), Math.round(pan[1] - 20), 1360, 765]);
    const presets = await s.ev(`[...document.querySelectorAll("#dare-presets button")].map(b => b.textContent)`);
    const btn = i => centre(s, `#dare-presets button:nth-child(${i + 1})`);
    const iu = Math.max(0, presets.findIndex(t => /UART/.test(t)));
    const il = Math.max(0, presets.findIndex(t => /counted by data/.test(t)));
    await r.hold(0.5);
    await r.glide(...(await btn(iu)), 0.7); await r.click(); await r.hold(0.6);
    await r.glide(...(await centre(s, "#dare-run")), 0.7); await r.click(); await r.hold(3.2);
    await r.glide(...(await btn(il)), 0.8); await r.click(); await r.hold(0.6);
    await r.glide(...(await centre(s, "#dare-run")), 0.7); await r.click(); await r.hold(3.2);
    await r.glide(1900, 1060, 0.4); await r.hideCursor();
    await r.end();
  },
  // Zoomed versions: the pinned stage only, 960x540 of the page drawn at 1920x1080.
  async "claim-zoom"(s) {
    // Staged: the tick ruler (step 1), the usual transmitter (step 2) and the shipped one (step 3), each drawn by
    // scrolling and then held, so the cut can rest on each finished drawing. Timeline (s): 0-0.8 hold, 0.8-3.3 ruler,
    // 3.3-7.3 usual draws, 7.3-9.3 usual held, 9.3-13.3 Chronium draws, 13.3-16.3 held.
    await s.go("writeup.html");
    await s.ev(`document.head.insertAdjacentHTML("beforeend", "<style>aside{visibility:hidden}</style>"); 1`);
    const yAt = await s.ev(`(() => { const sec = document.querySelector("#sc-claim"), tr = sec.querySelector(".sc-track");
      const top = parseFloat(getComputedStyle(sec).getPropertyValue("--sc-top")) || 0, docTop = sec.getBoundingClientRect().top + scrollY;
      return [docTop - top, tr.offsetHeight / (+sec.dataset.steps)]; })()`);
    const y = f => yAt[0] + f * yAt[1];
    await s.ev(`scrollTo(0, ${y(0.02)}); 1`);
    for (let i = 0; i < 10; i++) await s.ev("__v.step(1000/60)");
    const r = new Recorder(s, "claim-zoom", await stageClip(s, "#sc-claim .sc-pin"));
    await r.hold(0.8);
    await r.scrollTo(y(0.98), 2.5, easeInOut);
    await r.scrollTo(y(1.98), 4.0, linear);
    await r.hold(2.0);
    await r.scrollTo(y(2.995), 4.0, linear);
    await r.hold(3.0);
    await r.end();
  },
  async "results-zoom"(s) {
    await s.go("results.html");
    const t0 = await top(s, ".scrolly");
    const h = await s.ev(`document.querySelector(".scrolly").offsetHeight`);
    await s.ev(`scrollTo(0, ${t0 + 5}); 1`);
    for (let i = 0; i < 5; i++) await s.ev("__v.step(1000/60)");
    await s.ev(`document.head.insertAdjacentHTML("beforeend", "<style>aside{visibility:hidden}</style>"); 1`);
    const r = new Recorder(s, "results-zoom", await stageClip(s, ".scrolly .sc-pin"));
    await r.hold(0.6);
    await r.scrollTo(t0 + h - 1080 + 60, 12, linear);
    await r.hold(0.6);
    const cells = await s.ev(`[...document.querySelectorAll(".sc-stage .sg-grid li.pass")].map(li => { const b = li.getBoundingClientRect(); return [Math.round(b.left + b.width / 2), Math.round(b.top + b.height / 2)]; })`);
    const pick = [0.12, 0.4, 0.66, 0.9].map(f => cells[Math.floor(f * (cells.length - 1))]).filter(Boolean);
    for (const [x, y] of pick) { await r.glide(x, y, 0.6); await r.hold(1.1); }
    await r.glide(r.clip[0] + r.clip[2] - 10, r.clip[1] + r.clip[3] + 30, 0.5); await r.hideCursor();
    await r.hold(0.6);
    await r.end();
  },
  // Stills for the storyboard and for picking crop boxes.
  async "stills"(s) {
    for (const p of ["index.html", "writeup.html", "results.html", "playground/index.html"]) {
      await s.go(p);
      const { data } = await s.c.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(OUT, "still-" + p.replace(/\W+/g, "-") + ".png"), Buffer.from(data, "base64"));
    }
  },
};

const want = args.length ? args : Object.keys(SHOTS).filter(k => k !== "stills");
for (const name of want) {
  if (!SHOTS[name]) { console.error("unknown shot " + name + "; have " + Object.keys(SHOTS).join(", ")); process.exit(2); }
  const s = await session();
  const t = Date.now();
  try { await SHOTS[name](s); } finally { await s.c.close(); }
  console.log(`${name}: ${((Date.now() - t) / 1000).toFixed(0)} s`);
}
process.exit(0);
