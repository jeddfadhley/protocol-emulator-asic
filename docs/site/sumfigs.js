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
    const show = item => {
      if (sel) sel.classList.remove("sel");
      sel = item;
      item.classList.add("sel");
      out.innerHTML = item.dataset.d;
      out.hidden = false;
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
