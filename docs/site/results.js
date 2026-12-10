// Results figure (results.py). The scope shows one decoder: its name, the judged run, its pins and what sigrok's decoder
// printed. In the scroll stage it follows the square that passed last, one full sweep at a time. Hovering, focusing or tapping a square shows that one
// at once (the latest wins; nothing queues), and leaving the squares returns to the scroll's. Each change redraws the trace
// behind one scanline sweep (a transform animation, restarted without reading layout). The fully lit fallback figure answers the same way.
// ?traces=family colours by the decoder's first sigrok tag instead of the pink-to-cyan run across the squares.
(function () {
  const family = new URLSearchParams(location.search).get("traces") === "family";
  document.querySelectorAll(".sigs").forEach(fig => {
    fig.classList.toggle("fam", family);
    const grid = fig.querySelector(".sg-grid"), out = fig.querySelector(".sg-scope");
    if (!grid || !out) return;
    const live = !!fig.closest(".sc-stage");
    const [name, facts, said] = [".sg-name", ".sg-t", ".sg-s"].map(q => out.querySelector(q)), use = out.querySelector("use");
    const idle = [name.textContent, facts.textContent, said.textContent, use.getAttribute("href")];
    const cells = [...grid.children];
    let shown = null, held = null, running = null;
    const sweep = out.querySelector(".sg-sweep"), still = matchMedia("(prefers-reduced-motion: reduce)"), SWEEP_MS = 600;
    function show(cell) {
      if (cell === shown) return;
      if (shown) shown.classList.remove("sel");
      shown = cell;
      if (cell) cell.classList.add("sel");
      name.textContent = cell ? cell.dataset.n : idle[0];
      facts.textContent = cell ? cell.dataset.t : idle[1];
      said.textContent = cell ? cell.dataset.s : idle[2];
      use.setAttribute("href", cell ? (cell.dataset.w ? "#w-" + cell.dataset.w : "") : idle[3]);
      // the square's colour is in its inline style (--g run colour, --f family colour): no computed-style read
      const colour = cell && cell.dataset.w ? cell.style.getPropertyValue(family ? "--f" : "--g") : "";
      if (colour) out.style.setProperty("--c", colour); else out.style.removeProperty("--c");
      // One sweep: a transform-only animation, restarted without reading layout.
      if (sweep && sweep.animate && !still.matches) {
        if (running) running.cancel();
        running = sweep.animate([{ transform: "translateX(-3px)" }, { transform: "translateX(100%)" }],
                                { duration: SWEEP_MS, easing: "linear", fill: "both" });
      }
    }
    const lit = cell => cell && (!live || !cell.classList.contains("pass") || cell.classList.contains("on"));
    const latest = () => { for (let i = cells.length - 1; i >= 0; i--) if (cells[i].classList.contains("on")) return cells[i]; return null; };
    let last = null;
    const pick = e => { const cell = e.target.closest("li"); if (lit(cell)) show(held = cell); };
    grid.addEventListener("pointerover", pick);
    grid.addEventListener("click", pick);
    grid.addEventListener("focusin", pick);
    // The typical microcontroller's protocols: each chip puts that protocol's decoder on the scope.
    fig.querySelectorAll(".sg-built a[data-pick]").forEach(a => a.addEventListener("click", e => {
      const cell = cells.find(c => c.dataset.w === a.dataset.pick);
      if (!cell) return;                       // no square: the link goes to the write-up's protocol table
      e.preventDefault();
      show(held = cell);
    }));
    const resume = () => { held = null; if (live) show(last); };
    grid.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") resume(); });
    grid.addEventListener("focusout", e => { if (!grid.contains(e.relatedTarget)) resume(); });
    if (live) {
      // the stage: scrolly.js gives each square the class "on" as it passes; the scope follows the last one
      // Each sweep (SWEEP_MS) finishes before the next decoder is drawn; squares lit meanwhile are skipped to
      // the latest one.
      const SWEEP = SWEEP_MS + 100;
      let queued = false, until = 0, timer = 0;
      const follow = () => {
        timer = 0;
        const now = latest();
        if (now === last) return;
        const wait = until - performance.now();
        if (wait > 0) { timer = setTimeout(follow, wait); return; }
        last = now; held = null; show(now); until = performance.now() + SWEEP;
      };
      new MutationObserver(() => {
        if (queued || timer) return;
        queued = true;
        requestAnimationFrame(() => { queued = false; follow(); });
      }).observe(grid, { attributes: true, attributeFilter: ["class"], subtree: true });
      follow();   // squares lit before this script ran (the final state shown before the scroll moment starts)
    }
  });
})();
