// Art page lightbox (art.py, art.css). Each picture link opens its 1600 px copy in an in-page viewer.
// Keys: Esc closes, Left/Right move. Touch: swipe to move, tap the backdrop to close. Without JS the links open the image.
(() => {
  const box = document.getElementById("lb");
  if (!box) return;
  const links = [...document.querySelectorAll("a[data-art]")];
  const img = box.querySelector("img"), cap = box.querySelector("figcaption"), n = box.querySelector(".lb-n");
  let at = -1, back = null;
  const show = (i) => {
    at = (i + links.length) % links.length;
    const a = links[at], fig = a.closest("figure");
    img.src = a.getAttribute("href");
    img.alt = a.querySelector("img").alt;
    cap.textContent = fig.querySelector("figcaption")?.textContent || "";
    n.textContent = `${at + 1} / ${links.length}`;
    const next = links[(at + 1) % links.length];   // warm the next one
    new Image().src = next.getAttribute("href");
  };
  const open = (i) => {
    back = document.activeElement;
    box.hidden = false;
    document.body.classList.add("lb-open");
    show(i);
    box.querySelector(".lb-x").focus();
  };
  const close = () => {
    box.hidden = true;
    document.body.classList.remove("lb-open");
    img.removeAttribute("src");
    if (back) back.focus();
  };
  links.forEach((a, i) => a.addEventListener("click", (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;   // let new-tab clicks through
    e.preventDefault();
    open(i);
  }));
  box.querySelector(".lb-x").addEventListener("click", close);
  box.querySelector(".lb-prev").addEventListener("click", () => show(at - 1));
  box.querySelector(".lb-next").addEventListener("click", () => show(at + 1));
  box.addEventListener("click", (e) => { if (e.target === box || e.target.tagName === "FIGURE") close(); });
  document.addEventListener("keydown", (e) => {
    if (box.hidden) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft") show(at - 1);
    else if (e.key === "ArrowRight") show(at + 1);
    else if (e.key === "Tab") {   // keep focus inside the viewer
      const btns = [...box.querySelectorAll("button")];
      const i = btns.indexOf(document.activeElement);
      e.preventDefault();
      btns[(i + (e.shiftKey ? -1 : 1) + btns.length) % btns.length].focus();
    }
  });
  let x0 = null, y0 = 0;
  box.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
  box.addEventListener("touchend", (e) => {
    if (x0 === null) return;
    const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) show(at + (dx < 0 ? 1 : -1));
  }, { passive: true });
})();
