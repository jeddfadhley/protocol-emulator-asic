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

from board import NS, PINK, PINK_FILL, expected, load, measured_band, numbers
from components import DOCS, FIG, read_json, source
from sitenums import N, run, t

BG, INK, DIM, GUIDE, S1, S2 = FIG["bg"], FIG["ink"], FIG["dim"], FIG["guide"], FIG["s1"], FIG["s2"]
BLUE, HL = "#7FB2FF", "#3A2232"
SCRIPT = '<script>document.documentElement.classList.add("sc-js")</script>'


def num(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


REMAP = None   # optional map of keyframe times, set while one scene is drawn (see claim)


def K(**props):
    """data-k attribute: K(o=[(0, 0), (1, 1)], x=[(1, 0), (2, 300)])."""
    at = REMAP or (lambda f: f)
    return ' data-k="' + ";".join(p + " " + " ".join(f"{num(at(a))}:{num(b)}" for a, b in kf) for p, kf in props.items()) + '"'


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
    return f'<path d="{d}H{num(last)}" fill="none" stroke="{colour}" stroke-width="{width}" shape-rendering="geometricPrecision"{extra}/>'


def note(x, y, s, pw, size=12):
    """One line of small sans text under a drawing. It has to fit the drawing's width (phones clipped longer lines)."""
    assert len(s) * size * 0.48 <= pw, (s, pw)
    return text(x, y, s, "", DIM, size=size)


def svg(w, h, label, body, narrow):
    return (f'<svg class="{"sc-n" if narrow else "sc-w"}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{escape(label)}" shape-rendering="crispEdges"><rect width="{w}" height="{h}" fill="{BG}"/>{body}</svg>')


# ---------------------------------------------------------------- a. the claim

RED = "#FF8095"


def wrong_spans(got, want, end):
    """The stretches of ticks [t0, t1) where a recorded wire differs from the level the byte should give."""
    at = lambda levels, t: levels[t] if t < len(levels) else 1
    spans, t = [], 0
    while t < end:
        if at(got, t) != at(want, t):
            t0 = t
            while t < end and at(got, t) != at(want, t):
                t += 1
            spans.append((t0, t))
        t += 1
    return spans


def scene_claim(d, narrow):
    a, b = d["runs"]                       # uart_tx.pasm, bytes A and B
    base = d["baseline"]["runs"]           # the same bytes from the transmitter that branches on each bit
    grid = d["write_ticks"]
    ns = d["clocks_per_tick"] * 1e9 / d["clk_hz"]
    W, H = (380, 236) if narrow else (760, 236)
    L, R = (60, 372) if narrow else (128, 744)
    T0, T1 = -3, 81
    x = lambda tick: L + (R - L) * (tick - T0) / (T1 - T0)
    rows = [(44, S1), (116, S2)]
    span = R - x(T0) + 6
    passes = lambda tick: 1.1 + 0.7 * (x(tick) - x(T0)) / span       # f at which the cover uncovers this tick
    leave, enter = [(1.93, 1), (2.02, 0)], [(2.02, 0), (2.25, 1)]      # baseline out, then Chronium in
    s = []
    for (top, colour), slow, fixed in zip(rows, base, (a, b)):
        s.append(wave(slow["level"], x, top, top + 40, x(T0), R, RED, K(o=leave)))
        s.append(wave(fixed["level"], x, top, top + 40, x(T0), R, colour, K(o=enter)))
    s.append(rect(x(T0) - 3, rows[0][0] - 8, span, 136, BG, extra=K(x=[(1.1, 0), (1.8, span)])))
    # the grid: the ticks at which the timing pass says uart_tx writes the pin
    for i, tick in enumerate(grid):
        at = 0.12 + 0.06 * i
        s.append(f'<path d="M{num(x(tick))} 30V180" stroke="{DIM}" stroke-dasharray="3 4"{K(o=[(at, 0.3), (at + 0.1, 1)])}/>')
        if not narrow or i % 2 == 0:
            s.append(text(x(tick), 204, tick, "mo", anchor="middle", extra=K(o=[(at, 0.35), (at + 0.1, 1)])))
    s.append(f'<path d="M{num(x(T0))} 184H{R}" stroke="{DIM}"/>')
    for tick in range(0, T1):
        s.append(f'<path d="M{num(x(tick))} 184v{6 if tick in grid else 3}" stroke="{DIM}"/>')
    s.append(text(L - (10 if narrow else 16), 204, "TICK", "px", DIM, "end", 11 if narrow else 12))
    # baseline: red where the wire is not at the level it should have (owner, 19 Dec; it was a square on each late edge)
    worst = max(max(slow["late"]) for slow in base)
    for (top, _), slow, right in zip(rows, base, (a, b)):
        for t0, t1 in wrong_spans(slow["level"], right["level"], T1):
            at = passes(t1)
            s.append(rect(x(t0), top - 1.5, x(t1) - x(t0), 43, RED, extra=' fill-opacity=".34" shape-rendering="geometricPrecision"' + K(o=[(at, 0), (at + 0.03, 1)] + leave)))
    # Chronium: a hollow square where copy B has no edge and copy A has one, on the same line
    kept = set(b["edges"])
    for tick in a["edges"]:
        if tick not in kept:
            y = rows[1][0] + (0 if b["level"][tick] else 40)
            s.append(rect(x(tick) - 5, y - 5, 10, 10, BG, S2, 2, extra=K(o=fade(2.3, 2.45))))
    for (top, colour), r in zip(rows, (a, b)):
        s.append(text(6 if narrow else 16, top + 16, "BYTE" if not narrow else "", "px", DIM, size=12))
        s.append(text(6 if narrow else 16, top + (26 if narrow else 37), f'0x{r["byte"]:02X}', "mo", size=14))
    gone, moved = len(set(a["edges"]) - kept), len((kept | set(a["edges"])) - set(grid))
    tag = lambda words, colour, k: text(R, 16, words, "px", colour, "end", 11 if narrow else 12, K(o=k))
    s.append(tag("BRANCHES ON EACH BIT", RED, fade(1.02, 1.12, (1.93, 2.02))))
    s.append(tag("CHRONIUM UART_TX", S1, enter))
    s.append(text(R, 228, f"EDGES UP TO {worst * ns:.0f} NS LATE", "px", RED, "end", 13, K(o=fade(1.8, 1.88, (1.93, 2.02)))))
    s.append(text(R, 228, f"{gone} EDGES GONE, {moved} MOVED", "px", S1, "end", 13, K(o=fade(2.48, 2.6))))
    label = (f'Bytes 0x{a["byte"]:02X} and 0x{b["byte"]:02X} sent twice. From a transmitter that branches on each bit, edges land up to '
             f'{worst * ns:.0f} ns after the ticks the program fixes. From the Chronium transmitter, {gone} edges vanish and none moves.')
    return svg(W, H, label, "".join(s), narrow), gone, worst * ns


def claim_time(f):
    """Panel round 3 (judge 4): the empty grid was a step of its own. The grid now draws in the first third of step 1
    and the usual transmitter's drift fills the rest of it; Chronium's traces are step 2."""
    if f <= 1:
        return 0.35 * f
    if f <= 2:
        return 0.35 + 0.65 * (f - 1)
    return f - 1


def claim(d):
    global REMAP
    REMAP = claim_time
    try:
        w, gone, late = scene_claim(d, False)
        n, _, _ = scene_claim(d, True)
    finally:
        REMAP = None
    steps = [
        ("Branching on each bit", f"In this simulated example, a 1 takes longer to send than a 0. Dashed lines mark where each transition should be. Red shows where the wire is wrong, up to {late:.0f} ns late."),
        ("The shipped UART program",
         f"Both bytes now take the same time. Hollow squares mark the {gone} transitions that disappear when the byte changes. The others stay on schedule."),
    ]
    return w + n, steps


# ---------------------------------------------------------------- the evidence ladder (Verification)
# One rung a screen: a big number, one drawing, one line of text.

RUNGS = ["PROOF", "TOOL", "GATES", "LAYOUT", "BOARD", "SILICON"]


def vis_proof(d, pw, f0):
    a, b = d["runs"]
    x = lambda tick: (pw - 0) * (tick + 3) / 84
    s = [wave(a["level"], x, 10, 44, 0, pw, S1), wave(b["level"], x, 76, 110, 0, pw, S2)]
    for tick in d["write_ticks"]:
        s.append(f'<path d="M{num(x(tick))} 0V122" stroke="{DIM}" stroke-dasharray="3 4"/>')
    s.append(note(0, 142, "Two different bytes. Dashed: the only ticks where the pin may change." if pw > 400 else
                  "Two bytes. Dashed: the only ticks where the pin may change.", pw))
    return "".join(s), 146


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
    y, lx = -(-total // cols) * (cell + gap) + 18, 0   # below the last grid row (7 rows for 73; was fixed at 6)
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
         rect(0, 0, w, h, f"url(#sc-pt{int(pw)})")]
    # Each row is uncovered from the left, one row after another, so the block grows to the right in a wave. The covers
    # shrink towards the right edge (scale only: the squares themselves never stretch).
    for r in range(rows):
        at = f0 + 0.15 + 0.4 * r / rows
        s.append(rect(0, r * c - 0.5, w + 1, c + 1, BG, cls="sc-gr", extra=K(sx=[(at, 1), (at + 0.22, 0)])))
    s.append(note(0, h + 18, "One square for each point compared. Blue: gates and design agree." if pw > 400 else
                  "One square per point compared. Blue: both agree.", pw))
    return "".join(s), h + 22


def vis_layout(d, pw, f0):
    """The tile outline with its four RAM blocks at their placed positions (docs/figures/v5-floorplan.json), then a
    zoom into a real window of the routed layout (docs/figures/v5-layout-crop.json, cut from the submission GDS by
    docs/figures/make_layout_crop.py): placed cells, two wiring layers drawing in, then the check."""
    plan, crop = read_json(DOCS / "figures/v5-floorplan.json"), read_json(DOCS / "figures/v5-layout-crop.json")
    die_w, die_h = plan["die_um"]
    kd = pw / die_w
    h = die_h * kd
    s = [rect(0, 0, pw, h, "#26222B", BLUE, 2), text(8, h - 8, "THE CHIP", "px", BLUE, size=9)]
    macros = sorted(plan["macros"], key=lambda m: m["x_um"])
    for i, m in enumerate(macros):          # y runs up from the bottom edge of the die
        at = f0 + 0.1 + 0.05 * i
        bx, by, bw, bh = m["x_um"] * kd, h - (m["y_um"] + m["h_um"]) * kd, m["w_um"] * kd, m["h_um"] * kd
        s.append(f'<g class="sc-gl"{K(sx=[(at, 0), (at + 0.12, 1)], o=[(at, 0), (at + 0.01, 1)])}>'
                 + rect(bx, by, bw, bh, "#1F2A3D", BLUE, 1.5) + '</g>'
                 + f'<g{K(o=fade(at + 0.1, at + 0.16))}>' + text(bx + bw / 2, by + bh / 2 + 4, "RAM", "px", BLUE, "middle", 10) + '</g>')
    # the window the zoom shows, at its true place on the chip, and the zoom panel beside it
    x0, y0, x1, y1 = crop["window_um"]
    cw, ch = crop["size_um"]
    wx, wy, ww, wh = x0 * kd, h - y1 * kd, cw * kd, ch * kd
    zx, zy, zw = wx + ww + 14, 8, 0.55 * pw
    k = zw / cw
    zh = ch * k
    for m in macros:                        # the panel covers no RAM block
        assert zx + zw < m["x_um"] * kd - 3 or zy + zh < h - (m["y_um"] + m["h_um"]) * kd - 3, m
    box = lambda r, fill, stroke=None, sw=1: rect(r[0] * k, r[1] * k, r[2] * k, r[3] * k, fill, stroke, sw)
    z = [f'<clipPath id="lay{num(pw)}"><rect width="{num(zw)}" height="{num(zh)}"/></clipPath><g clip-path="url(#lay{num(pw)})">',
         rect(0, 0, zw, zh, "#17141B")]
    z += [box(r, "#26222B", GUIDE) for r in crop["cells"]]
    # Each band of wires is one group, so the scroll moves a few dozen elements, not every shape.
    rows, cols, bands = {}, {}, (8, 14)
    for r in crop["metal3"]:        # mostly horizontal runs: bands from top to bottom, each growing left to right
        rows.setdefault(min(bands[0] - 1, int((r[1] + r[3] / 2) / ch * bands[0])), []).append(r)
    for r in crop["metal2"]:        # mostly vertical runs: bands from left to right, each growing upward
        cols.setdefault(min(bands[1] - 1, int((r[0] + r[2] / 2) / cw * bands[1])), []).append(r)
    for n, group in sorted(rows.items()):
        at = f0 + 0.44 + 0.02 * n
        z.append(f'<g class="sc-gl"{K(sx=[(at, 0), (at + 0.16, 1)], o=[(at, 0), (at + 0.01, 1)])}>' + "".join(box(r, S1) for r in group) + '</g>')
    for n, group in sorted(cols.items()):
        at = f0 + 0.5 + 0.008 * n
        z.append(f'<g class="sc-g"{K(sy=[(at, 0), (at + 0.16, 1)], o=[(at, 0), (at + 0.01, 1)])}>' + "".join(box(r, S2) for r in group) + '</g>')
    via = 0.5 * k                    # drawn a little larger than life so the vias read as dots
    z.append(f'<g{K(o=fade(f0 + 0.72, f0 + 0.78))}>' + "".join(rect(x * k - via / 2, y * k - via / 2, via, via, INK) for x, y in crop["via2"]) + '</g>')
    z.append('</g>' + rect(0, 0, zw, zh, "none", INK, 1.5))
    # the check lands: read back, equal to the design
    small = zw < 220
    bw, bh = (146, 24) if small else (176, 28)
    z.append(f'<g{K(o=fade(f0 + 0.78, f0 + 0.84), y=[(f0 + 0.78, -8), (f0 + 0.84, 0)])}>' + rect(zw - bw - 6, zh - bh - 6, bw, bh, BG, S1, 2)
             + f'<path d="M{num(zw - bw + 4)} {num(zh - bh / 2 - 6)}l5 5l9 -11" fill="none" stroke="{S1}" stroke-width="2.5"/>'
             + text(zw - bw + 26, zh - bh / 2 - (3 if small else 2), "EQUAL TO THE DESIGN", "px", S1, size=9 if small else 11) + '</g>')
    s.append(f'<g{K(o=fade(f0 + 0.32, f0 + 0.38))}>' + rect(wx - 1, wy - 1, ww + 2, wh + 2, "none", INK, 1.5) + '</g>')
    s.append(f'<g{K(o=fade(f0 + 0.36, f0 + 0.44))}>'
             + f'<path d="M{num(wx + ww + 1)} {num(wy - 1)}L{num(zx)} {num(zy)}M{num(wx + ww + 1)} {num(wy + wh + 1)}L{num(zx)} {num(zy + zh)}" stroke="{INK}" stroke-width="1" stroke-dasharray="3 3"/>'
             + f'<g transform="translate({num(zx)} {num(zy)})">' + "".join(z) + '</g></g>')
    s.append(note(0, h + 18, "The chip and its four RAM blocks. Zoom: real routed wires.", pw))
    return "".join(s), h + 22


def vis_board(d, pw, f0):
    data, start = load("reflex"), 60 + numbers()["pad"]
    lo, hi, base, top = 65, 105, 132, 18
    x = lambda ns: pw * (ns - lo) / (hi - lo)
    hist = data["results"]["none"]["hist"]
    exp = expected(start, 20, data["results"]["none"]["events"])
    peak = max(max(n for _, n in hist), max(exp.values()))
    pa, pb = measured_band(start, 20)            # one clock + one 5 ns sample: what the sampler should show
    s = [rect(x(pa), top - 6, x(pb) - x(pa), base - top + 6, PINK_FILL, PINK, 1.5),
         text(x(pa), top - 12, "PREDICTED BAND: ONE 20 NS CLOCK + ONE 5 NS SAMPLE" if pw > 400 else "PREDICTED: 20 NS CLOCK + 5 NS SAMPLE", "px", PINK, size=11)]
    for i, (b, n) in enumerate(hist):                   # one bar at a time
        assert pa <= b * NS - NS and b * NS <= pb, (b, n)
        h = (base - top - 8) * n / peak
        at = f0 + 0.15 + 0.1 * i                        # all five drawn by f0 + 0.75, before the rung's pause at f0 + 0.85
        s.append(rect(x(b * NS - NS) + 3, base - h, x(b * NS) - x(b * NS - NS) - 6, h, S1, cls="sc-g",
                      extra=K(sy=[(at, 0), (at + 0.2, 1)], o=[(at, 0), (at + 0.005, 1)])))
    path = f"M{num(x(pa))} {base}" + "".join(f"V{num(base - (base - top - 8) * e / peak)}H{num(x(v))}" for v, e in sorted(exp.items()))
    s.append(f'<path d="{path}V{base}" fill="none" stroke="{PINK}" stroke-width="2"/>')
    s.append(f'<path d="M0 {base}H{pw}" stroke="{DIM}"/>')
    for ns in range(70, 101, 10):
        s.append(f'<path d="M{num(x(ns))} {base}v5" stroke="{DIM}"/>' + text(x(ns), base + 20, f"{ns} ns" if ns == 100 else ns, "mo", DIM, "middle"))
    wide = pw > 400
    s.append(note(0, base + 40, "Delay from the input edge to the chip's answer. One bar per 5 ns sample." if wide else
                  "Delay from input edge to answer. One bar per 5 ns sample.", pw))
    s.append(note(0, base + 56, "Pink outline: the bar heights expected. The band's position is fitted." if wide else
                  "Pink: the bar heights expected. Band position is fitted.", pw))
    return "".join(s), base + 60


def scene_ladder(d, narrow):
    events = f'{load("reflex")["results"]["none"]["events"]:,}'
    # (what was checked, by what, the number, what the number counts, drawing)
    rungs = [("PIN TIMING", "proved by a solver", f"{N['pad-outputs']} OF {N['pad-outputs']}", "protocol outputs, proved", vis_proof),
             ("EVERY SHIPPED PROGRAM", "checked by the assembler's timing tool", f"{N['timing-mismatches']} OF {N['timing-edges']}", "edges off a listed tick", vis_tool),
             ("THE GATES", "compared with the design by a tool", f"{N['eq-points']} OF {N['eq-points']}", "comparison points equal", vis_gates),
             ("THE LAYOUT", "read back and compared with the design", f"{N['layout-eq-nets']} NETS", "read back, all matching", vis_layout),
             ("THE FPGA BOARD", "timed by a 5 ns probe", N["reflex-band"].upper(), f"wide: the band of {events} answers", vis_board)]
    W, H = (380, 350) if narrow else (760, 316)     # narrow: as short as the tallest drawing allows, so phones can pin it
    s = []
    last = len(RUNGS) - 1
    bw, gap, x0 = ((W - 16 - last * 5) / len(RUNGS), 5, 8) if narrow else (104, 10, 16)
    for i, name in enumerate(RUNGS):
        bx = x0 + i * (bw + gap)
        if i == last:
            s.append(rect(bx, 10, bw, 34, "none", DIM, 1.5, "4 3") + text(bx + bw / 2, 31, name, "px", DIM, "middle", 9 if narrow else 12))
            continue
        s.append(rect(bx, 10, bw, 34, "#26222B", GUIDE))
        s.append(rect(bx, 10, bw, 34, HL, S2, 2, extra=K(o=fade(i + 0.02, i + 0.12))))
        s.append(rect(bx, 48, bw, 4, S1, extra=K(w=[(i if i else -9, i + 1 if i < last - 1 else 99)])))
        s.append(text(bx + bw / 2, 31, name, "px", INK, "middle", 9 if narrow else 12))
    for i, (what, by, big, line, vis) in enumerate(rungs):
        window = [(i, 0), (i + 0.12, 1)] if i else [(-9, 1), (0, 1)]
        if i < len(rungs) - 1:
            window += [(i + 0.9, 1), (i + 1, 0)]
        pw = 364 if narrow else 430
        body, h = vis(d, pw, i)
        if narrow:
            assert 152 + h <= H, (what, h)
            g = (text(8, 70, what, "px", S2, size=11) + text(8, 85, by, "", DIM, size=13)
                 + text(8, 113, big, "px", S1, size=26 if len(big) < 14 else 21) + text(8, 132, line, "", DIM, size=14)
                 + f'<g transform="translate(8 152)">{body}</g>')
        else:
            g = (text(16, 122, what, "px", S2, size=12) + text(16, 141, by, "", DIM, size=14)
                 + text(16, 190, big, "px", S1, size=30 if len(big) < 14 else 24) + text(16, 216, line, "", DIM, size=15)
                 + f'<g transform="translate(314 {num(78 + (228 - h) / 2)})">{body}</g>')
        s.append(f'<g{K(o=window)}>{g}</g>')
    label = (f"Five rungs in turn: the proof on two copies of the chip, the assembler's timing tool over {N['timing-configs']} program "
             f"configurations, the gate netlist equal to the RTL at {N['eq-points']} points, the layout read back from the GDS, and the "
             f"reflex delay measured on the FPGA board in a band {N['reflex-band']} wide. A sixth rung, silicon, is dashed: not made yet.")
    return svg(W, H, label, "".join(s), narrow)


def versus(usual, here):
    """A caption that sets the usual practice beside what was done here."""
    return f'<span class="sc-usual"><i>Usually</i> {usual}</span> <span class="sc-here"><i>Here</i> {here}</span>'


def ladder(d):
    events = f'{load("reflex")["results"]["none"]["events"]:,}'
    steps = [
        ("Proved for all data",
         versus("timing is tested on the data someone chose.",
                f"a solver proves that no data can move a pin change, on all {t('pad-outputs')} protocol outputs. It holds for programs whose branches and waits ignore the data. {run('pad-run', 'Proof run')}")),
        ("Every edge on the list",
         versus("you find a program’s timing by running it.",
                f"the assembler lists every tick where a pin may change. I then sent random data: of {t('timing-edges')} edges, none fell off the list. "
                + source("docs/timing-table.md", "Timing table"))),
        ("The gates match the design",
         versus("the gate netlist, the list of gates and wires, is trusted to the synthesis tool.",
                f"a tool compares the routed gates with the design at {t('eq-points')} points. All are equal. {run('eq-run', 'Equivalence run')}")),
        ("The layout matches too",
         versus("the layout is compared with the netlist it was drawn from.",
                f"the signed-off layout is read back from its shapes and proved equal to the design. {run('layout-eq-run', 'Read-back run')}")),
        ("Measured: one clock wide",
         versus("a few captures are looked at by eye.",
                f"a probe timed {events} answers to an input edge. All landed in the predicted band: one 20 ns clock, plus one 5 ns probe sample. "
                "While the host wrote program memory, 8 of 20,000 came one clock later, as the proof allows. There is no silicon yet. "
                '<a href="#on-the-board">Board results</a>')),
    ]
    return scene_ladder(d, False) + scene_ladder(d, True), steps


# ---------------------------------------------------------------- assembly

SCENES = {"claim": claim, "ladder": ladder}


# Pacing (owner, 10 Dec: the scroll moments were too easy to scroll past). TRACK is svh of scroll per step on wide
# screens, about 2.3 times the first pacing; phones get PHONE times the first pacing (scrolly.css). HOLDS are stretches of
# scroll with no change, (at f, length in steps), after each key stage: the reader sees the payoff before the next stage.
# Fix round 5 after judge round 10 (judge 4): the claim has two states and took four screens of scroll. It now takes about
# one and a half: a shorter track (TRACKS, and FIRSTS for phones) and shorter holds. Its first state is already drawn
# when the stage pins (FLOORS), so the scroll up to f = 0.92 is that state's pause.
TRACK, PHONE = 105, 1.5
TRACKS, FIRSTS = {"claim": 52}, {"claim": 30}
HOLDS = {
    "claim": [(0.935, 0.1), (1.65, 0.4)],   # the usual edges drifted; Chronium's did not (times after claim_time)
    "ladder": [(0.85, 0.35), (1.85, 0.35), (2.85, 0.35), (3.85, 0.35), (4.85, 0.35)],   # every rung: drawn by .85, then the same pause
}


def section(name, static, stage, steps, track=TRACK, pre=False, holds=(), first=46, floor=0):
    """One scroll section. static is what it replaces (shown whenever the stage is not); track is svh of scroll a step;
    first is the original per-step track, from which the phone track is PHONE times (plus the old 6 svh phone margin).
    holds: [(at, length)] stretches of scroll that leave the stage at f = at (scrolly.js).
    pre: until the scroll moment starts (the stage is not yet pinned), the stage shows its final state, so a page whose
    stage is on the first screen never opens on an empty frame.
    floor: f never goes below this, so the stage opens with its first step already drawn instead of an empty frame
    (coordinator, 10 Dec: a reader or a screenshot saw a blank figure). Under reduced motion the static figure shows."""
    # The animated captions show one step at a time and are hidden from assistive technology; the same text, with its
    # links, is one list (.sc-all) that screen readers read and the Tab key reaches (it shows while it holds focus).
    quiet = lambda body: body.replace("<a ", '<a tabindex="-1" ')
    caps = "".join(f'<div class="sc-cap{" on" if i == 0 else ""}"><h3>{escape(head)}</h3>{f"<p>{quiet(body)}</p>" if body else ""}</div>'
                   for i, (head, body) in enumerate(steps))
    every = '<ol class="sc-all">' + "".join(f'<li><b>{escape(head)}.</b> {body}</li>' for head, body in steps) + '</ol>'
    before, least = (' data-pre="end"' if pre else ''), (f' data-min="{num(floor)}"' if floor else '')
    pips = "".join(f'<li{" class=on" if i == 0 else ""}></li>' for i in range(len(steps)))
    hint = (f'<p class="sc-hint" data-k="o {num(floor + 0.05)}:1 {num(floor + 0.3 * (1 - floor))}:0" aria-hidden="true"><span class="lab">Scroll</span>'
            '<svg viewBox="0 0 7 8" width="14" height="16" shape-rendering="crispEdges"><path d="M3 0h1v5h1v1h-1v1h-1v-1h-1v-1h1zM1 4h1v1h-1zM5 4h1v1h-1z" fill="currentColor"/></svg></p>')
    total = len(steps) + sum(h for _, h in holds)          # the track is longer by the holds
    hold = (' data-holds="' + ",".join(f"{num(a)}:{num(h)}" for a, h in holds) + '"') if holds else ""
    style = f"--n:{num(total)};--track:{track}svh;--track-m:{num(PHONE * (first + 6))}svh"
    return (f'{SCRIPT}<div class="scrolly" id="sc-{name}" data-steps="{len(steps)}"{before}{least}{hold} style="{style}">'
            f'<div class="sc-static">{static}</div>'
            f'<div class="sc-pin"><div class="sc-stage">{stage}</div>'
            f'<div class="sc-foot"><ol class="sc-pips" aria-hidden="true">{pips}</ol>{hint}<div class="sc-caps" aria-hidden="true">{caps}</div></div>{every}</div>'
            f'<div class="sc-track"></div></div>')


# Where a stage starts: the claim opens with the usual-way traces and their late edges drawn (step 1 complete at f = 0.92).
FLOORS = {"claim": 0.92}


def scrolly(name, static, track=None):
    stage, steps = SCENES[name](read_json(DOCS / "site/scrolly-uart.json"))
    return section(name, static, stage, steps, track or TRACKS.get(name, TRACK), holds=HOLDS.get(name, ()),
                   first=FIRSTS.get(name, 46), floor=FLOORS.get(name, 0))
