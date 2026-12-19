// The proof walkthrough (draft, 19 Dec): a small model of two copies in step, and the four-clock argument.
(function () {
"use strict";
const $ = id => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)");
for (const s of document.querySelectorAll(".how.pf")) { s.querySelector(".pf-js").hidden = true; s.querySelector(".pf-fig").hidden = false; }
// ---- 1. pick instructions; the copies' data differ
if ($("pf-lanes")) {
  const OPS = [   // tiles per instruction: null = no pin write, "d" = this copy's next data bit, 0/1 = a fixed level. Same length for both copies.
    { say: "Send a data bit", tiles: ["d"], col: "#FFAA55" },
    { say: "Set the pin low", tiles: [0], col: "#FF7AC8" },
    { say: "Wait 3 ticks", tiles: [null, null, null], col: "#C9A0FF" },
    { say: "Count and jump", tiles: [null], col: "#FFE45C" }];
  const DATA = ["110100110101", "011010011100"], W = 24;
  let S;
  const start = () => { S = { lanes: [[], []], k: 0, n: 0, broke: false }; };
  const bit = c => +DATA[c][S.k % DATA[c].length];
  function run(op) {
    for (const c of [0, 1]) for (const t of op.tiles) S.lanes[c].push({ w: t === "d" ? bit(c) : t, col: op.col });
    if (op.tiles.includes("d")) S.k++;
    S.n++;
  }
  function cheat() {       // the jump tests the bit: copy A holds a 1 and takes one more step, as in the faulty sender
    S.lanes[0].push({ w: null, col: "#FF8095" }, { w: null, col: "#FF8095" }, { w: 1, col: "#FFAA55" });
    S.lanes[1].push({ w: null, col: "#FF8095" }, { w: 0, col: "#FFAA55" });
    S.n++; S.broke = true;
  }
  function firstBad() {
    const [a, b] = S.lanes, n = Math.max(a.length, b.length), w = (l, i) => !!l[i] && l[i].w !== null;
    for (let i = 0; i < n; i++) if (w(a, i) !== w(b, i)) return i;
    return -1;
  }
  function draw() {
    const [a, b] = S.lanes, n = Math.max(a.length, b.length), off = Math.max(0, n - W), w = (l, i) => !!l[i] && l[i].w !== null, bad = firstBad();
    const lane = (nm, l) => `<div class="pf-lane" role="img" aria-label="${nm}"><span>${nm}</span>` + Array.from({ length: W }, (_, i) => { const t = l[i + off]; return t ? `<i style="background:${t.col}${t.w === null ? ";opacity:.55" : ""}">${t.w === null ? "" : t.w}</i>` : "<i></i>"; }).join("") + "</div>";
    const cmp = `<div class="pf-lane pf-cmp"><span>Same?</span>` + Array.from({ length: W }, (_, i) => { const j = i + off; return `<i style="${j < Math.max(a.length, b.length) ? `background:${w(a, j) === w(b, j) ? "#7FD99A" : "#FF7AC8"}` : ""}"></i>`; }).join("") + "</div>";
    $("pf-lanes").innerHTML = lane("Copy A", a) + lane("Copy B", b) + cmp;
    $("pf-big").textContent = bad >= 0 ? `Out of step at tick ${bad}` : n ? `In step for ${n} tick${n === 1 ? "" : "s"}` : "Nothing run yet";
    $("pf-big").className = "pf-big" + (bad >= 0 ? " pf-no" : "");
    $("pf-say").textContent = bad >= 0 ? "Copy A had a 1, so it took one more step. Its next pin change comes a tick later, and so does everything after it."
      : S.n >= 12 ? `${S.n} instructions, and still no luck. The bits differ, but the ticks never do. Want to cheat?`
      : S.n ? "The copies can set different levels. They set them on the same tick." : "The two copies hold different data. Try to make one of them late.";
    for (const x of $("pf-ops").children) x.disabled = S.broke;
    $("pf-cheat").disabled = S.broke;
  }
  $("pf-ops").innerHTML = OPS.map((o, i) => `<button type="button" data-i="${i}" style="background:${o.col}">${o.say}</button>`).join("");
  $("pf-ops").addEventListener("click", e => { const x = e.target.closest("button"); if (x) { run(OPS[+x.dataset.i]); draw(); } });
  $("pf-cheat").addEventListener("click", () => { cheat(); draw(); $("pf-reset").focus(); });
  $("pf-reset").addEventListener("click", () => { start(); draw(); });
  start(); run(OPS[1]); run(OPS[2]); run(OPS[0]); run(OPS[3]); draw();
}
// ---- 2. four clocks in step prove the fifth (RESULTS-2026-12-18.md: base case 4 clocks, induction at k = 4; k = 1 is not inductive)
if ($("pf-clocks")) {
  const N = 10; let n = 4, one = false, timer = null;
  const stop = () => { clearInterval(timer); timer = null; };
  function draw() {
    const top = Math.max(N, n + 1), from = top - N + 1;
    $("pf-clocks").innerHTML = Array.from({ length: N }, (_, i) => {
      const c = from + i;
      if (one) return `<div class="${i === 0 ? "st win" : i === 1 ? "no" : ""}">${i + 1}${i === 0 ? "<span>✓</span>" : i === 1 ? "<span>×</span>" : ""}</div>`;
      return `<div class="${c <= 4 ? "st" : c <= n ? "ok" : ""}${c > n - 4 && c <= n ? " win" : ""}">${c}${c <= n ? "<span>✓</span>" : ""}</div>`;
    }).join("");
    $("pf-big2").textContent = one ? "One clock isn’t enough" : n === 4 ? "Clocks 1 to 4 checked" : `In step up to clock ${n}`;
    $("pf-big2").className = "pf-big" + (one ? " pf-no" : "");
    $("pf-say2").textContent = one ? "The solver found a starting point where this clock matches and the next one doesn’t. The chain breaks, so one clock proves nothing about the rest."
      : n === 4 ? "The solver tried every case for the first four clocks and found no mismatch. Can clock 5 go wrong?"
      : n < 12 ? `Clocks ${n - 4} to ${n - 1} were in step, so clock ${n} has to be. Move the yellow window along one and ask again.`
      : "It’s the same step every time, so nothing ever stops it. That is how four clocks cover every clock.";
    $("pf-go").textContent = timer ? "Stop" : "Keep going";
  }
  $("pf-next").addEventListener("click", () => { stop(); if (one) { one = false; n = 4; } else n++; draw(); });
  $("pf-one").addEventListener("click", () => { stop(); one = true; draw(); });
  $("pf-go").addEventListener("click", () => {
    if (timer) { stop(); return draw(); }
    one = false;
    if (calm.matches) { n += 20; return draw(); }
    const end = n + 60; timer = setInterval(() => { n++; if (n >= end) stop(); draw(); }, 140); draw();
  });
  draw();
}
})();
