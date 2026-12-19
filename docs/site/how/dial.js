// The dial figure of the write-up: the five lines of the blind TURNSTILE program, one at a time, as the model ran them.
(function () {
"use strict";
const root = document.getElementById("pf-dial");
if (!root) return;
const DATA = {"byte":"7","lines":["out x, 1","in isr, 1","skip !xodd","in isr, 2","mov pins, isr"],"bits":[[1,3,3,9,9,6,6],[1,6,6,3,3,12,12],[1,12,12,6,6,9,9],[0,9,9,12,12,12,12],[1,12,12,6,6,9,9],[1,9,9,12,12,3,3],[0,3,3,9,9,9,9],[0,9,9,12,12,12,12]]};
const $ = id => document.getElementById(id), N = DATA.bits.length;
const POS = [3, 2, 0, 1], XY = [[0, -1], [1, 0], [0, 1], [-1, 0]];     // the dial, clockwise: wires B,A = 11, 10, 00, 01
const SAY = [
  b => `Take the next bit of the message. It’s a <b>${b}</b>.`,
  () => "Rotate the pattern right by one place. That’s one step back.",
  b => b ? "Is the bit a 0? No, so don’t skip the next line." : "Is the bit a 0? Yes, so skip the next line.",
  b => b ? "Rotate two more places. Three in all is one step forward." : "Skipped. It does nothing, but it still takes its tick.",
  b => `Copy the last two bits to the wires. The dial turns <b>${b ? "forward" : "back"}</b>.`];
let i = 0, k = 0;
const bits = v => v.toString(2).padStart(4, "0").repeat(2);
function dial(w, col) {
  const at = POS.indexOf(w), c = 90, r = 56;
  return `<svg viewBox="0 0 180 180" role="img" aria-label="The dial points to wires ${w & 1} and ${w >> 1}">`
    + `<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="#3A3150" stroke-width="5"/>`
    + `<path d="M${c} ${c}L${c + XY[at][0] * (r - 20)} ${c + XY[at][1] * (r - 20)}" stroke="${col}" stroke-width="8"/>`
    + POS.map((p, n) => { const x = c + XY[n][0] * r, y = c + XY[n][1] * r, on = n === at;
      return `<rect x="${x - 20}" y="${y - 15}" width="40" height="30" fill="${on ? col : "#100D12"}" stroke="${on ? col : "#3A3150"}" stroke-width="2"/><text x="${x}" y="${y + 6}" text-anchor="middle" font-size="18" font-family="ui-monospace,Menlo,monospace" font-weight="700" fill="${on ? "#1A0A12" : "#B4AFBB"}">${p.toString(2).padStart(2, "0")}</text>`; }).join("") + "</svg>";
}
function draw() {
  const b = DATA.bits[i], bit = b[0], reg = b[1 + k], done = k === 5, wires = (done ? b[6] : b[1]) & 3, col = bit ? "#FFAA55" : "#C9A0FF";
  $("pf-dbits").innerHTML = DATA.bits.map((d, n) => `<button type="button" data-n="${n}" aria-pressed="${n === i}" class="${n === i ? "" : "pf-alt"}">${d[0]}</button>`).join("");
  $("pf-dlines").innerHTML = DATA.lines.map((t, n) => `<div class="pf-dl${n === k - 1 ? " on" : ""}${!bit && n === 3 && k > 3 ? " off" : ""}"><span>${n + 1}</span><code>${t}</code></div>`).join("");
  $("pf-dreg").innerHTML = [...bits(reg)].map((v, n) => `<i class="${n > 5 ? "w" : ""}">${v}</i>`).join("");
  $("pf-dreg").setAttribute("aria-label", `The pattern is ${bits(reg)}`);
  $("pf-dsvg").innerHTML = dial(wires, done ? col : "#B4AFBB");
  $("pf-dt").textContent = done ? `Bit ${bit}: ${bit ? "forward" : "back"}, 5 ticks` : `Tick ${k} of 5`;
  $("pf-dt").className = "pf-big" + (done ? "" : " pf-ask");
  $("pf-dsay").innerHTML = k ? SAY[k - 1](bit) : "Press Next line to run the program one line at a time.";
  $("pf-dnext").textContent = !done ? "Next line" : i < N - 1 ? "Next bit" : "Start again";
}
$("pf-dnext").addEventListener("click", () => { if (k < 5) k++; else { i = (i + 1) % N; k = 0; } draw(); });
$("pf-dall").addEventListener("click", () => { if (k === 5) i = (i + 1) % N; k = 5; draw(); });
$("pf-dbits").addEventListener("click", e => { const x = e.target.closest("button"); if (x) { i = +x.dataset.n; k = 0; draw(); $("pf-dbits").children[i].focus(); } });
draw();
})();
