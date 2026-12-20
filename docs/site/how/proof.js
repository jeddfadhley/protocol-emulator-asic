// The proof walkthrough (draft, 19 Dec): a small model of two copies in step.
(function () {
"use strict";
const $ = id => document.getElementById(id), calm = matchMedia("(prefers-reduced-motion: reduce)");
for (const s of document.querySelectorAll(".how.pf")) { const j = s.querySelector(".pf-js"); if (j) { j.hidden = true; s.querySelector(".pf-fig").hidden = false; } }   // the chip-and-host table has no script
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
    $("pf-say").textContent = bad >= 0 ? "Copy A had a 1, so it took one more step. It writes its pin a tick later than copy B, and everything after that is late too."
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
})();
