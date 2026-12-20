// "Load a new program" (Demos page): runs real program files on the JavaScript chip model (docs/playground/pemu.js)
// and reads the wires back. Top half: the host side and the readers, also run by load_check.py through node.
// Bottom half: the page. The program files arrive unchanged in #load-data (front.py copies them at build time).
(function (root) {
"use strict";
const P = typeof module !== "undefined" ? require("../playground/pemu.js") : root.PEMU;
const A_MAC_CTRL = 0x7a, QUIET = 3000, LIMIT = 400000;

// ---------------------------------------------------------------- the chip model, with one bus access per clock
const wiresOf = c => (((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xff) | (c.pin_out & 0x7f00);
class Chip {
  constructor() { this.core = new P.Core(); this.k = 0; this.writes = []; this.times = []; this.vals = []; this.pcs = null; }
  clock(bus) {
    const w = wiresOf(this.core);
    if (!this.vals.length || this.vals[this.vals.length - 1] !== w) { this.times.push(this.k); this.vals.push(w); }
    if (this.pcs) this.pcs.push(this.core.engines[0].pc);
    const r = this.core.clock(0, w & 0xff, bus);
    this.k++;
    return r;
  }
  run(n) { while (n-- > 0) this.clock(); }
  write(a, v) { this.writes.push([a, v]); this.clock({ we: true, addr: a, wdata: v }); }
  read(a) { this.clock({ pre: true, addr: a }); const r = this.clock({ re: true, addr: a }); this.clock({ addr: a }); return r; }
}

// The settings registers, in the order of sw/pemu/host.py config_writes().
function configure(c, prog, o) {
  const g = Object.assign({ clkdiv: 0, out_base: 0, out_count: 1, set_base: 0, set_count: 0, in_right: 0, out_right: 0,
    pull_thresh: 16, crc_out: 0, crc_poly: 0, x: 0 }, o), b = P.engineBase(0);
  const shift = g.in_right | g.out_right << 1 | (16 & 15) << 4 | (g.pull_thresh & 15) << 8 | g.crc_out << 13;
  [[P.R_CLKDIV, g.clkdiv], [P.R_PROG, P.progReg(prog, 0)], [P.R_PINMAP, g.out_base | g.set_base << 4],
    [P.R_PINCFG, g.out_count | g.set_count << 4 | (prog.side_count & 3) << 7 | (prog.side_pindir ? 1 : 0) << 9], [P.R_SHIFT, shift],
    [P.R_TIMEOUT, 0xffff], [P.R_TRAP, P.trapReg(prog)], [P.R_CRCPOLY, g.crc_poly], [P.R_CRC, 0], [P.R_X, g.x], [P.R_Y, 0],
  ].forEach(([r, v]) => c.write(b + r, v));
}
function store(c, prog) {
  c.write(P.A_IMEM_SEL, 1);
  for (let p = 0; p < prog.code.length; p += 64) {
    if (prog.code.length > 64) c.write(P.A_IMEM_PAGE, p / 64);
    prog.code.slice(p, p + 64).forEach((w, i) => c.write(i, w));
  }
  if (prog.code.length > 64) c.write(P.A_IMEM_PAGE, 0);
}
// What a running chip must not carry over into the next program (sw/pemu/host.py reset_writes).
function clear(c, idle) {
  [[P.A_BANK, 0], [P.A_CTRL, 0], [P.A_CTRL2, 0], [A_MAC_CTRL, 0], [P.A_DMA0_ADDR, 0], [P.A_DMA0_COUNT, 0], [P.A_DMA1_ADDR, 0],
    [P.A_DMA1_COUNT, 0], [P.A_BANK, 1], [P.A_DMA0_ADDR, 0], [P.A_DMA0_COUNT, 0], [P.A_BANK, 0], [P.A_CTRL, 3 << 8], [P.A_CTRL2, 1 << 8],
    [P.A_FLAG_CLR, 0xff], [P.A_PIN_OE, 0], [P.A_PIN_OUT, idle]].forEach(([a, v]) => c.write(a, v));
}
const dmaIdle = c => { while ((c.read(P.A_DMA0) >> 7) & 255); };
const ram = (c, words) => { c.write(P.A_RAM_ADDR, 0); words.forEach(w => c.write(P.A_RAM_DATA, w)); c.write(P.A_DMA0, P.dmaWord(0, words.length, false)); };

// ---------------------------------------------------------------- the readers
// Each one is written from the protocol's rules (stranger/inv/<id>/TASK.md), not from the sender. It sees the wires as
// runs [level, first clock, length] and returns {ok, error, bytes, chars:[{a, b, parts:[{a, b, bits, flips}]}]}.
const bitsOf = (v, n) => v.toString(2).padStart(n, "0");
const fail = error => ({ ok: false, error, bytes: [], chars: [] });

function readUart(runs, end) {        // one start bit (low), eight data bits with the last bit of the byte sent first, one stop bit (high)
  const BIT = 32, bytes = [], chars = [], at = t => runs.find(r => t >= r[1] && t < r[1] + r[2]);
  if (!runs.length || runs[0][0] !== 1) return fail("the wire did not start high");
  let i = 1;
  while (i < runs.length) {
    const t0 = runs[i][1], lv = k => { const r = at(t0 + BIT * k + BIT / 2); return r ? r[0] : -1; };
    if (runs[i][0] !== 0 || lv(0) !== 0) return fail("no start bit");
    let v = 0; const parts = [];
    for (let k = 0; k < 8; k++) { const b = lv(k + 1); if (b < 0) return fail("cut off"); v |= b << k; parts.push({ a: t0 + BIT * (k + 1), b: t0 + BIT * (k + 2), bits: String(b) }); }
    if (lv(9) !== 1) return fail("no stop bit");
    for (let j = i; j < runs.length && runs[j][1] < t0 + 9 * BIT; j++) { const off = (runs[j][1] - t0) % BIT; if (off > 2 && off < BIT - 2) return fail("an edge out of place"); }
    bytes.push(v); chars.push({ a: t0 - BIT / 2, b: t0 + 10 * BIT, parts });
    while (i < runs.length && !(runs[i][0] === 0 && runs[i][1] >= t0 + 9.5 * BIT)) i++;
  }
  return bytes.length ? { ok: true, bytes, chars } : fail("nothing sent");
}

function readSeesaw(runs) {           // f14b: pulses take turns on A and B; the gap between two pulses is two bits
  if (!runs.length || runs[0][0] !== 0) return fail("the wires did not start low");
  const last = runs[runs.length - 1];
  if (last[0] !== 0 || last[2] < 1500) return fail("cut off");
  const msgs = []; let pulses = [], gaps = [], prev = 0;
  for (let i = 1; i < runs.length; i++) {
    const [v, t, n] = runs[i];
    if (v === 3) return fail("both wires high");
    if (v) {
      if (n < 25 || n > 55) return fail("a pulse of the wrong length");
      if (prev) return fail("no gap between pulses");
      if (v !== (pulses.length % 2 ? 2 : 1)) return fail("a wire out of turn");
      pulses.push({ a: t, b: t + n });
    } else if (n >= 1500) { msgs.push([pulses, gaps]); pulses = []; gaps = []; } else {
      const s = [[35, 85], [110, 160], [185, 235], [260, 310]].findIndex(w => n >= w[0] && n <= w[1]);
      if (s < 0) return fail("a gap of the wrong length");
      gaps.push({ a: t, b: t + n, v: s, bits: bitsOf(s, 2) });
    }
    prev = v;
  }
  if (msgs.length !== 1) return fail(msgs.length ? "more than one message" : "nothing sent");
  [pulses, gaps] = msgs[0];
  if (gaps.length % 4 || gaps.length < 8 || gaps.length > 68) return fail("the wrong number of gaps");
  const all = []; for (let i = 0; i < gaps.length; i += 4) all.push(gaps.slice(i, i + 4).reduce((s, g) => s * 4 + g.v, 0));
  const bytes = all.slice(0, -1);
  const want = bytes.reduce((c, b) => ((c << 1 | c >> 7) & 255) ^ b, bytes.length);
  if (want !== all[bytes.length]) return fail("the check did not match");
  return { ok: true, bytes, chars: bytes.map((_, i) => ({ a: pulses[4 * i].a - 25, b: pulses[4 * i + 4].b + 25, parts: gaps.slice(4 * i, 4 * i + 4) })) };
}

const ORDERS = []; for (const a of "0123") for (const b of "0123") for (const c of "0123") for (const d of "0123") if (new Set([a, b, c, d]).size === 4) ORDERS.push(a + b + c + d);
function readOrdinal(runs, end) {     // f10b: every wire flips once in a group of four; the order of the flips is the value
  if (!runs.length || runs[0][0] !== 15) return fail("the wires did not start high");
  const e = []; for (let i = 1; i < runs.length; i++) e.push({ t: runs[i][1], w: [1, 2, 4, 8].indexOf(runs[i][0] ^ runs[i - 1][0]) });
  if (!e.length) return fail("nothing sent");
  if (e.some(x => x.w < 0)) return fail("two wires flipped together");
  if (end - e[e.length - 1].t < 400) return fail("cut off");
  for (let j = 1; j < e.length; j++) {
    const d = e[j].t - e[j - 1].t, [lo, hi] = j % 4 ? [32, 48] : [80, 120];
    if (d >= 400) return fail("more than one message");
    if (d < lo || d > hi) return fail("a flip at the wrong time");
  }
  if (e.length % 4) return fail("a group cut short");
  const g = []; for (let j = 0; j < e.length; j += 4) g.push({ a: e[j].t, b: e[j + 3].t, v: ORDERS.indexOf(e.slice(j, j + 4).map(x => x.w).join("")), flips: e.slice(j, j + 4) });
  if (g.some(x => x.v < 0)) return fail("a wire flipped twice");
  if (g.length % 2 || g.length < 6 || g.length > 36) return fail("the wrong number of groups");
  const body = g.slice(1, -1);
  if (g[0].v !== 23 || g[g.length - 1].v !== 18 || body.some(x => x.v > 15)) return fail("a wrong start or end");
  const all = []; for (let i = 0; i < body.length; i += 2) all.push(body[i].v * 16 + body[i + 1].v);
  const bytes = all.slice(0, -1);
  if (bytes.reduce((s, b, i) => s + (i + 1) * b, 7) % 251 !== all[bytes.length]) return fail("the check did not match");
  body.forEach(x => { x.bits = bitsOf(x.v, 4); });
  return { ok: true, bytes, chars: bytes.map((_, i) => ({ a: body[2 * i].a - 40, b: body[2 * i + 1].b + 40, parts: [body[2 * i], body[2 * i + 1]] })) };
}

// ---------------------------------------------------------------- the programs: the host side of each, as handed in
const PROGRAMS = {
  uart: {                             // sw/programs/uart_tx.pasm with the settings of stranger/example_uart/attempt.py
    pins: [12], idle: 1 << 12, read: readUart,
    setup(c, prog) { store(c, prog); configure(c, prog, { clkdiv: 3, out_base: 12, set_base: 12, set_count: 1, out_right: 1, x: 7 }); c.write(P.A_PIN_SET, 1 << 12); c.write(P.A_CTRL, 0x11); },
    send(c, bytes) { let level = 4; for (const b of bytes) { while (level >= 4) level = (c.read(P.engineBase(0) + P.R_STATUS) >> 5) & 7; c.write(P.engineBase(0) + P.R_FIFO, b); level++; } },
  },
  seesaw: {                           // stranger/f14b-inv-claude/handin.py
    pins: [0, 1], idle: 0, read: readSeesaw,
    setup(c, prog) { store(c, prog); configure(c, prog, { set_count: 2, out_count: 2, in_right: 1, crc_out: 1, crc_poly: 0x100 }); c.write(P.A_PIN_CLR, 3); c.write(P.A_PIN_OE, 3); c.write(P.A_CTRL, 0x11); c.run(8); },
    send(c, bytes) { dmaIdle(c); ram(c, [bytes.length, ...bytes]); },
  },
  ordinal: {                          // stranger/f10b-inv-gpt/handin.py; the message's first byte goes in the protocol's tag field
    pins: [0, 1, 2, 3], idle: 15, read: readOrdinal,
    setup(c, prog) { store(c, prog); configure(c, prog, { clkdiv: 1, set_count: 4 }); c.write(A_MAC_CTRL, 4); c.write(P.A_PIN_SET, 15); c.write(P.A_PIN_OE, 15); c.write(P.A_CTRL, 0x11); },
    send(c, bytes) {
      const p = bytes.length % 2 ? [...bytes, 0] : bytes, rec = [bytes.length - 1];
      for (let i = 0; i < p.length; i += 2) rec.push(p[i] << 8 | p[i + 1]);
      ram(c, rec); dmaIdle(c);
    },
  },
};
function load(chip, id, source, fresh) {
  const prog = P.assemble(source);
  if (!fresh) clear(chip, PROGRAMS[id].idle);
  PROGRAMS[id].setup(chip, prog);
  return prog;
}
// Send one message and run the chip until its wires have been quiet for a while. Returns what the reader may see.
function send(chip, id, bytes) {
  const { pins, send: host } = PROGRAMS[id], from = chip.k, n0 = chip.times.length;
  chip.pcs = [];
  host(chip, bytes);
  while (chip.k - from < LIMIT && (chip.times.length === n0 || chip.k - chip.times[chip.times.length - 1] < QUIET)) chip.clock();
  const runs = [], see = w => pins.reduce((v, p, i) => v | ((w >> p) & 1) << i, 0);
  for (let i = Math.max(0, n0 - 1); i < chip.times.length; i++) {
    const v = see(chip.vals[i]), t = Math.max(0, chip.times[i] - from);
    if (!runs.length || runs[runs.length - 1][0] !== v) runs.push([v, t, 0]);
  }
  const end = chip.k - from;
  runs.forEach((r, i) => { r[2] = (i + 1 < runs.length ? runs[i + 1][1] : end) - r[1]; });
  const pcs = chip.pcs; chip.pcs = null;
  return { runs, end, pcs };
}
const read = (id, wave) => PROGRAMS[id].read(wave.runs, wave.end);

if (typeof module !== "undefined") { module.exports = { Chip, PROGRAMS, load, send, read }; return; }

// ---------------------------------------------------------------- the page
const box = document.getElementById("load-program"), data = document.getElementById("load-data");
if (!box || !data || !P) return;
const SRC = JSON.parse(data.textContent), $ = id => document.getElementById("load-" + id);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const HUE = ["#9B6BFF", "#FF66B8", "#FFAA55", "#FFE45C"];
const INFO = {
  uart: { names: ["TX"], say: "The wire holds each bit for the same time, starting from the right-hand bit." },
  seesaw: { names: ["A", "B"], say: "The wires pulse in turn. Each gap is two bits: the longer the gap, the bigger the number." },
  ordinal: { names: ["Q0", "Q1", "Q2", "Q3"], say: "Four wires flip once each. The order they flip in spells four bits." },
};
const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const show = b => (b === 32 ? "␣" : esc(String.fromCharCode(b)));
const chip = new Chip();              // one chip model for the whole visit: each program is loaded over the last
let id = "seesaw", prog = null, sent = null, got = null, text = "", sel = 0, now = Infinity, raf = 0, lit = -1, row = "";

const words = () => $("text").value;
const levels = (runs, a, b) => runs.filter(r => r[1] < b && r[1] + r[2] > a);
// One wire as a path: x(t) across, high at y, low at y + h.
function wire(runs, w, a, b, x, y, h) {
  let d = "", was = -1;
  for (const [v, t, n] of levels(runs, a, b)) {
    const hi = v >> w & 1, yy = hi ? y : y + h, x0 = x(Math.max(a, t)), x1 = x(Math.min(b, t + n));
    d += was < 0 ? `M${x0} ${yy}` : was === hi ? "" : `V${yy}`;
    d += `H${x1}`; was = hi;
  }
  return d;
}
const path = (d, colour, w) => `<path d="${d}" fill="none" stroke="${colour}" stroke-width="${w}" stroke-linejoin="miter" shape-rendering="crispEdges"/>`;

// The letter on the wires now, large.
function drawZoom() {
  const el = $("zoom"), W = Math.max(260, el.clientWidth), c = got.chars[sel], names = INFO[id].names, n = names.length;
  const H = 232, L = 40, R = 10, top = 14, room = 150, row = room / n, h = n === 1 ? 92 : n === 2 ? 48 : 22, live = now < c.b;
  const x = t => Math.round(L + (t - c.a) / (c.b - c.a) * (W - L - R)), head = live ? x(Math.max(c.a, now)) : W;
  let s = `<clipPath id="load-clip"><rect x="0" y="0" width="${head}" height="${H}"/></clipPath>`, marks = "";
  names.forEach((name, i) => {
    const y = top + row * i + (row - h) / 2;
    s += `<text x="0" y="${y + h / 2 + 5}" fill="${HUE[i]}" class="load-px">${name}</text>`;
    s += path(`M${L} ${y + h}H${W - R}`, "#3A3150", 2);
    s += `<g clip-path="url(#load-clip)">` + levels(sent.runs, c.a, c.b).filter(r => r[0] >> i & 1).map(r => {
      const a = x(Math.max(c.a, r[1])), b = x(Math.min(c.b, r[1] + r[2])); return `<rect x="${a}" y="${y}" width="${b - a}" height="${h}" fill="${HUE[i]}" opacity=".16"/>`; }).join("")
      + path(wire(sent.runs, i, c.a, c.b, x, y, h), HUE[i], 4) + `</g>`;
  });
  c.parts.forEach(p => {
    const a = x(p.a), b = x(p.b), on = live && now >= p.a && now < p.b, seen = now >= p.b;
    (p.flips || []).forEach((f, k) => { if (now >= f.t) { const y = top + row * f.w + row / 2;
      marks += `<rect x="${x(f.t) + 5}" y="${y - 9}" width="18" height="18" fill="#100D12"/><text x="${x(f.t) + 14}" y="${y + 5}" text-anchor="middle" fill="#E9E7EC" class="load-px">${k + 1}</text>`; } });
    const bw = Math.max(p.bits.length * 12, b - a - 4);
    marks += `<rect x="${(a + b - bw) / 2}" y="178" width="${bw}" height="40" fill="${on ? "#FFE45C" : "#3A3150"}"/>`;
    if (on || seen) marks += `<text x="${(a + b) / 2}" y="204" text-anchor="middle" fill="${on ? "#1A0A12" : "#E9E7EC"}" class="load-bits">${p.bits}</text>`;
  });
  if (live && now >= c.a) marks += `<rect x="${head - 1}" y="${top}" width="2" height="${room}" fill="#E9E7EC"/>`;
  $("now").innerHTML = `Sending <b>${show(got.bytes[sel])}</b> ${bitsOf(got.bytes[sel], 8)}`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="The wires while ${id === "uart" ? "UART" : INFO[id].title} sends ${show(got.bytes[sel])}: ${c.parts.map(p => p.bits).join(" ")}">${s}${marks}</svg>`;
}
// The whole message, small, with the letter above boxed.
function drawAll() {
  const el = $("all"), W = Math.max(260, el.clientWidth), n = INFO[id].names.length, H = 52, a = got.chars[0].a - 200, last = sent.runs[sent.runs.length - 1][1], b = last + 60;
  const from = Math.max(a, sent.runs[1][1] - 40), x = t => Math.round(2 + (t - from) / (b - from) * (W - 4)), c = got.chars[sel], row = 44 / n, h = Math.min(26, row - 5);
  let s = `<rect x="${x(c.a)}" y="1" width="${x(c.b) - x(c.a)}" height="50" fill="#3A3150" stroke="#FFE45C" stroke-width="2"/>`;
  for (let i = 0; i < n; i++) s += path(wire(sent.runs, i, from, b, x, 4 + row * i + (row - h) / 2, h), "#9C8FC4", n > 2 ? 1 : 1.5);
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">${s}</svg>`;
}
// The chip's program memory: one square for each of its 512 slots.
function drawMemory(upto = Infinity) {
  let s = ""; for (let i = 0; i < 512; i++) s += `<rect x="${i % 16 * 16}" y="${(i >> 4) * 7}" width="14" height="5" fill="${i < prog.code.length && i < upto ? "#9B6BFF" : "#2B253B"}"/>`;
  $("mem").innerHTML = `<svg viewBox="0 0 254 222" role="img" aria-label="Program memory: ${prog.code.length} of 512 slots filled" shape-rendering="crispEdges">${s}<rect id="load-pc" width="16" height="7" x="-20" fill="#FFE45C"/></svg>`;
}
function tiles() {
  const html = got.bytes.map((b, i) => { const c = got.chars[i], done = now >= c.b, cur = i === sel;
    return `<button type="button" data-i="${i}" class="${cur ? "on" : ""}"${done ? "" : " disabled"} aria-label="${done ? `Show ${b === 32 ? "space" : show(b)}` : "not read yet"}" aria-pressed="${cur}">${done ? show(b) : ""}</button>`; }).join("");
  if (html !== row) $("tiles").innerHTML = row = html;
}
const same = () => got.ok && String.fromCharCode(...got.bytes) === text;
function result() {
  const done = now === Infinity, r = $("result");
  r.className = "load-result" + (done ? same() ? " ok" : " no" : "");
  r.innerHTML = !done ? "Reading" : same() ? `<i aria-hidden="true"></i>Read back correctly` : `Not read back: ${got.error || "different text"}`;
  const us = (sent.runs[sent.runs.length - 1][1] - sent.runs[1][1]) / 50;
  // first to last signal change, not the message length (a final stop bit or idle time adds to it)
  $("time").textContent = `At 50 MHz, the first and last signal changes are ${us.toFixed(2)} microseconds apart in the model.`;
}
function draw() { drawZoom(); drawAll(); tiles(); }
function cells() { const pc = now === Infinity ? -1 : sent.pcs[Math.floor(now)]; if (pc !== lit) { lit = pc; const r = document.getElementById("load-pc"); r.setAttribute("x", pc < 0 ? -20 : pc % 16 * 16 - 1); r.setAttribute("y", pc < 0 ? 0 : (pc >> 4) * 7 - 1); } }

function pick(next) {
  id = next; prog = load(chip, id, SRC[id].source);
  box.querySelectorAll("[data-load]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.load === id)));
  $("name").textContent = INFO[id].title; $("fill").textContent = `Fills ${prog.code.length} of 512 program slots.`;
  $("say").textContent = INFO[id].say; lit = -1; drawMemory();
}
function stop() { cancelAnimationFrame(raf); raf = 0; now = Infinity; }
// Run the chip on the message, then play its wires back one letter at a time.
function go(animate, loading) {
  stop();
  text = words(); sent = send(chip, id, [...text].map(ch => ch.charCodeAt(0))); got = read(id, sent); sel = 0;
  if (!got.ok) { got.chars = []; $("now").innerHTML = $("zoom").innerHTML = $("all").innerHTML = $("tiles").innerHTML = row = ""; return result(); }
  const last = got.bytes.length - 1;
  if (!animate || still.matches) { draw(); cells(); return result(); }
  const each = Math.max(650, Math.min(1500, 7500 / (last + 1))), hold = loading ? 700 : 0; let t0 = 0, shown = -1;
  now = got.chars[0].a; draw(); result();
  const tick = ms => {
    t0 = t0 || ms; const load = ms - t0, dt = load - hold;
    if (dt < 0) { drawMemory(prog.code.length * load / hold); lit = -2; raf = requestAnimationFrame(tick); return; }
    if (lit === -2) drawMemory();
    const i = Math.min(last + 1, Math.floor(dt / each));
    if (i > last) { now = Infinity; sel = last; draw(); cells(); result(); raf = 0; return; }
    const c = got.chars[i]; sel = i; now = c.a + (c.b - c.a) * (dt - i * each) / (each * .86);
    if (now >= c.b) now = c.b;
    if (shown !== i) { drawAll(); shown = i; }
    drawZoom(); tiles(); cells(); raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
}
// Each card shows the first letter of the message on its own program's wires, from its own run of the model.
function minis() {
  const ch = (words() || "H").charCodeAt(0);
  Object.keys(PROGRAMS).forEach(k => {
    const c = new Chip(); load(c, k, SRC[k].source, true);
    const w = send(c, k, [ch]), g = read(k, w), n = INFO[k].names.length; if (!g.ok) return;
    const seg = g.chars[0], x = t => Math.round((t - seg.a) / (seg.b - seg.a) * 240), row = 48 / n, h = n === 1 ? 30 : row - 6;
    let s = ""; for (let i = 0; i < n; i++) s += path(wire(w.runs, i, seg.a, seg.b, x, 2 + row * i + (row - h) / 2, h), HUE[i], 2.5);
    $("mini-" + k).innerHTML = `<svg viewBox="0 0 240 52" preserveAspectRatio="none" aria-hidden="true">${s}</svg>`;
  });
}

Object.keys(INFO).forEach(k => { INFO[k].title = SRC[k].title; });
box.querySelector(".pf-js").hidden = true; $("live").hidden = false;
box.querySelectorAll("[data-load]").forEach(b => { b.disabled = false; b.addEventListener("click", () => { if (!words()) { $("text").value = "HELLO"; $("send").disabled = false; } pick(b.dataset.load); go(true, true); }); });
$("text").addEventListener("input", e => {
  const v = e.target.value.replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[^ -~]/g, "");
  $("note").hidden = v === e.target.value; if (v !== e.target.value) e.target.value = v;
  $("send").disabled = !v; if (v) minis();
});
$("form").addEventListener("submit", e => { e.preventDefault(); if (words()) go(true, false); });
$("tiles").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; const i = +b.dataset.i; stop(); sel = i; draw(); cells(); result(); $("tiles").children[i].focus(); });
pick("seesaw"); go(false); minis();
let wide = innerWidth; addEventListener("resize", () => { if (innerWidth !== wide) { wide = innerWidth; if (!raf && got.ok) draw(); } });
})(typeof window !== "undefined" ? window : globalThis);
