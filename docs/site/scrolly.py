"""Scroll sections of the write-up page: a pinned stage that the scroll position drives (scrolly.js, scrolly.css).

Each section replaces one static figure of docs/writeup.md on the site. The figure itself stays in the page as the
fallback: it is what shows without JavaScript, under prefers-reduced-motion, in print (the PDF) and when the window
is too short to pin the stage. Every drawing is built here from recorded data:
  scrolly-uart.json   uart_tx.pasm on the reference model and the assembler's timing pass (scrolly_trace.py)
Each stage is drawn twice, 760 units wide and 380 wide for phones; CSS shows one. An element's data-k attribute lists
its keyframes against the section's progress f (0 to the number of steps): "o" opacity, "x"/"y" shift, "sy" vertical
scale, "w" windows where it is visible, "n" a number written as text.
"""
from html import escape

from components import DOCS, FIG, read_json

BG, INK, DIM, GUIDE, S1, S2 = FIG["bg"], FIG["ink"], FIG["dim"], FIG["guide"], FIG["s1"], FIG["s2"]
SCRIPT = '<script>document.documentElement.classList.add("sc-js")</script>'


def num(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def K(**props):
    """data-k attribute: K(o=[(0, 0), (1, 1)], x=[(1, 0), (2, 300)])."""
    return ' data-k="' + ";".join(p + " " + " ".join(f"{num(a)}:{num(b)}" for a, b in kf) for p, kf in props.items()) + '"'


def fade(a, b=None, out=None):
    """Opacity keyframes: in from a to b, optionally out again over out=(c, d)."""
    kf = [(a, 0), (a + 0.12 if b is None else b, 1)]
    return kf + [(out[0], 1), (out[1], 0)] if out else kf


def text(x, y, s, cls="", fill=None, anchor=None, size=None, extra=""):
    a = (f' class="{cls}"' if cls else "") + (f' fill="{fill}"' if fill else "") + (f' text-anchor="{anchor}"' if anchor else "") \
        + (f' font-size="{size}"' if size else "")
    return f'<text x="{num(x)}" y="{num(y)}"{a}{extra}>{s}</text>'


def rect(x, y, w, h, fill="none", stroke=None, sw=1.5, dash=None, extra="", cls=""):
    a = (f' stroke="{stroke}" stroke-width="{sw}"' if stroke else "") + (f' stroke-dasharray="{dash}"' if dash else "") \
        + (f' class="{cls}"' if cls else "")
    return f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" fill="{fill}"{a}{extra}/>'


def wave(levels, x, hi, lo, first, last, colour, extra="", width=3):
    """Square wave from per-tick pin levels; the pin idles high before tick 0."""
    d, level = f"M{num(first)} {hi}", 1
    for n, v in enumerate(levels):
        if v != level:
            d += f"H{num(x(n))}V{hi if v else lo}"
            level = v
    return f'<path d="{d}H{num(last)}" fill="none" stroke="{colour}" stroke-width="{width}"{extra}/>'


def svg(w, h, label, body, narrow):
    return (f'<svg class="{"sc-n" if narrow else "sc-w"}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{escape(label)}" shape-rendering="crispEdges"><rect width="{w}" height="{h}" fill="{BG}"/>{body}</svg>')


# ---------------------------------------------------------------- a. the claim

def scene_claim(d, narrow):
    a, b = d["runs"]
    grid = d["write_ticks"]
    W, H = (380, 232) if narrow else (760, 232)
    L, R = (60, 372) if narrow else (128, 744)
    T0, T1 = -3, 81
    x = lambda tick: L + (R - L) * (tick - T0) / (T1 - T0)
    rows = [(40, S1), (112, S2)]
    span = R - x(T0) + 6
    passes = lambda tick: 1.05 + 0.7 * (x(tick) - x(T0)) / span      # f at which the cover uncovers this tick
    s = []
    # waves: both copies send the first byte; copy B then changes to the second
    s.append(wave(a["level"], x, rows[0][0], rows[0][0] + 40, x(T0), R, S1))
    s.append(wave(a["level"], x, rows[1][0], rows[1][0] + 40, x(T0), R, S2, K(o=[(2.15, 1), (2.45, 0)])))
    s.append(wave(b["level"], x, rows[1][0], rows[1][0] + 40, x(T0), R, S2, K(o=[(2.25, 0), (2.55, 1)])))
    s.append(rect(x(T0) - 3, rows[0][0] - 8, span, 136, BG, extra=K(x=[(1.05, 0), (1.75, span)])))
    # the grid: the ticks at which the timing pass says this program writes the pin
    for i, tick in enumerate(grid):
        at = 0.12 + 0.06 * i
        s.append(f'<path d="M{num(x(tick))} 26V176" stroke="{DIM}" stroke-dasharray="3 4"{K(o=[(at, 0.3), (at + 0.1, 1)])}/>')
        if not narrow or i % 2 == 0:
            s.append(text(x(tick), 200, tick, "mo", anchor="middle", extra=K(o=[(at, 0.35), (at + 0.1, 1)])))
    s.append(f'<path d="M{num(x(T0))} 180H{R}" stroke="{DIM}"/>')
    for tick in range(0, T1):
        s.append(f'<path d="M{num(x(tick))} 180v{6 if tick in grid else 3}" stroke="{DIM}"/>')
    s.append(text(L - (10 if narrow else 16), 200, "TICK", "px", DIM, "end", 11 if narrow else 12))
    # edge markers
    kept = set(b["edges"])
    for tick in a["edges"]:
        at = passes(tick)
        s.append(rect(x(tick) - 4, rows[0][0] + 16, 8, 8, S1, extra=K(o=fade(at, at + 0.04))))
        gone = tick not in kept
        s.append(rect(x(tick) - 4, rows[1][0] + 16, 8, 8, S2, extra=K(o=fade(at, at + 0.04, (2.15, 2.4)) if gone else fade(at, at + 0.04))))
        if gone:
            y = rows[1][0] + (0 if b["level"][tick] else 40)
            s.append(rect(x(tick) - 5, y - 5, 10, 10, BG, S2, 2, extra=K(o=fade(2.45, 2.7))))
    # labels
    for k, (top, colour) in enumerate(rows):
        name = "AB"[k] if narrow else "COPY " + "AB"[k]
        s.append(text(6 if narrow else 16, top + 16, name, "px", colour, size=16 if narrow else 14))
        first = text(6 if narrow else 16, top + 37, f'0x{a["byte"]:02X}', "mo", size=14)
        if k == 0:
            s.append(first)
        else:
            s.append(first.replace("<text", "<text" + K(o=[(2.15, 1), (2.4, 0)]), 1))
            s.append(text(6 if narrow else 16, top + 37, f'0x{b["byte"]:02X}', "mo", size=14, extra=K(o=fade(2.3, 2.55))))
    gone = len(set(a["edges"]) - kept)
    moved = len(kept - set(grid))
    s.append(text(R, 224, f"{gone} EDGES GONE, {moved} MOVED", "px", S1, "end", 13, K(o=fade(2.6, 2.8))))
    label = (f'Two copies of the chip run the UART transmitter. Both send 0x{a["byte"]:02X}, then copy B sends 0x{b["byte"]:02X}: '
             f'{gone} of its edges vanish and none moves off the ticks the program fixes.')
    return svg(W, H, label, "".join(s), narrow), gone, len(a["edges"])


def claim(d):
    w, gone, total = scene_claim(d, False)
    n, _, _ = scene_claim(d, True)
    a, b = d["runs"]
    grid = d["write_ticks"]
    steps = [
        ("The program sets the grid",
         f"The UART transmitter is {len(d['program'])} instructions. Counting their ticks shows it can change the TX pin only at "
         f"ticks {grid[0]}, {grid[1]}, {grid[2]} … {grid[-1]}: the dashed lines. No data is involved yet."),
        ("Two copies, same byte",
         f"Two copies of the chip run that program and send 0x{a['byte']:02X}, recorded on the reference model. "
         f"All {total} edges of each land on a dashed line."),
        ("Change copy B’s data",
         f"Copy B now sends 0x{b['byte']:02X}. {gone} of its edges vanish, where neighbouring bits are equal. "
         "The ones that remain are on the same lines. Data decides whether a pin changes, never when."),
    ]
    return w + n, steps


# ---------------------------------------------------------------- assembly

SCENES = {"claim": claim}


def scrolly(name, static, render=None):
    """One scroll section. static is the figure it replaces (shown whenever the stage is not)."""
    d = read_json(DOCS / "site/scrolly-uart.json")
    stage, steps = SCENES[name](d)
    caps = "".join(f'<div class="sc-cap{" on" if i == 0 else ""}"><h3>{escape(head)}</h3><p>{body}</p></div>'
                   for i, (head, body) in enumerate(steps))
    if render:
        caps = render(caps)
    pips = "".join(f'<li{" class=on" if i == 0 else ""}></li>' for i in range(len(steps)))
    hint = ('<p class="sc-hint" data-k="o 0.05:1 0.3:0" aria-hidden="true"><span class="pix">Scroll</span>'
            '<svg viewBox="0 0 7 8" width="14" height="16" shape-rendering="crispEdges"><path d="M3 0h1v5h1v1h-1v1h-1v-1h-1v-1h1zM1 4h1v1h-1zM5 4h1v1h-1z" fill="currentColor"/></svg></p>')
    return (f'<div class="scrolly" id="sc-{name}" data-steps="{len(steps)}" style="--n:{len(steps)}">'
            f'<div class="sc-static">{static}</div>'
            f'<div class="sc-pin"><div class="sc-stage">{stage}</div>'
            f'<div class="sc-foot"><ol class="sc-pips" aria-hidden="true">{pips}</ol>{hint}<div class="sc-caps">{caps}</div></div></div>'
            f'<div class="sc-track"></div></div>')
