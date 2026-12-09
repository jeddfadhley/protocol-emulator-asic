// Easter egg: the pixel close button on a decorated window (vapor.css .w95) cannot close it; it says so in an
// old-style error dialog. Mouse only (the chrome is decoration and hidden from assistive tech); the dialog itself
// takes focus, closes on OK, Escape or Enter, and returns focus.
(() => {
  const ICON = '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="#000" d="M5 1h6v1h2v1h1v2h1v6h-1v2h-1v1h-2v1H5v-1H3v-1H2v-2H1V5h1V3h1V2h2z"/>' +
    '<path fill="#E0203C" d="M5 2h6v1h2v2h1v6h-1v2h-2v1H5v-1H3v-2H2V5h1V3h2z"/>' +
    '<path fill="#fff" d="M5 5h2v1h2V5h2v2h-1v2h1v2H9v-1H7v1H5V9h1V7H5z"/></svg>';
  const MSGS = ['This window is part of the page and cannot be closed.',
                'Close failed: window is load-bearing decoration.',
                'Cannot close window. Chronium is still keeping time.'];
  let n = 0;
  function show(from) {
    if (document.querySelector('.w95-dlg')) return;
    const d = document.createElement('div');
    d.className = 'w95-dlg';
    d.setAttribute('role', 'alertdialog');
    d.setAttribute('aria-labelledby', 'w95-t');
    d.setAttribute('aria-describedby', 'w95-m');
    d.innerHTML = '<div class="bar" id="w95-t">Error</div><div class="msg">' + ICON + '<p id="w95-m"></p></div>' +
      '<div class="ok"><button type="button">OK</button></div>';
    d.querySelector('p').textContent = MSGS[n++ % MSGS.length];
    const back = document.activeElement;
    const close = () => { d.remove(); removeEventListener('keydown', key); if (back && back.focus) back.focus(); };
    const key = e => { if (e.key === 'Escape' || e.key === 'Enter') { e.preventDefault(); close(); } };
    d.querySelector('button').onclick = close;
    addEventListener('keydown', key);
    document.body.append(d);
    d.querySelector('button').focus();
  }
  for (const w of document.querySelectorAll('.w95')) {
    const x = document.createElement('span');
    x.className = 'w95-x';
    x.setAttribute('aria-hidden', 'true');
    x.title = 'Close';
    x.onclick = e => { e.preventDefault(); e.stopPropagation(); show(w); };
    w.append(x);
  }
})();
