// Results figure (results.py). The sweep and the way the scope follows the scroll are the first release's (d404f73b),
// restored at the owner's request (10 Dec, review round 4): do not throttle or re-time them.
// The scope shows one decoder: its name, the judged run, its pins and what sigrok's decoder
// printed. By default the scope follows the scroll. Tapping a square or choosing a decoder locks that trace.
// Hover temporarily previews another trace. Each change redraws the trace
// behind one scanline sweep (a CSS animation, restarted). The fully lit fallback figure answers the same way.
// ?traces=family colours by the decoder's first sigrok tag instead of the pink-to-cyan run across the squares.
(function () {
  const family = new URLSearchParams(location.search).get("traces") === "family";
  document.querySelectorAll(".sigs").forEach(fig => {
    fig.classList.toggle("fam", family);
    const grid = fig.querySelector(".sg-grid"), out = fig.querySelector(".sg-scope");
    if (!grid || !out) return;
    const live = !!fig.closest(".sc-stage");
    const [name, facts, said] = [".sg-name", ".sg-t", ".sg-s"].map(q => out.querySelector(q)), use = out.querySelector("use");
    const sweep = out.querySelector(".sg-sweep");
    const idle = [name.textContent, facts.textContent, said.textContent, use.getAttribute("href")];
    const cells = [...grid.children];
    // A native picker works with touch, typing and arrow keys in a single tab stop.
    const picker = document.createElement("select");
    picker.setAttribute("aria-label", "Choose a decoder trace");
    picker.add(new Option(live ? "Follow scroll" : "Choose a decoder", ""));
    const byName = new Map(cells.map(cell => [cell.dataset.n, cell]));
    for (const key of [...byName.keys()].sort()) picker.add(new Option(key, key));
    out.querySelector(".sg-how").replaceWith(picker);
    fig.querySelector(".sg-hint").hidden = false;
    for (const cell of cells) cell.removeAttribute("tabindex");
    const readout = document.createElement("span");
    readout.className = "sg-readout";
    readout.setAttribute("role", "status");
    fig.append(readout);
    let shown = null;
    function show(cell) {
      if (cell === shown) return;
      if (shown) shown.classList.remove("sel");
      shown = cell;
      if (cell) cell.classList.add("sel");
      name.textContent = cell ? cell.dataset.n : idle[0];
      facts.textContent = cell ? cell.dataset.t : idle[1];
      said.textContent = cell ? cell.dataset.s : idle[2];
      use.setAttribute("href", cell ? (cell.dataset.w ? "#w-" + cell.dataset.w : "") : idle[3]);
      // the square's own inline colour (--g, or --f with ?traces=family): no style recalculation while scrolling
      const colour = cell && cell.dataset.w ? cell.style.getPropertyValue(family ? "--f" : "--g").trim() : "";
      if (colour) out.style.setProperty("--c", colour); else out.style.removeProperty("--c");
      // restart the sweep without forcing a layout: rewind its running animation, or start it the first time
      const anims = sweep ? sweep.getAnimations() : [];
      if (out.classList.contains("run") && anims.length) anims.forEach(x => { x.currentTime = 0; x.play(); });
      else { out.classList.remove("run"); void out.offsetWidth; out.classList.add("run"); }
    }
    const latest = () => { for (let i = cells.length - 1; i >= 0; i--) if (cells[i].classList.contains("on")) return cells[i]; return null; };
    let last = null;
    function choose(cell) {
      picker.value = cell ? cell.dataset.n : "";
      show(cell || last);
      readout.textContent = [name, facts, said].map(el => el.textContent).join(". ");
    }
    picker.addEventListener("change", () => choose(byName.get(picker.value)));
    grid.addEventListener("pointerover", e => {
      const cell = e.target.closest("li");
      if (cell && e.pointerType === "mouse") show(cell);
    });
    grid.addEventListener("pointerleave", () => show(byName.get(picker.value) || last));
    grid.addEventListener("click", e => {
      const cell = e.target.closest("li");
      if (cell) choose(cell);
    });
    fig.querySelectorAll(".sg-built a[data-pick]").forEach(a => a.addEventListener("click", e => {
      const cell = byName.get(a.dataset.pick);
      if (!cell) return;
      e.preventDefault();
      choose(cell);
    }));
    if (live) {
      // the stage: scrolly.js gives each square the class "on" as it passes; the scope follows the last one
      let queued = false;
      new MutationObserver(() => {
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => { queued = false; const now = latest(); if (now !== last) { last = now; if (!picker.value) show(now); } });
      }).observe(grid, { attributes: true, attributeFilter: ["class"], subtree: true });
      // Squares already lit when this script starts (a reload or Back with the page scrolled into the stage) cause no
      // mutation: show the latest one now, and again when the page comes back from the back-forward cache.
      const restore = () => { const now = latest(); last = now; show(byName.get(picker.value) || last); };
      restore();
      addEventListener("pageshow", restore);
    }
  });
})();
