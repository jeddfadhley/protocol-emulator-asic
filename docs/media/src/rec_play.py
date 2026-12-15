import sys, time
import cdp

OUT = sys.argv[1]
WHICH = sys.argv[2:] or ["vga", "uart", "judges"]
BASE = "http://localhost:8765/"
STYLE = """const s=document.createElement('style');
s.textContent='.hl-cap{outline:3px solid #B4315C !important; outline-offset:3px}';
document.head.appendChild(s);"""


def hl(b, sel):
    b.js(f"""document.querySelectorAll('.hl-cap').forEach(e=>e.classList.remove('hl-cap'));
      {{const e=document.querySelector({sel!r}); if(e) e.classList.add('hl-cap');}}""")


def type_into(b, r, sel, text, per=0.12):
    hl(b, sel)
    b.js(f"(()=>{{const e=document.querySelector({sel!r}); e.focus(); e.select();}})()")
    r.hold(0.4)
    b.call("Input.dispatchKeyEvent", type="keyDown", key="Backspace", code="Backspace",
           windowsVirtualKeyCode=8)
    b.call("Input.dispatchKeyEvent", type="keyUp", key="Backspace", code="Backspace",
           windowsVirtualKeyCode=8)
    for ch in text:
        b.call("Input.insertText", text=ch)
        r.hold(per)
    r.hold(0.4)


def press_run(b, r):
    hl(b, "#run")
    r.hold(0.5)
    b.js("document.getElementById('run').click()")
    r.hold(0.3)
    r.until("document.getElementById('progress').hidden", timeout=30, extra=0.3)
    hl(b, "none")


def scroll_to(b, sel, pad=16):
    b.js(f"window.scrollTo(0, document.querySelector({sel!r}).getBoundingClientRect().top + scrollY - {pad})")
    time.sleep(0.3)


if "vga" in WHICH:
    b = cdp.Browser()
    b.goto(BASE + "playground/index.html#vga", 2.0)
    b.js(STYLE)
    scroll_to(b, "#inputs")
    b.call("Emulation.setCPUThrottlingRate", rate=6)
    r = cdp.Recorder(b, OUT + "/pg_vga")
    r.hold(2.0)
    type_into(b, r, "#in-line1", "TT")
    type_into(b, r, "#in-line2", "HI")
    press_run(b, r)
    r.hold(3.0)
    type_into(b, r, "#in-emu", "no")
    press_run(b, r)
    r.hold(2.5)
    type_into(b, r, "#in-line1", "PEMU")
    type_into(b, r, "#in-line2", "HELLO")
    type_into(b, r, "#in-emu", "yes")
    press_run(b, r)
    r.hold(3.0)
    r.encode(OUT + "/playground-vga.mp4", OUT + "/playground-vga.gif")
    b.close()

if "uart" in WHICH:
    b = cdp.Browser()
    b.goto(BASE + "playground/index.html#uart", 2.0)
    b.js(STYLE)
    scroll_to(b, "#inputs")
    b.call("Emulation.setCPUThrottlingRate", rate=6)
    r = cdp.Recorder(b, OUT + "/pg_uart")
    r.hold(2.0)
    type_into(b, r, "#in-text", "Hello, judges!", per=0.1)
    press_run(b, r)
    r.hold(2.0)
    hl(b, "#out")
    r.hold(2.5)
    hl(b, "none")
    # zoom the waveform in a few steps so single bits are visible
    for _ in range(3):
        b.js("document.getElementById('zin').click()")
        r.hold(0.6)
    r.hold(1.5)
    b.js("document.getElementById('zfit').click()")
    r.hold(2.0)
    r.encode(OUT + "/playground-uart.mp4", OUT + "/playground-uart.gif")
    b.close()

if "judges" in WHICH:
    b = cdp.Browser()
    b.goto(BASE + "judges.html", 3.0)
    r = cdp.Recorder(b, OUT + "/judges")
    H = b.js("document.documentElement.scrollHeight - innerHeight")
    fps, dur, hold = 24, 30.0, 2.0
    n = int(dur * fps)
    def add(t):
        r.grab(); r.frames[-1] = (t, r.frames[-1][1])
    add(0.0)
    for i in range(n + 1):
        f = i / n
        e = f * f * (3 - 2 * f)  # ease in and out
        b.js(f"window.scrollTo(0, {e * H:.1f})")
        time.sleep(0.03)
        add(hold + i / fps)
    add(hold + dur + hold)
    r.encode(OUT + "/judges-scroll.mp4", OUT + "/judges-scroll.gif", fps=24, gif_w=800, gif_fps=8)
    b.close()
