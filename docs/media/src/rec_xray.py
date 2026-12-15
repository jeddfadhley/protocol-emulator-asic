import sys, time
import cdp

OUT = sys.argv[1]
URL = "http://localhost:8765/xray-explorer/index.html"
DONE = "document.getElementById('statusline').textContent.startsWith('Done')"
HL = """(sel) => { document.querySelectorAll('.hl-cap').forEach(e => { e.classList.remove('hl-cap'); });
  const e = document.querySelector(sel); if (e) e.classList.add('hl-cap'); }"""
STYLE = """const s=document.createElement('style');
s.textContent='.hl-cap{outline:3px solid #B4315C !important; outline-offset:4px; transition:outline .2s}';
document.head.appendChild(s);"""


def prep(b):
    b.goto(URL, 0.3)
    for _ in range(100):
        if b.js(DONE):
            break
        time.sleep(0.1)
    b.js(STYLE)
    b.js("window.scrollTo(0, document.querySelector('.controls').getBoundingClientRect().top + scrollY - 24)")
    time.sleep(0.3)


def hl(b, sel):
    b.js(f"({HL})({sel!r})")


# 1. painting live
b = cdp.Browser()
prep(b)
b.call("Emulation.setCPUThrottlingRate", rate=8)
r = cdp.Recorder(b, OUT + "/xray_paint")
r.hold(1.5)
hl(b, "#run")
r.hold(0.6)
b.js("document.getElementById('run').click()")
hl(b, "none")
r.until(DONE, extra=0.2)
hl(b, ".stat")  # the cells-matching counter
r.hold(3.5)
hl(b, "none")
r.encode(OUT + "/xray-paint-live.mp4", OUT + "/xray-paint-live.gif")
b.close()

# 2. receivers and sliders
b = cdp.Browser()
prep(b)
b.call("Emulation.setCPUThrottlingRate", rate=3)
b.js("document.getElementById('showsamp').checked=true;document.getElementById('showsamp').dispatchEvent(new Event('change'))")
r = cdp.Recorder(b, OUT + "/xray_switch")
r.hold(1.5)
for dev in ["16x-3vote", "16x-1sample", "8x-1sample"]:
    sel = f'input[value="{dev}"]'
    hl(b, f'label:has({sel})')
    b.js(f"document.querySelector('{sel}').click()")
    r.until(DONE, extra=1.6)
# back to the 3-vote receiver, then sweep the sliders
b.js("document.querySelector('input[value=\"16x-3vote\"]').click()")
r.until(DONE, extra=0.5)
for sl, vals in [("tick", [8, 7, 6, 5, 4, 5, 6, 8, 10, 11, 12, 10, 8]),
                 ("err", [1.5, 0.5, -0.5, -1.5, -2.5, -3.5, -2.0, 0.0, 2.0, 3.5, 1.5])]:
    hl(b, f"#{sl}box")
    for v in vals:
        b.js(f"(()=>{{const e=document.getElementById('{sl}'); e.value={v}; e.dispatchEvent(new Event('input'));}})()")
        time.sleep(0.15)
        r.until(DONE, extra=0.25)
    r.hold(0.8)
hl(b, "none")
r.hold(1.5)
r.encode(OUT + "/xray-receivers-sliders.mp4", OUT + "/xray-receivers-sliders.gif")
b.close()
