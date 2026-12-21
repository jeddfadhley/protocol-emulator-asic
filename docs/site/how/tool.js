// The tool figure (DATA: make_tool.py runs the real timing tool) and the pin that dipped (docs/verification.md, section 3).
(function () {
"use strict";
const DATA = [{"name":"The faulty transmitter","lines":[[8,"pull"],[9,"set pins, 0 [5]"],[10,"bitloop:"],[11,"out y, 1"],[12,"jmp !y, zero"],[13,"set pins, 1 [4]"],[14,"jmp next"],[15,"zero:"],[16,"set pins, 0 [4]"],[17,"next:"],[18,"jmp x--, bitloop"],[19,"set pins, 1 [5]"],[20,"set x, 7"]],"blame":12},{"name":"Your fix: 5 to 4","lines":[[8,"pull"],[9,"set pins, 0 [5]"],[10,"bitloop:"],[11,"out y, 1"],[12,"jmp !y, zero"],[13,"set pins, 1 [3]"],[14,"jmp next"],[15,"zero:"],[16,"set pins, 0 [4]"],[17,"next:"],[18,"jmp x--, bitloop"],[19,"set pins, 1 [5]"],[20,"set x, 7"]],"blame":0},{"name":"Add one more line","lines":[[8,"pull"],[9,"set pins, 0 [5]"],[10,"bitloop:"],[11,"out y, 1"],[12,"jmp !y, zero"],[13,"mov x, x"],[14,"set pins, 1 [3]"],[15,"jmp next"],[16,"zero:"],[17,"set pins, 0 [4]"],[18,"next:"],[19,"jmp x--, bitloop"],[20,"set pins, 1 [5]"],[21,"set x, 7"]],"blame":12},{"name":"Chronium’s transmitter","lines":[[8,"pull"],[9,"set pins, 0 [7]"],[10,"bitloop:"],[11,"out pins, 1"],[12,"jmp x--, bitloop [6]"],[13,"set pins, 1 [5]"],[14,"set x, 7"]],"blame":0}];
const $ = id => document.getElementById(id), esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
// ---- 1. which line lets the data move the timing?
if ($("pf-code")) {
  const WHY = [
    b => `Line ${b} asks whether the bit is a 0. A 0 then takes 8 ticks and a 1 takes 9, so the data can move the next edge.`,
    () => "It still asks about the bit, but now both paths take 8 ticks. The data can’t move an edge.",
    b => `Line ${b} again. One more line on one path, and a 1 takes 9 ticks while a 0 takes 8.`,
    () => "No line asks about the data. The only jump counts the bits."];
  let p = 0, pick = 0, shown = false;
  function draw() {
    const d = DATA[p];
    [...$("pf-progs").children].forEach((b, i) => { b.className = i === p ? "pf-btn" : "pf-btn pf-alt"; b.setAttribute("aria-pressed", i === p); });
    $("pf-code").innerHTML = d.lines.map(([n, c]) => {
      const label = c.endsWith(":"), hit = shown && n === d.blame;
      return `<button type="button" data-n="${n}"${label ? " disabled" : ""} class="pf-ln${label ? " pf-lab" : ""}${n === pick ? " pf-pick" : ""}${hit ? " pf-hit" : ""}"><span>${n}</span><code>${esc(c)}</code></button>`;
    }).join("");
    $("pf-tv").textContent = shown ? (d.blame ? `Flagged: line ${d.blame}` : "Not flagged") : "Which line?";
    $("pf-tv").className = "pf-big" + (shown ? (d.blame ? " pf-no" : "") : " pf-ask");
    const right = shown && pick ? (d.blame ? (pick === d.blame ? "You found it. " : "Not that one. ") : "Trick question. ") : "";
    $("pf-ts").textContent = shown ? right + WHY[p](d.blame) : pick ? `You picked line ${pick}. Now ask the tool.` : "Click the line you’d blame. There might not be one.";
  }
  $("pf-progs").innerHTML = DATA.map((d, i) => `<button type="button" data-i="${i}">${d.name}</button>`).join("");
  $("pf-progs").addEventListener("click", e => { const b = e.target.closest("button"); if (b) { p = +b.dataset.i; pick = 0; shown = false; draw(); } });
  $("pf-code").addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b || b.disabled) return;
    pick = +b.dataset.n; shown = false; draw(); $("pf-code").querySelector(`[data-n="${pick}"]`).focus();
  });
  $("pf-asktool").addEventListener("click", () => { shown = true; draw(); });
  draw();
}
// ---- 2. two things happen at a reset; which comes first?
if ($("pf-dip")) {
  const CASE = {
    same: { off: 10, data: 10, big: "Pin stays high", say: "In the design, both happen at the same instant. The pull-up holds the pin high, and the test passes." },
    late: { off: 13, data: 10, big: "The pin dips", say: "In the layout, the 0 can get there first. The chip is still driving, so it drives the pin low until it lets go." },
    fix: { off: 13, data: 16, big: "Pin stays high", say: "The fix keeps the old data until the chip has let go. By the time it changes, it can’t reach the pin." } };
  const W = 620, X = t => 170 + t * 22, END = 20;
  const wave = (y, name, at, col) => `<text x="0" y="${y + 24}" fill="#E9E7EC" font-size="17">${name}</text><path d="M${X(0)} ${y}H${X(at)}V${y + 34}H${X(END)}" fill="none" stroke="${col}" stroke-width="4"/>`;
  function show(k) {
    const c = CASE[k], dip = c.data < c.off, y = 150;
    const pin = dip ? `M${X(0)} ${y}H${X(c.data)}V${y + 34}H${X(c.off)}V${y}H${X(END)}` : `M${X(0)} ${y}H${X(END)}`;
    $("pf-dip").innerHTML = `<svg viewBox="0 0 ${W} 200" role="img" aria-label="${c.big}. ${c.say}">`
      + wave(14, "Driving?", c.off, "#C9A0FF") + wave(82, "Data", c.data, "#FFAA55")
      + `<text x="0" y="${y + 24}" fill="#E9E7EC" font-size="17">The pin</text>`
      + (dip ? `<rect x="${X(c.data)}" y="${y - 2}" width="${X(c.off) - X(c.data)}" height="38" fill="#FF8095" fill-opacity=".34"/>` : "")
      + `<path d="${pin}" fill="none" stroke="#E9E7EC" stroke-width="4"/>`
      + `<path d="M${X(10)} 4V196" stroke="#B4AFBB" stroke-dasharray="4 5"/></svg>`;
    $("pf-dv").textContent = c.big; $("pf-dv").className = "pf-big" + (dip ? " pf-no" : "");
    $("pf-ds").textContent = c.say;
    for (const b of $("pf-cases").children) { b.className = b.dataset.k === k ? "pf-btn" : "pf-btn pf-alt"; b.setAttribute("aria-pressed", b.dataset.k === k); }
  }
  $("pf-cases").addEventListener("click", e => { const b = e.target.closest("button"); if (b) show(b.dataset.k); });
  show("same");
}
})();
