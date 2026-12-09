"""Scroll sections of the write-up page: a pinned stage that the scroll position drives (scrolly.js, scrolly.css).

Each section replaces one static figure of docs/writeup.md on the site. The figure itself stays in the page as the
fallback: it is what shows without JavaScript, under prefers-reduced-motion, in print (the PDF) and when the window
is too short to pin the stage. Every drawing is built here from recorded data:
  scrolly-uart.json   uart_tx.pasm on the reference model and the assembler's timing pass (scrolly_trace.py)
  media/board/reflex.json   the XIAO RP2040 probe run on the Basys 3 (board.py)
  sitenums.py         the headline numbers
Each stage is drawn twice, 760 units wide and 380 wide for phones; CSS shows one. An element's data-k attribute lists
its keyframes against the section's progress f (0 to the number of steps): "o" opacity, "x"/"y" shift, "sy" vertical
scale, "w" windows where it is visible, "n" a number written as text.
"""
from html import escape

from board import NS, load, numbers
from components import DOCS, FIG, read_json, source
from sitenums import N, run, t

BG, INK, DIM, GUIDE, S1, S2 = FIG["bg"], FIG["ink"], FIG["dim"], FIG["guide"], FIG["s1"], FIG["s2"]
BLUE, HL = "#7FB2FF", "#3A2232"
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
        ("The program sets the grid", f"This UART transmitter can change its pin only at ticks {grid[0]}, {grid[1]}, {grid[2]} … {grid[-1]}."),
        ("Two copies, same byte", f"Both send 0x{a['byte']:02X}; all {total} edges of each land on a dashed line."),
        ("Change copy B’s data", f"Sending 0x{b['byte']:02X}, {gone} of its edges vanish and none moves: data decides whether, never when."),
    ]
    return w + n, steps


# ---------------------------------------------------------------- the evidence ladder (Verification)
# One rung a screen: a big number, one drawing, one line of text.

RUNGS = ["PROOF", "TOOL", "GATES", "BOARD", "SILICON"]


def vis_proof(d, pw, f0):
    a, b = d["runs"]
    x = lambda tick: (pw - 0) * (tick + 3) / 84
    s = [wave(a["level"], x, 10, 44, 0, pw, S1), wave(b["level"], x, 76, 110, 0, pw, S2)]
    for tick in d["write_ticks"]:
        s.append(f'<path d="M{num(x(tick))} 0V122" stroke="{DIM}" stroke-dasharray="3 4"/>')
    return "".join(s), 122


