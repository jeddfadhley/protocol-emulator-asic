"""Scope figures in the site's dark style, from the lab session of 10 Dec 2026 (Rohde & Schwarz RTB2004, Basys 3 at 50 MHz).

    python3 docs/site/scope_figs.py extract RAW_DIR   # RAW_DIR holds 40_0x.CSV and SCRxx.PNG; writes the small JSON
    python3 docs/site/scope_figs.py                   # writes docs/figures/scope-*.svg from the JSON
    python3 docs/site/scope_figs.py preview OUT_DIR   # a page with the three figures, for screenshots

What is measured data and what is traced from a screenshot:
  grid    single sweeps from the scope's CSVs (40_01 UART, 40_03 tone); the persisted edge positions are the
          columns of the infinite-persistence screenshots (SCR12 at 0.2 us per pixel, SCR14 at 10 us per pixel).
  zoom    traced from the screenshot SCR13 (the CSV saved with it, 40_02, holds one sweep with no edge in it).
  reflex  CH1 (generator edge) from the CSVs 40_04..06; CH2 (Chronium's answer) was not exported, so its
          persistence envelope is traced from the screenshots SCR16..18.
The extract step needs numpy and Pillow; drawing needs neither.
"""
import json
import re
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent
DATA = DOCS / "media/board/scope-lab-2026-12-10.json"
BIT_US = 8.64  # 432 clocks of 20 ns: the UART bit time programmed for the grid shot
CLOCK_NS = 20


# ---------------------------------------------------------------- extract (raw scope files -> small JSON)

def rdp(points, tol):
    """Ramer-Douglas-Peucker on [(x, y)] with the tolerance in y units after x is scaled to the plot (done by the caller)."""
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        (x0, y0), (x1, y1) = points[a], points[b]
        dx, dy = x1 - x0, y1 - y0
        norm = (dx * dx + dy * dy) ** .5 or 1
        worst, at = 0, None
        for i in range(a + 1, b):
            d = abs(dy * (points[i][0] - x0) - dx * (points[i][1] - y0)) / norm
            if d > worst:
                worst, at = d, i
        if worst > tol:
            keep[at] = True
            stack += [(a, at), (at, b)]
    return [p for p, k in zip(points, keep) if k]


