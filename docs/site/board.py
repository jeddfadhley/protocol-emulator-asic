"""Board timing charts from the XIAO RP2040 probe runs (docs/media/board/*.json), in the site's dark style.

Each histogram bin is one probe sample (5 ns at 200 MHz). The shaded band is the prediction; its position
includes the fixed board and pad delay fitted from the same data, so only the width is a prediction.
"""
import json
from html import escape

from components import DOCS, FIG

NS = 5  # ns per probe sample at 200 MHz
# Band fills: the prediction, its one-sample margin, and the band one clock later that the proof allows (neutral, not an alarm).
PRED, MARGIN, ALLOW = "#433C4E", "#26222C", "#2E3A4C"


def load(name):
    return json.loads((DOCS / f"media/board/{name}.json").read_text())


def histogram(rows, lo, hi, band, title, xlabel, height=150, tick=5, label_every=1, outlier_from=None, note=None, font=14, left=120,
              later=None):
    """rows: [(label, {bin_ns: count})]. band: (start_ns, end_ns) drawn behind every row, with a light one-sample margin
    either side (the bins that hold its ends reach up to 5 ns past it). later: {row label: (start_ns, end_ns)}, a second,
    allowed band for that row. Every bar must lie inside a drawn band, margin included."""
    later = later or {}
    W, L, R = 760, left, 740
    top, rh = 30, height
    H = top + rh * len(rows) + 2 * font + 26
    x = lambda ns: L + (R - L) * (ns - lo) / (hi - lo)
    s = []
    for k, (label, hist) in enumerate(rows):
        y0 = top + rh * k
        peak = max(hist.values())
        extra = later.get(label)
        a, b = band[0], (extra or band)[1]
        box = lambda p, q, fill: f'<rect x="{x(p):.1f}" y="{y0 + 8}" width="{x(q) - x(p):.1f}" height="{rh - 30}" fill="{fill}"/>'
        s.append(box(a - NS, b + NS, MARGIN) + box(*band, PRED) + (box(*extra, ALLOW) if extra else ""))
        for ns, n in sorted(hist.items()):
            # A count at sample value v means a delay in (v - 5, v] ns (sw/pemu/boardprobe.py, band()).
            assert a - NS <= ns - NS and ns <= b + NS, (label, ns, n)
            out = outlier_from is not None and ns >= outlier_from
            h = max((rh - 34) * n / peak, 5 if out else 2)
            colour = FIG["s1"]
            s.append(f'<rect x="{x(ns - NS) + 1:.1f}" y="{y0 + rh - 22 - h:.1f}" width="{x(ns) - x(ns - NS) - 2:.1f}" height="{h:.1f}" fill="{colour}"/>')
        if note and k == len(rows) - 1:
            s.append(f'<text x="{x(outlier_from - NS) + 4:.1f}" y="{y0 + 30}" fill="{FIG["ink"]}">{escape(note)}</text>')
        s.append(f'<text x="{L - 12}" y="{y0 + rh / 2}" text-anchor="end">{escape(label)}</text>'
                 f'<path d="M{L} {y0 + rh - 22}H{R}" stroke="{FIG["dim"]}"/>')
    base = top + rh * len(rows) - 22
    ticks = list(range(int(lo), int(hi) + 1, tick))
    for i, ns in enumerate(ticks):
        s.append(f'<path d="M{x(ns):.1f} {base}v5" stroke="{FIG["dim"]}"/>')
        if i % label_every == 0:
            anchor = "start" if i == 0 else "end" if i == len(ticks) - 1 else "middle"
            s.append(f'<text x="{x(ns):.1f}" y="{base + font + 8}" text-anchor="{anchor}" fill="{FIG["dim"]}">{ns:g}</text>')
    y2 = base + 2 * font + 18
    s.append(f'<text x="{R}" y="{y2}" text-anchor="end" fill="{FIG["dim"]}">{escape(xlabel)}</text>')
    keys = [(PRED, "predicted band"), (MARGIN, "± 1 sample (5 ns)")]
    if later:
        keys.append((ALLOW, "allowed: one clock later during program-memory writes (the proof allows it)"))
    for k, (fill, words) in enumerate(keys):
        yk = y2 + (font + 10) * (k + 1)
        lx = 20 if later else L
        s.append(f'<rect x="{lx}" y="{yk - font * .75:.0f}" width="22" height="{font * .8:.0f}" fill="{fill}" stroke="{FIG["guide"]}"/>'
                 f'<text x="{lx + 30}" y="{yk}" fill="{FIG["dim"]}">{escape(words)}</text>')
    H += (font + 10) * len(keys)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}" '
            f'font-family="ui-monospace,Menlo,Consolas,monospace" font-size="{font}" fill="{FIG["ink"]}">'
            f'<title>{escape(title)}</title><rect width="{W}" height="{H}" fill="{FIG["bg"]}"/>' + "".join(s) + '</svg>')


def reflex_chart():
    d = load("reflex")
    pad = d["bands"]["none"]["start_ns"] - 60  # fitted fixed delay: band start minus the 60 ns prediction
    rows = []
    for key, label in [("none", "no traffic"), ("hammer", "host traffic"), ("imem", "IMEM writes")]:
        rows.append((label, {b * NS: n for b, n in d["results"][key]["hist"]}))
    return histogram(rows, 65, 120, (60 + pad, 80 + pad),
                     "Reflex delay measured on the Basys 3, three traffic cases, in 5 ns samples: every edge in the predicted "
                     "20 ns band give or take one sample, except 8 of 20,000 during instruction-memory writes, which lie in the "
                     "allowed band one clock later", "IN low to OUT high, ns (5 ns samples)", height=110,
                     outlier_from=100, note="8 edges, one clock later", later={"IMEM writes": (80 + pad, 100 + pad)})


def bridge_chart(compact=False):
    d = load("bridge")
    hist = {b * NS: n for b, n in d["result"]["hist"]}
    pad = load("reflex")["bands"]["none"]["start_ns"] - 60
    if compact:
        return histogram([("", hist)], 39630, 39810, (1982 * 20 + pad, 1988 * 20 + pad),
                         "Bridge latency on the Basys 3: 5,000 frames inside the predicted 120 ns window",
                         "ns, DMX edge to LED edge", height=330, tick=10, label_every=6, font=22, left=20)
    return histogram([("5,000 frames", hist)], 39630, 39810, (1982 * 20 + pad, 1988 * 20 + pad),
                     "Bridge latency measured on the Basys 3: 5,000 frames inside the predicted 120 ns window, after a fixed 12 ns pad delay",
                     "last DMX slot edge to first WS2812 edge, ns", height=170, tick=10, label_every=3)


def numbers():
    r, b = load("reflex")["bands"], load("bridge")["band"]
    return {"none": r["none"], "hammer": r["hammer"], "imem": r["imem"], "bridge": b,
            "pad": r["none"]["start_ns"] - 60}
