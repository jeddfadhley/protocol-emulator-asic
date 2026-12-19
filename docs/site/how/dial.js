// The dial figure of the write-up: the five lines of the blind TURNSTILE program, one at a time, as the model ran them.
(function () {
"use strict";
const root = document.getElementById("pf-dial");
if (!root) return;
const DATA = {"byte":"7","lines":["out x, 1","in isr, 1","skip !xodd","in isr, 2","mov pins, isr"],"bits":[[1,3,3,9,9,6,6],[1,6,6,3,3,12,12],[1,12,12,6,6,9,9],[0,9,9,12,12,12,12],[1,12,12,6,6,9,9],[1,9,9,12,12,3,3],[0,3,3,9,9,9,9],[0,9,9,12,12,12,12]]};
const $ = id => document.getElementById(id), N = DATA.bits.length;
const POS = [3, 2, 0, 1];     // the dial, clockwise from the top: wires B,A = 11, 10, 00, 01. Drawn like the Why page’s dial in play.js.
const SHORT = ["take the next bit", "one step back", "a 0? skip the next line", "two more: forward", "write both wires"];
const SAY = [
  b => `Take the next bit of the message. It’s a <b>${b}</b>.`,
  () => "Rotate the pattern right by one place. That’s one step back.",
  b => b ? "Is the bit a 0? No, so don’t skip the next line." : "Is the bit a 0? Yes, so skip the next line.",
  b => b ? "Rotate two more places. Three in all is one step forward." : "Skipped. It does nothing, but it still takes its tick.",
  b => `Copy the last two bits to the wires. The dial turns <b>${b ? "forward" : "back"}</b>.`];
let i = 0, k = 0;
const bits = v => v.toString(2).padStart(4, "0").repeat(2);
function dial(w, f) {
  const at = POS.indexOf(w), P = [[115, 4], [226, 115], [115, 226], [4, 115]], C = ["#FFAA55", "#C9A0FF"];
  let s = '<path d="M150 40H260V260H40V40Z" fill="none" stroke="#3A3150" stroke-width="10"/>';
  P.forEach(([x, y], n) => {
    const on = n === at; s += `<rect x="${x}" y="${y}" width="70" height="70" fill="${on ? "#FF7AC8" : "#3A3150"}"/>`;
    [0, 1].forEach(a => { const h = POS[n] >> a & 1 ? 34 : 8, bx = x + 13 + a * 24;
      s += `<rect x="${bx}" y="${y + 44 - h}" width="20" height="${h}" fill="${on ? "#1A0A12" : C[a]}"/><text x="${bx + 10}" y="${y + 62}" text-anchor="middle" font-size="15" font-family="Chronium Pixel,monospace" fill="${on ? "#1A0A12" : C[a]}">${"AB"[a]}</text>`; });
  });
  if (f != null) s += `<g transform="translate(150 150) scale(${f ? 11 : -11} 11) translate(-4.5 -3.5)" fill="${C[f ? 0 : 1]}"><path d="M0 2H5V0H6V1H7V2H8V3H9V4H8V5H7V6H6V7H5V5H0Z"/></g>`;
  return `<svg viewBox="0 0 300 300" role="img" aria-label="The dial: wire A is ${w & 1}, wire B is ${w >> 1}" shape-rendering="crispEdges">${s}</svg>`;
}
function draw() {
  const b = DATA.bits[i], bit = b[0], reg = b[1 + k], done = k === 5, wires = (done ? b[6] : b[1]) & 3;
  $("pf-dbits").innerHTML = DATA.bits.map((d, n) => `<button type="button" data-n="${n}" aria-pressed="${n === i}" class="${n === i ? "" : "pf-alt"}">${d[0]}</button>`).join("");
  $("pf-dlines").innerHTML = DATA.lines.map((t, n) => `<div class="pf-dl${n === k - 1 ? " on" : ""}${!bit && n === 3 && k > 3 ? " off" : ""}"><span>${n + 1}</span><code>${t}</code><em>${SHORT[n]}</em></div>`).join("");
  $("pf-dreg").innerHTML = [...bits(reg)].map((v, n) => `<i class="${["", "pf-wb", "pf-wa"][Math.max(0, n - 5)]}">${v}${n > 5 ? `<small>${"BA"[n - 6]}</small>` : ""}</i>`).join("");
  $("pf-dreg").setAttribute("aria-label", `The pattern is ${bits(reg)}`);
  $("pf-dsvg").innerHTML = dial(wires, done ? bit : null);
  $("pf-dt").textContent = done ? `${bit}: ${bit ? "forward" : "back"}, 5 ticks` : `Tick ${k} of 5`;
  $("pf-dt").className = "pf-big" + (done ? "" : " pf-ask");
  $("pf-dsay").innerHTML = k ? SAY[k - 1](bit) : "Press Next line to run the program one line at a time.";
  $("pf-dnext").textContent = !done ? "Next line" : i < N - 1 ? "Next bit" : "Start again";
}
$("pf-dnext").addEventListener("click", () => { if (k < 5) k++; else { i = (i + 1) % N; k = 0; } draw(); });
$("pf-dall").addEventListener("click", () => { if (k === 5) i = (i + 1) % N; k = 5; draw(); });
$("pf-dbits").addEventListener("click", e => { const x = e.target.closest("button"); if (x) { i = +x.dataset.n; k = 0; draw(); $("pf-dbits").children[i].focus(); } });
draw();
})();