def extract(raw):
    import numpy as np
    from PIL import Image
    raw = Path(raw)

    def csv(name):
        a = np.loadtxt(raw / name, delimiter=",", skiprows=1)
        return a[:, 0], a[:, 1]

    def crossings(t, v, level=1.65):
        hi = v > level
        i = np.nonzero(hi[1:] != hi[:-1])[0]
        return t[i] + (level - v[i]) * (t[i + 1] - t[i]) / (v[i + 1] - v[i])

    def trace(t, v, unit, xscale, tol=.04, bucket=1):
        """Min/max per bucket, then simplify: keeps the edges, the overshoot and the levels; drops the noise."""
        if bucket > 1:
            n = len(t) // bucket * bucket
            tb = t[:n].reshape(-1, bucket)
            vb = v[:n].reshape(-1, bucket)
            lo, hi = vb.argmin(1), vb.argmax(1)
            rows = np.arange(len(tb))
            first, second = np.minimum(lo, hi), np.maximum(lo, hi)
            t = np.stack([tb[rows, first], tb[rows, second]], 1).ravel()
            v = np.stack([vb[rows, first], vb[rows, second]], 1).ravel()
        pts = rdp([(float(a) / unit * xscale, float(b)) for a, b in zip(t, v)], tol)
        return [[round(x / xscale, 4), round(y, 2)] for x, y in pts]

    def image(name):
        return np.asarray(Image.open(raw / name).convert("RGB")).astype(int)

    def yellow(a):
        return (a[..., 0] > 90) & (a[..., 1] > 90) & (a[..., 2] < 60)

    def green(a):
        return (a[..., 1] > 100) & (a[..., 1] > a[..., 0] + 60) & (a[..., 1] > a[..., 2] + 60)

    def lines(name, per_px, x0, like):
        """Persisted edges: columns that are yellow over most of the height between the two logic levels.
        x0 is the screenshot's 0 s grid line; it is then trimmed (by under 3 px) so the CSV sweep's edges (like) sit on their columns."""
        m = yellow(image(name))[260:540, :].sum(0)
        cols, group = [], []
        for x in range(41, 1239):
            if m[x] > 100:
                group.append(x)
            elif group:
                cols.append(sum(group) / len(group))
                group = []
        cols = np.array(cols)
        t = (cols - x0) * per_px
        near = [t[np.argmin(abs(t - e))] - e for e in like]
        x0 += float(np.mean([n for n in near if abs(n) < 3 * per_px])) / per_px
        return [round(float(v), 2) for v in (cols - x0) * per_px], x0

    def envelope(t, v, unit, buckets=800):
        """The sweep as the lowest and highest sample in each of about 800 time buckets: edges, ringing and noise survive."""
        n = len(t) // buckets
        m = len(t) // n * n
        vb = v[:m].reshape(-1, n)
        return {"t0": round(float(t[0]) / unit, 5), "dt": round(float(t[n] - t[0]) / unit, 7),
                "lo": [round(float(a), 2) for a in vb.min(1)], "hi": [round(float(a), 2) for a in vb.max(1)]}

    def persistence(name, per_px, x0, xa, xb, y0=604, per_v=120.6):
        """The infinite-persistence picture as the scope drew it, per screenshot column from xa to xb: the outline of the
        high and the low level (their thickness is the noise of every sweep) and the columns where edges are stacked.
        The yellow axis labels left of xa and the markers right of xb are left out."""
        a = image(name)
        m = yellow(a) & (abs(a[..., 0] - a[..., 1]) < 40)
        rails = {"high": [[]], "low": [[]]}
        edges = []
        for x in range(xa, xb):
            tl, tr = (x - x0) * per_px, (x + 1 - x0) * per_px
            ys = np.nonzero(m[150:660, x])[0] + 150
            if (m[260:540, x].sum() > 100) and len(ys):
                edges.append([round(tl, 4), round(tr, 4), round((y0 - ys.min()) / per_v, 2), round((y0 - ys.max() - 1) / per_v, 2)])
            for key, (ya, yb) in {"high": (150, 300), "low": (500, 660)}.items():
                zone = np.nonzero(m[ya:yb, x])[0] + ya
                if len(zone):
                    rails[key][-1].append((x, int(zone.min()), int(zone.max()) + 1))
                elif rails[key][-1]:
                    rails[key].append([])
        out = {"edges": edges, "window": [round((xa - x0) * per_px, 4), round((xb - x0) * per_px, 4)]}
        for key, parts in rails.items():
            out[key] = []
            for part in filter(None, parts):
                simple = lambda pts: [[round((x - x0) * per_px, 4), round((y0 - y) / per_v, 2)] for x, y in rdp(pts, 1.5)]
                out[key].append([simple([(x + .5, a) for x, a, _ in part]), simple([(x + .5, b) for x, _, b in part])])
        return out

    out = {"instrument": "Rohde & Schwarz RTB2004", "board": "Basys 3 FPGA, 50 MHz", "date": "2026-12-10",
           "probe": "1:1 wire leads on a BNC adapter"}

    # Grid: Chronium's UART, 20 us/div. One sweep from the CSV; persisted lines from the screenshot.
    t, v = csv("40_01.CSV")
    edges = crossings(t, v) * 1e6
    persisted, x0 = lines("SCR12.PNG", .2, 122, edges)
    out["grid"] = {
        "sweep": envelope(t, v, 1e-6), "persistence": persistence("SCR12.PNG", .2, x0, 84, 1186), "edges_us": [round(float(e), 3) for e in edges],
        "worst_edge_ns": round(float(max(abs(e - BIT_US * round(e / BIT_US)) for e in edges)) * 1000, 1),
        "persisted_us": persisted, "persisted_px_us": .2,
        "worst_persisted_us": round(max(abs(e - BIT_US * round(e / BIT_US)) for e in persisted), 2),
        "window_us": [round(float(t[0]) * 1e6, 1), round(float(t[-1]) * 1e6, 1)]}

    # Contrast: the tone program, 1 ms/div.
    t, v = csv("40_03.CSV")
    edges = crossings(t, v) * 1e3
    persisted, x0 = lines("SCR14.PNG", .01, 1139, edges)
    out["tone"] = {"sweep": envelope(t, v, 1e-3), "persistence": persistence("SCR14.PNG", .01, x0, 84, 1146),
                   "edges_ms": [round(float(e), 4) for e in edges], "persisted_ms": persisted, "persisted_px_ms": .01,
                   "window_ms": [round(float(t[0]) * 1e3, 2), round(float(t[-1]) * 1e3, 2)]}

    # Zoom: 5 ns/div at 86.4 us, as row runs of the screenshot (2 px rows). 20 px per ns, 120.6 px per volt.
    a = yellow(image("SCR13.PNG"))
    x_ref, t_ref, y0, per_v = 355, 86.400, 604, 120.6  # grid line labelled 86.4 us; 0 V grid line
    runs = []
    for y in range(110, 640, 2):
        row = a[y, 80:1181] | a[y + 1, 80:1181]
        xs = np.nonzero(row)[0] + 80
        start = prev = None
        for x in xs:
            if start is None:
                start = prev = x
            elif x - prev <= 2:
                prev = x
            else:
                runs.append([int(start), int(prev) + 1, y])
                start = prev = x
        if start is not None:
            runs.append([int(start), int(prev) + 1, y])
    cross = np.nonzero(a[int(y0 - 1.65 * per_v), 200:600])[0] + 200
    out["zoom"] = {"runs": [[round((x0 - x_ref) / 20, 2), round((x1 - x_ref) / 20, 2), round((y0 - y - 1) / per_v, 3)] for x0, x1, y in runs],
                   "row_v": round(2 / per_v, 4), "t_ref_us": t_ref, "window_ns": [round((80 - x_ref) / 20, 2), round((1181 - x_ref) / 20, 2)],
                   "crossing_ns": [round((int(cross.min()) - x_ref) / 20, 2), round((int(cross.max()) + 1 - x_ref) / 20, 2)],
                   "px_ns": .05}

    # Reflex: CH1 from the CSV, CH2 envelope from the screenshot. 2.5 px per ns, 0 s at x = 287; 60 px per volt, 0 V at y = 500.
    out["reflex"] = []
    for mode, label, shot, sweep in [("none", "no host traffic", "SCR16.PNG", "40_04.CSV"),
                                     ("hammer", "host hammering the chip", "SCR17.PNG", "40_05.CSV"),
                                     ("imem", "program memory being rewritten", "SCR18.PNG", "40_06.CSV")]:
        g = green(image(shot))
        top, bottom = [], []
        cols = [(x, np.nonzero(g[110:540, x])[0] + 110) for x in range(41, 1200)]
        cols = [(x, ys.min(), ys.max() + 1) for x, ys in cols if len(ys)]
        # The scope's dotted grid columns are green too and hang below the trace: a 9-column median removes them.
        low = [int(np.median([c[2] for c in cols[max(i - 4, 0):i + 5]])) for i in range(len(cols))]
        for (x, y_top, _), y_low in zip(cols, low):
            top.append(((x - 287) / 2.5, (500 - y_top) / 60))
            bottom.append(((x + 1 - 287) / 2.5, (500 - max(y_low, y_top + 1)) / 60))
        # Simplify in screenshot pixels (2.5 per ns, 60 per volt), to 0.7 px.
        simplify = lambda pts: [[round(x / 2.5, 1), round(y / 60, 3)] for x, y in rdp([(x * 2.5, y * 60) for x, y in pts], .7)]
        widths = {}
        for volts in (1.0, 1.65):
            xs = np.nonzero(g[int(500 - 60 * volts), 420:700])[0] + 420
            widths[str(volts)] = [round((int(xs.min()) - 287) / 2.5, 1), round((int(xs.max()) - 287) / 2.5, 1)]
        t, v = csv(sweep)
        out["reflex"].append({"mode": mode, "label": label, "screenshot": shot, "csv": sweep,
                              "ch1": trace(t, v, 1e-9, .4, tol=.03), "ch2_top": simplify(top), "ch2_bottom": simplify(bottom),
                              "band_ns": widths})
    DATA.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    for k in ("grid", "tone"):
        print(k, {a: b for a, b in out[k].items() if a not in ("sweep", "persistence")}, len(out[k]["persistence"]["edges"]), "edge columns")
    print("zoom", len(out["zoom"]["runs"]), "runs, crossing", out["zoom"]["crossing_ns"])
    for r in out["reflex"]:
        print(r["mode"], r["band_ns"], len(r["ch1"]), len(r["ch2_top"]), len(r["ch2_bottom"]))