def vis_tool(d, pw, f0):
    groups = [(int(N["timing-fixed"]), S1, "FIXED TICKS"), (int(N["timing-flagged"]), S2, "FLAGGED"), (int(N["timing-nowrite"]), GUIDE, "NO PIN WRITE")]
    total = sum(g[0] for g in groups)
    assert total == int(N["timing-configs"])
    cols, cell, gap = 12, 18, 4
    s, i = [], 0
    for count, colour, _ in groups:
        for _ in range(count):
            at = f0 + 0.15 + 0.5 * i / total
            s.append(rect((i % cols) * (cell + gap), (i // cols) * (cell + gap), cell, cell, colour, extra=K(o=[(at, 0.12), (at + 0.02, 1)])))
            i += 1
    y, lx = 6 * (cell + gap) + 18, 0
    for count, colour, what in groups:
        s.append(rect(lx, y - 10, 10, 10, colour) + text(lx + 16, y, f"{count} {what}", "px", DIM, size=11))
        lx += 16 + 6.6 * len(f"{count} {what}") + 16
    return "".join(s), y + 4


def vis_gates(d, pw, f0):
    points = int(N["eq-points"].replace(",", ""))
    cols, rows = 97, 29
    assert cols * rows == points, "the block no longer has one cell per comparison point"
    c = int(pw / cols * 2) / 2              # whole or half units: cells stay square on the pixel grid
    w, h = cols * c, rows * c
    s = [f'<pattern id="sc-pt{int(pw)}" width="{num(c)}" height="{num(c)}" patternUnits="userSpaceOnUse">'
         f'<rect width="{num(c - 1)}" height="{num(c - 1)}" fill="{BLUE}"/></pattern>',
         rect(0, 0, w, h, f"url(#sc-pt{int(pw)})"),
         rect(0, -2, w + 4, h + 4, BG, extra=K(x=[(f0 + 0.15, 0), (f0 + 0.7, w + 4)]))]
    return "".join(s), h


def vis_board(d, pw, f0):
    data, band = load("reflex"), numbers()
    lo, hi, base, top = 65, 105, 132, 18
    x = lambda ns: pw * (ns - lo) / (hi - lo)
    hist = data["results"]["none"]["hist"]
    peak = max(n for _, n in hist)
    s = [rect(x(band["none"]["start_ns"]), top - 6, x(band["none"]["end_ns"]) - x(band["none"]["start_ns"]), base - top + 6, "none", DIM, 1.5, "5 4"),
         text(x(band["none"]["start_ns"]) + 2, top - 12, "PREDICTED: ONE CLOCK", "px", DIM, size=11)]
    for i, (b, n) in enumerate(hist):                   # one bar at a time
        h = (base - top - 8) * n / peak
        at = f0 + 0.15 + 0.11 * i
        s.append(rect(x(b * NS - NS) + 3, base - h, x(b * NS) - x(b * NS - NS) - 6, h, S1, cls="sc-g",
                      extra=K(sy=[(at, 0), (at + 0.11, 1)], o=[(at, 0), (at + 0.005, 1)])))
    s.append(f'<path d="M0 {base}H{pw}" stroke="{DIM}"/>')
    for ns in range(70, 101, 10):
        s.append(f'<path d="M{num(x(ns))} {base}v5" stroke="{DIM}"/>' + text(x(ns), base + 20, f"{ns} ns" if ns == 100 else ns, "mo", DIM, "middle"))
    return "".join(s), base + 24


def scene_ladder(d, narrow):
    events = f'{load("reflex")["results"]["none"]["events"]:,}'
    rungs = [(f"{N['pad-outputs']} OF {N['pad-outputs']}", "protocol outputs, proved", vis_proof),
             (f"{N['timing-mismatches']} OF {N['timing-edges']}", "edges off a listed tick", vis_tool),
             (f"{N['eq-points']} OF {N['eq-points']}", "comparison points equal", vis_gates),
             (N["reflex-band"].upper(), f"band on the board, {events} edges", vis_board)]
    W, H = (380, 330) if narrow else (760, 300)
    s = []
    bw, gap, x0 = ((W - 16 - 4 * 6) / 5, 6, 8) if narrow else (104, 10, 16)
    for i, name in enumerate(RUNGS):
        bx = x0 + i * (bw + gap)
        if i == 4:
            s.append(rect(bx, 10, bw, 34, "none", DIM, 1.5, "4 3") + text(bx + bw / 2, 31, name, "px", DIM, "middle", 10 if narrow else 12))
            continue
        s.append(rect(bx, 10, bw, 34, "#26222B", GUIDE))
        s.append(rect(bx, 10, bw, 34, HL, S2, 2, extra=K(o=fade(i + 0.02, i + 0.12))))
        s.append(rect(bx, 48, bw, 4, S1, extra=K(w=[(i if i else -9, i + 1 if i < 3 else 99)])))
        s.append(text(bx + bw / 2, 31, name, "px", INK, "middle", 10 if narrow else 12))
    if not narrow:
        s.append(text(W - 16, 31, "NOT MADE YET", "px", DIM, "end", 11))
    for i, (big, line, vis) in enumerate(rungs):
        window = [(i, 0), (i + 0.12, 1)] if i else [(-9, 1), (0, 1)]
        if i < len(rungs) - 1:
            window += [(i + 0.9, 1), (i + 1, 0)]
        pw = 364 if narrow else 430
        body, h = vis(d, pw, i)
        if narrow:
            g = (text(8, 100, big, "px", S1, size=26 if len(big) < 14 else 21) + text(8, 122, line, "", DIM, size=14)
                 + f'<g transform="translate(8 148)">{body}</g>')
        else:
            g = (text(16, 170, big, "px", S1, size=30 if len(big) < 14 else 24) + text(16, 198, line, "", DIM, size=15)
                 + f'<g transform="translate(314 {num(76 + (210 - h) / 2)})">{body}</g>')
        s.append(f'<g{K(o=window)}>{g}</g>')
    label = ("Four rungs in turn: the proof on two copies of the chip, the assembler's timing tool over 72 program "
             "configurations, the gate netlist equal to the RTL at 2,813 points, and the reflex delay measured on the FPGA "
             "board in a 20 ns band. A fifth rung, silicon, is dashed: not made yet.")
    return svg(W, H, label, "".join(s), narrow)


def ladder(d):
    steps = [
        ("Proved on the whole chip",
         f"Two copies, different data: a pin can change only at the same instants in both, for runs of any length. {run('pad-run', 'Proof run')}"),
        ("Checked for every shipped program",
         f"The assembler lists each pin write’s tick for {t('timing-configs')} configurations; random data never left the list. A test, not a proof. "
         + source("docs/timing-table.md", "Timing table")),
        ("The gates equal the RTL",
         f"The routed netlist matches the proved RTL at every comparison point. {run('eq-run', 'Equivalence run')}"),
        ("Measured on an FPGA board",
         "The reflex delay fills one clock, as predicted, sampled every 5 ns. Silicon is the rung not taken. "
         '<a href="#on-the-board">Board results</a>'),
    ]
    return scene_ladder(d, False) + scene_ladder(d, True), steps


# ---------------------------------------------------------------- assembly

SCENES = {"claim": claim, "ladder": ladder}


def section(name, static, stage, steps, track=46):
    """One scroll section. static is what it replaces (shown whenever the stage is not); track is svh of scroll a step."""
    caps = "".join(f'<div class="sc-cap{" on" if i == 0 else ""}"><h3>{escape(head)}</h3><p>{body}</p></div>'
                   for i, (head, body) in enumerate(steps))
    pips = "".join(f'<li{" class=on" if i == 0 else ""}></li>' for i in range(len(steps)))
    hint = ('<p class="sc-hint" data-k="o 0.05:1 0.3:0" aria-hidden="true"><span class="pix">Scroll</span>'
            '<svg viewBox="0 0 7 8" width="14" height="16" shape-rendering="crispEdges"><path d="M3 0h1v5h1v1h-1v1h-1v-1h-1v-1h1zM1 4h1v1h-1zM5 4h1v1h-1z" fill="currentColor"/></svg></p>')
    return (f'{SCRIPT}<div class="scrolly" id="sc-{name}" data-steps="{len(steps)}" style="--n:{len(steps)};--track:{track}svh">'
            f'<div class="sc-static">{static}</div>'
            f'<div class="sc-pin"><div class="sc-stage">{stage}</div>'
            f'<div class="sc-foot"><ol class="sc-pips" aria-hidden="true">{pips}</ol>{hint}<div class="sc-caps">{caps}</div></div></div>'
            f'<div class="sc-track"></div></div>')


def scrolly(name, static, track=46):
    stage, steps = SCENES[name](read_json(DOCS / "site/scrolly-uart.json"))
    return section(name, static, stage, steps, track)
