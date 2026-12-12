// Keep the native details menu usable without JS and in short viewports.
(() => {
  const menu = document.querySelector(".mast .menu");
  if (!menu) return;
  function dismiss(event) {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  }
  document.addEventListener("click", dismiss);
  document.addEventListener("focusin", dismiss);
  document.addEventListener("keydown", event => {
    if (menu.open && event.key === "Escape") {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  menu.querySelector("nav").addEventListener("click", () => { menu.open = false; });
})();