# ---------------------------------------------------------------- colours (from report.css, checked)

TOKENS = dict(re.findall(r"--([\w-]+):(#[0-9A-Fa-f]{6})", (HERE / "report.css").read_text()))
BG, INK, DIM, GUIDE, RULE, HOT = (TOKENS[k] for k in ("card", "text", "muted", "guide", "rule", "s1"))


def mix(a, b, k):
    """Colour k of the way from a to b, as a flat colour (no opacity, so the contrast can be checked)."""
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k):02X}" for i in (1, 3, 5))


def contrast(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    hi, lo = sorted([lum(a), lum(b)], reverse=True)
    return (hi + .05) / (lo + .05)


HOT_SOFT = mix(BG, HOT, .55)   # persisted edges behind the bright sweep
DIM_SOFT = mix(BG, DIM, .62)
for colour, need in [(INK, 4.5), (DIM, 4.5), (HOT, 4.5), (HOT_SOFT, 3), (DIM_SOFT, 3)]:
    assert contrast(colour, BG) >= need, (colour, contrast(colour, BG))


# ---------------------------------------------------------------- drawing

def svg(width, height, title, body, font):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}" '
            f'font-family="ui-monospace,Menlo,Consolas,monospace" font-size="{font}" fill="{INK}">'
            f'<title>{escape(title)}</title><rect width="{width}" height="{height}" fill="{BG}"/>{"".join(body)}</svg>\n')


