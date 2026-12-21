// In-page figures of the submission summary and the write-up (sumfigs.py). Point to, focus or tap an item: the readout
// shows its detail. On touch, a link item's first tap shows the detail and the second opens its record. Without this
// script every item still shows its result and links its record.
(function () {
  document.querySelectorAll("[data-fx]").forEach(fig => {
    const out = fig.querySelector(".fx-out"), hint = fig.querySelector(".fx-hint");
    if (!out) return;
    // The readout keeps its place from the start (no jump on the first hover): the hint sits inside it until then.
    if (out.hidden && hint) { out.innerHTML = '<p class="fx-hint0">' + hint.textContent + "</p>"; out.hidden = false; hint.remove(); }
    else if (hint) hint.hidden = false;
    let touch = false, sel = null;
    // Round 5: 68 tiles are taller than a screen, so the details open beside the picked tile (owner, 21 Dec).
    const pop = !!fig.querySelector(".r5-groups");
    const hide = () => { if (pop) { out.hidden = true; if (sel) sel.classList.remove("sel"); sel = null; } };
    const place = item => {
      const f = fig.getBoundingClientRect(), t = item.getBoundingClientRect();
      out.classList.toggle("fx-mouse", !touch);   // a mouse passes through the box, and a click on the tile opens the program
      out.style.left = Math.max(0, Math.min(t.left - f.left, f.width - out.offsetWidth)) + "px";
      const below = t.bottom + 8 + out.offsetHeight <= innerHeight || t.top - 8 - out.offsetHeight < 60;
      out.style.top = (below ? t.bottom - f.top + 8 : t.top - f.top - 8 - out.offsetHeight) + "px";
    };
    if (pop) {
      const h = document.createElement("p");
      h.className = "fx-hint"; h.textContent = out.textContent;
      fig.querySelector(".r5-groups").before(h);
      out.classList.add("fx-pop"); out.hidden = true;
      fig.addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
      document.addEventListener("pointerdown", e => { if (!e.target.closest(".fx-r5 .fx-i, .fx-r5 .fx-out")) hide(); });
      fig.querySelector(".r5-groups").addEventListener("pointerleave", e => { if (e.pointerType === "mouse") hide(); });
      addEventListener("resize", hide);
    }
    const show = item => {
      if (sel) sel.classList.remove("sel");
      sel = item;
      item.classList.add("sel");
      out.innerHTML = item.dataset.d;
      out.hidden = false;
      if (pop) place(item);
      // Block diagram: light the wires that join this block.
      if (item.dataset.k) fig.querySelectorAll(".bd-w").forEach(w => w.classList.toggle("on", w.dataset.k.split(" ").includes(item.dataset.k)));
    };
    fig.querySelectorAll(".fx-i").forEach(item => {
      item.addEventListener("pointerdown", e => { touch = e.pointerType !== "mouse"; });
      item.addEventListener("keydown", () => { touch = false; });   // a key press after a tap is not a tap
      item.addEventListener("pointerenter", e => { if (e.pointerType === "mouse") show(item); });
      item.addEventListener("focus", () => show(item));
      item.addEventListener("click", e => {
        if (e.target.closest("a") && e.target.closest("a") !== item) return;   // a link inside the item works as a link
        if (item.tagName === "A" && (!touch || item === sel && item.dataset.armed)) return;
        if (item.tagName === "A") { e.preventDefault(); item.dataset.armed = "1"; }
        show(item);
      });
      item.addEventListener("blur", () => { delete item.dataset.armed; });
    });
  });
})();