def text(x, y, s, fill=None, anchor=None, size=None, weight=None):
    attrs = "".join(f' {k}="{v}"' for k, v in [("fill", fill), ("text-anchor", anchor), ("font-size", size), ("font-weight", weight)] if v)
    return f'<text x="{x:.1f}" y="{y:.1f}"{attrs}>{escape(s)}</text>'


def polyline(points, colour, width=2):
    d = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linejoin="round"/>'


def window(points, t0, t1):
    """The part of a simplified trace inside t0..t1, cut by interpolation at both ends."""
    out = []
    for (ta, va), (tb, vb) in zip(points, points[1:]):
        if tb < t0 or ta > t1 or tb == ta:
            continue
        for t in (max(ta, t0), min(tb, t1)):
            p = (t, va + (vb - va) * (t - ta) / (tb - ta))
            if not out or out[-1] != p:
                out.append(p)
    return out


def grid_figure(d, phone=False, hero=False):
    """Two strips, one per program: where the edges landed over many sweeps, and one sweep on top.
    hero: the same drawing 1040 wide and shallower, for the top of the write-up page (phones reuse the phone grid)."""
    W = 380 if phone else 1040 if hero else 760
    font = 15 if hero and not phone else 13
    L, R = 12, W - 12
    strip = 124 if phone else 108 if hero else 136
    s = []
    y = 0

    def row(y, head, note, colour, soft, pers, sweep, ticks, axis):
        t0, t1 = pers["window"]
        x = lambda t: L + (R - L) * (t - t0) / (t1 - t0)
        top, hi, lo, bottom = y + 34 + (18 if phone else 0), 0, 0, 0
        s.append(text(L, y + 16, head, weight=600, fill=colour if hero else None))
        if phone:
            s.append(text(L, y + 34, note, fill=DIM))
        else:
            s.append(text(R, y + 16, note, fill=DIM, anchor="end"))
        hi, lo, bottom = top + 10, top + strip - 10, top + strip
        volts = lambda v: lo - (lo - hi) * v / 3.3
        # Persistence, traced from the screenshot: both levels as outlines, stacked edges as columns (at least 1.6 px wide).
        d = []
        for key in ("high", "low"):
            for upper, lower in pers[key]:
                d.append("M" + "L".join(f"{x(t):.1f} {volts(v):.1f}" for t, v in upper + lower[::-1]) + "z")
        for ta, tb, va, vb in pers["edges"]:
            w = max(x(tb) - x(ta), 1.6)
            d.append(f"M{(x(ta) + x(tb) - w) / 2:.1f} {volts(va):.1f}h{w:.1f}V{volts(vb):.1f}h{-w:.1f}z")
        k = len(s)
        s.append(f'<path id="p{k}" d="{"".join(d)}" fill="{soft}"/><use href="#p{k}" filter="url(#glow)"/>')
        # One sweep from the CSV: lowest and highest sample per column.
        step = max(1, round(len(sweep["lo"]) / (R - L) / (1 if phone else .75)))
        cols = []
        for i in range(0, len(sweep["lo"]) - step + 1, step):
            ta = sweep["t0"] + i * sweep["dt"]
            if t0 <= ta and ta + step * sweep["dt"] <= t1:
                cols.append((x(ta + step * sweep["dt"] / 2), volts(max(sweep["hi"][i:i + step])), volts(min(sweep["lo"][i:i + step]))))
        outline = [(a, b) for a, b, _ in cols] + [(a, c) for a, _, c in cols[::-1]]
        s.append(f'<path d="M{"L".join(f"{a:.1f} {b:.1f}" for a, b in outline)}z" fill="{colour}" stroke="{colour}" stroke-width="1.3" stroke-linejoin="round"/>')
        s.append(f'<path d="M{L} {bottom + 6}H{R}" stroke="{GUIDE}"/>')
        for t, label in ticks:
            s.append(f'<path d="M{x(t):.1f} {bottom + 6}v{6 if label else 4}" stroke="{DIM if label else GUIDE}"/>')
            if label:
                anchor = "start" if x(t) < L + 20 else "end" if x(t) > R - 40 else "middle"
                s.append(text(x(t), bottom + 12 + font + 2, label, fill=DIM, anchor=anchor))
        if axis:
            s.append(text(R, bottom + 12 + 2 * font + 8, axis, fill=DIM, anchor="end"))
        return bottom + 12 + (2 * font + 8 if axis else font + 2)

    tone, grid = d["tone"], d["grid"]
    ms = range(-8, 1, 2) if phone else range(-10, 1)
    y = row(0, "Data sets the timing: a tone", "edges fall wherever the note puts them", DIM, DIM_SOFT,
            tone["persistence"], tone["sweep"],
            [(m, f"{m} ms" if m else "0") for m in ms], None)
    y += 18 if hero else 26
    bits = int(grid["persistence"]["window"][1] // BIT_US)
    every = 10 if phone else 5
    y = row(y, "Chronium, program sets the timing: UART" if hero else "Program sets the timing: UART", "UART transmit, edges only on the grid" if phone else "UART transmit, edges only on the 8.64 µs bit grid", HOT, HOT_SOFT,
            grid["persistence"], grid["sweep"],
            [(n * BIT_US, (f"{n * BIT_US:.1f} µs" if n else "0") if n % every == 0 else "") for n in range(bits + 1)],
            "ticks: bit times (8.64 µs) after the trigger" if phone else "ticks: whole bit times after the trigger")
    title = ("Scope, infinite persistence, two programs on Chronium. A tone program whose period depends on the note: edges at "
             "irregular positions across 11 ms. The UART transmitting: every edge on a line a whole number of 8.64 "
             "microsecond bit times from the trigger, nothing between the lines.")
    s.insert(0, '<defs><filter id="glow" x="-5%" y="-20%" width="110%" height="140%"><feGaussianBlur stdDeviation="3"/></filter></defs>')
    return svg(W, y + 8, title, s, font)


def zoom_figure(d, phone=False):
    """The grid line at 86.4 us at 5 ns per division, traced from the screenshot, with one clock period for scale."""
    z = d["zoom"]
    W, H = (380, 372) if phone else (760, 330)
    font = 13
    L, R, top, bottom = 58, W - 12, 44, H - (88 if phone else 46)
    t0, t1 = (-14, 30) if phone else z["window_ns"]
    x = lambda t: L + (R - L) * (t - t0) / (t1 - t0)
    volts = lambda v: bottom - (bottom - top) * (v + .4) / 4.2
    s = []
    for v in (0, 1.65, 3.3):
        s.append(f'<path d="M{L} {volts(v):.1f}H{R}" stroke="{GUIDE}" stroke-dasharray="2 4"/>')
        s.append(text(L - 6, volts(v) + 4, f"{v:g} V", fill=DIM, anchor="end", size=12))
    rows = []
    h = (volts(0) - volts(z["row_v"])) + .4
    for a, b, v in z["runs"]:
        a, b = max(a, t0), min(b, t1)
        if b > a:
            rows.append(f'M{x(a):.1f} {volts(v) - h + .2:.1f}h{x(b) - x(a):.1f}v{h:.1f}h{x(a) - x(b):.1f}z')
    s.append(f'<path d="{"".join(rows)}" fill="{HOT}"/>')
    # One clock period, for scale, and the crossing.
    c0, c1 = z["crossing_ns"]
    mid = (c0 + c1) / 2
    yb = top - 18
    s.append(f'<path d="M{x(mid):.1f} {yb - 5}v10M{x(mid):.1f} {yb}H{x(mid + CLOCK_NS):.1f}m0 -5v10" stroke="{DIM}" stroke-width="1.5" fill="none"/>')
    if phone:
        s.append(text(x(mid + CLOCK_NS), yb - 10, "one clock, 20 ns", fill=DIM, anchor="end"))
    else:
        s.append(text(x(mid + CLOCK_NS) + 8, yb + 4, "one clock, 20 ns", fill=DIM))
    s.append(f'<path d="M{x(mid):.1f} {yb + 8}V{volts(1.65) - 16:.1f}M{x(mid):.1f} {volts(1.65) + 16:.1f}V{bottom + 4}" stroke="{INK}" stroke-dasharray="3 3"/>')
    label = f"every crossing inside {c1 - c0:.2g} ns"
    tx, ty = (L, H - 28) if phone else (x(mid + 5), volts(1.65) + 4)
    s.append(text(tx, ty, label, weight=600))
    s.append(text(tx, ty + font + 4, "rising and falling, trace width included" if phone else "rising and falling edges, trace width included", fill=DIM))
    s.append(f'<path d="M{L} {bottom + 4}H{R}" stroke="{GUIDE}"/>')
    for ns in range(-10, int(t1) + (0 if phone else 1), 10):
        if ns >= t0:
            s.append(f'<path d="M{x(ns):.1f} {bottom + 4}v6" stroke="{DIM}"/>')
            s.append(text(x(ns), bottom + 10 + font + 2, f"{z['t_ref_us']:.2f} µs" if ns == 0 else f"{ns:+d} ns", fill=DIM,
                          anchor="end" if x(ns) > R - 24 else "middle"))
    title = (f"Scope, infinite persistence, 5 ns per division, 86.4 microseconds after the trigger: the rising and falling edges "
             f"of Chronium's UART cross 1.65 V inside {c1 - c0:.2g} ns, against a 20 ns clock period. Traced from the scope's screenshot.")
    return svg(W, H, title, s, font)


def reflex_figure(d, phone=False):
    """Three rows, one per traffic case: the generator's edge, and the band in which Chronium's answer rose."""
    W = 380 if phone else 760
    font = 13
    L, R = 12, W - 12
    t0, t1 = (-25, 175) if phone else (-60, 260)
    rh, gap, head = (112, 30, 78) if phone else (112, 30, 78)
    x = lambda t: L + (R - L) * (t - t0) / (t1 - t0)
    s = []
    lo = min(r["band_ns"]["1.0"][0] for r in d["reflex"])
    hi = max(r["band_ns"]["1.0"][1] for r in d["reflex"])
    total = head + len(d["reflex"]) * (rh + gap) - gap
    # The band, as two guides through every row, and its width.
    yb = head - 30
    for k in range(len(d["reflex"])):
        a = head + k * (rh + gap)
        s.append(f'<path d="M{x(lo):.1f} {a}v{rh}M{x(hi):.1f} {a}v{rh}" stroke="{INK}" stroke-dasharray="3 3"/>')
    s.append(f'<path d="M{x(lo):.1f} {yb}v8M{x(hi):.1f} {yb}v8" stroke="{INK}"/>')
    s.append(f'<path d="M{x(lo):.1f} {yb}H{x(hi):.1f}" stroke="{INK}" stroke-width="1.5"/>')
    tx, anchor = (R, "end") if phone else (x(hi) + 8, None)
    s.append(text(tx, yb - 24, f"{hi - lo:.1f} ns wide", weight=600, anchor=anchor))
    s.append(text(tx, yb - 8, "one clock is 20 ns", fill=DIM, anchor=anchor))
    s.append(text(L, yb - 24, "input edge", fill=DIM))
    s.append(text(L, yb - 8, "(generator)", fill=DIM))
    for k, r in enumerate(d["reflex"]):
        top = head + k * (rh + gap)
        volts = lambda v: top + rh - 8 - (rh - 16) * (v + 1.5) / 5.1
        colour = DIM if k == 0 else HOT
        clip = lambda pts: window(pts, t0, t1)
        s.append(f'<path d="M{L} {volts(0):.1f}H{R}" stroke="{GUIDE}" stroke-dasharray="2 4"/>')
        s.append(polyline([(x(t), volts(v)) for t, v in clip(r["ch1"])], DIM_SOFT, 1.5))
        outline = clip(r["ch2_top"]) + clip(r["ch2_bottom"])[::-1]
        s.append(f'<path d="M{"L".join(f"{x(t):.1f} {volts(v):.1f}" for t, v in outline)}z" fill="{colour}"/>')
        name = SHORT[r["mode"]] if phone else ("Baseline: " if k == 0 else "Under load: ") + r["label"]
        s.append(text(L, top - 6, name, weight=600))
        if not phone:
            s.append(text(R, top - 6, f"answer rises {r['band_ns']['1.0'][0]:.1f} to {r['band_ns']['1.0'][1]:.1f} ns after the edge", fill=DIM, anchor="end"))
    base = total + 8
    s.append(f'<path d="M{L} {base}H{R}" stroke="{GUIDE}"/>')
    for ns in range(-40, t1, 40):
        if ns > t0:
            s.append(f'<path d="M{x(ns):.1f} {base}v6" stroke="{DIM}"/>')
            s.append(text(x(ns), base + 8 + font, "0" if ns == 0 else f"{ns} ns", fill=DIM, anchor="middle"))
    s.append(text(R, base + 8 + 2 * font + 6, "time after the input edge", fill=DIM, anchor="end"))
    title = ("Scope, infinite persistence: the delay from a generator edge on Chronium's input to its answer on an output. "
             f"The answer rises inside a band {hi - lo:.1f} ns wide, one 50 MHz clock, in the same place with no host traffic, "
             "with the host hammering the chip and with program memory being rewritten. Chronium's band is traced from the scope's screenshots.")
    return svg(W, base + 8 + 2 * font + 14, title, s, font)


SHORT = {"none": "Baseline: no traffic", "hammer": "Host hammering", "imem": "Program memory rewritten"}
FIGURES = {"grid": grid_figure, "zoom": zoom_figure, "reflex": reflex_figure}
WIDE_ONLY = {"hero": lambda d: grid_figure(d, hero=True)}   # scope-hero.svg; below 820 px the page shows scope-grid-phone.svg


def copy(d):
    """Headline, the one why-it-matters line, caption and where it would go, per figure."""
    g, z, r = d["grid"], d["zoom"], d["reflex"]
    lo, hi = r[0]["band_ns"]["1.0"]
    width = z["crossing_ns"][1] - z["crossing_ns"][0]
    source = f'Measured {d["date"][8:]} Dec 2026 on the {d["board"].split(",")[0]} board with a {d["instrument"]} scope'
    return {
        "grid": ("Every edge lands on the grid",
                 "Why it matters: check this program's timing once and it holds for every byte. Data decides whether an edge happens, never when.",
                 f"{source}, infinite persistence. Both programs run on Chronium, and the two traces are on different time scales: about 10 ms across for the tone, about 200 µs for the UART. "
                 "The tone is a deliberately data-timed program, which the timing tool flags; it is not a transmitter written the usual way. "
                 f"Bright trace: one sweep from the scope's data file, lowest and highest sample per column (UART: {len(g['edges_us'])} edges, "
                 f"each within {g['worst_edge_ns']:.1f} ns of a grid line). Glow behind it: every sweep the persistence collected, traced "
                 f"from the scope's screenshot (UART: {len(g['persisted_us'])} stacks of edges, all within one {g['persisted_px_us']} µs pixel of the grid).",
                 "Home, section “Edge times follow from the program” (#timing), under the tick-ruler widget; or first in Verification → On the FPGA board."),
        "zoom": ("Zoom in 4,000 times. Still one line",
                 f"Why it matters: the edge repeats to about {width:.1g} ns, a small fraction of the 20 ns clock that places it.",
                 f"{source}: the grid line at 86.4 µs, ten bit times after the trigger, at 5 ns per division. Traced from the "
                 "scope's screenshot (the saved data file holds a sweep with no edge). Probe: 1:1 wire leads.",
                 "Verification → On the FPGA board, directly after the grid figure (or as its second panel in the write-up, “Measured on a real board”)."),
        "reflex": ("One clock wide in all three traffic cases",
                   "Why it matters: in these captures, host traffic did not move or widen the response band; the response time belonged to the program.",
                   f"{source}, infinite persistence. The answer crosses 1 V between {lo:.1f} and {hi:.1f} ns in all three cases. "
                   "Grey line: the generator edge, from the scope's data. Bands: Chronium's answer, traced from the scope's "
                   "screenshots (that channel was not exported); trace thickness makes the width good to about ±2 ns, and no event count was taken. Which screenshot is which traffic case is inferred from the scope's save times.",
                   "Verification → On the FPGA board, Reflex paragraph (beside or replacing the probe histogram board-reflex.svg); the “not a scope” sentence would need rewording."),
    }


def write_figures(out):
    d = json.loads(DATA.read_text())
    out.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        for phone in (False, True):
            path = out / f"scope-{name}{'-phone' if phone else ''}.svg"
            path.write_text(draw(d, phone))
            print(path.relative_to(DOCS.parent) if path.is_relative_to(DOCS.parent) else path, path.stat().st_size, "bytes")
    for name, draw in WIDE_ONLY.items():
        (out / f"scope-{name}.svg").write_text(draw(d))
    return d


def preview(out):
    """One page per figure plus one with all three, using the site's stylesheet."""
    out = Path(out)
    d = write_figures(out / "figures")
    (out / "fonts").mkdir(exist_ok=True)
    (out / "fonts/chronium-pixel.ttf").write_bytes((HERE / "fonts/chronium-pixel.ttf").read_bytes())
    (out / "report.css").write_text((HERE / "report.css").read_text())
    css = ("<style>.scopefig{margin-top:56px}.scopefig .sub{color:var(--muted);margin:8px 0 20px;max-width:60ch}"
           ".scopefig figure{background:var(--card);padding:20px}.scopefig figcaption{color:var(--muted);font-size:15px;line-height:1.45;margin-top:14px;max-width:none}"
           ".scopefig .phone{display:none}@media(max-width:820px){.scopefig figure{padding:14px}.scopefig .wide{display:none}.scopefig .phone{display:block}}"
           "main{max-width:1104px;margin:auto;padding:8px 32px 64px}@media(max-width:820px){main{padding-inline:18px}}</style>")
    blocks = {}
    for name, (head, why, caption, _) in copy(d).items():
        blocks[name] = (f'<section class="scopefig"><p class="label">Measured on the board</p><h2>{escape(head)}</h2><p class="sub">{escape(why)}</p>'
                        f'<figure><img class="wide" src="figures/scope-{name}.svg" alt=""><img class="phone" src="figures/scope-{name}-phone.svg" alt="">'
                        f'<figcaption>{escape(caption)}</figcaption></figure></section>')
    for name, body in [*blocks.items(), ("all", "".join(blocks.values()))]:
        (out / f"{name}-phone.html").write_text(f'<!doctype html><body style="margin:0;background:#000"><iframe src="{name}.html" '
                                                'style="border:0;width:390px;height:3000px;display:block"></iframe>')
        (out / f"{name}.html").write_text(f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                          f'<link rel="stylesheet" href="report.css">{css}<body class="report"><main>{body}</main>')


if __name__ == "__main__":
    if sys.argv[1:2] == ["extract"]:
        extract(sys.argv[2])
    elif sys.argv[1:2] == ["preview"]:
        preview(sys.argv[2])
    else:
        write_figures(DOCS / "figures")
