"""Board timing charts from the XIAO RP2040 probe runs (docs/media/board/*.json), in the site's dark style.

Each histogram bin is one probe sample (5 ns at 200 MHz). The pink band is what the prediction should look like through
that sampler: the predicted spread plus one sample. Its position includes the board's pad and wire delay, fitted on the
reflex run, so only the width and shape are predictions.
"""
import json
import math
from html import escape

from components import DOCS, FIG

NS = 5  # ns per probe sample at 200 MHz
# Band fills: the predicted measurement (pink) and the band one clock later that the proof allows (neutral blue-grey, not an alarm).
PINK, PINK_FILL, ALLOW = "#FF7AC8", "#4A2A40", "#2E3A4C"
POSITION = "position: the board's pad and wire delay, fitted"


def load(name):
    return json.loads((DOCS / f"media/board/{name}.json").read_text())


def measured_band(start, width):
    """What a 5 ns sampler shows for true delays spread over [start, start + width]: bin j holds delays in
    ((j-1)*5, j*5] ns (sw/pemu/boardprobe.py, band()), so the bars fill the sample grid from floor(start) on,
    one clock + one sample = width + 5 ns wide."""
    lo = NS * math.floor(start / NS)
    return lo, lo + width + NS


def expected(start, width, total):
    """Expected count per sample value (ns) if the delay is spread evenly over [start, start + width]."""
    lo, hi = measured_band(start, width)
    return {v: total * max(0.0, min(v, start + width) - max(v - NS, start)) / width for v in range(lo + NS, hi + 1, NS)}


def histogram(rows, lo, hi, band, title, xlabel, height=150, tick=5, label_every=1, note=None, font=14, left=120, later=None,
              pred_words="predicted: one clock + one 5 ns sample"):
    """rows: [(label, {bin_ns: count})]. band: (start_ns, width_ns), the true predicted spread; it is drawn as the pink band a
    5 ns sampler should show (measured_band), with the expected bar heights as a pink outline. later: {row label: (start_ns,
    width_ns)}, an allowed band for that row by the same rule. Every bar must lie inside a drawn band."""
    later = later or {}
    W, L, R = 760, left, 740
    top, rh = 30, height
    H = top + rh * len(rows) + 2 * font + 26
    x = lambda ns: L + (R - L) * (ns - lo) / (hi - lo)
    s = []
    for k, (label, hist) in enumerate(rows):
        y0 = top + rh * k
        base_y = y0 + rh - 22
        exp = expected(*band, sum(hist.values()))
        peak = max(max(hist.values()), max(exp.values()))
        pa, pb = measured_band(*band)
        bands = [(pa, pb)]
        box = lambda p, q, fill, stroke="none": (f'<rect x="{x(p):.1f}" y="{y0 + 8}" width="{x(q) - x(p):.1f}" height="{rh - 30}" '
                                                 f'fill="{fill}" stroke="{stroke}"/>')
        if label in later:
            bands.append(measured_band(*later[label]))
            s.append(box(*bands[1], ALLOW))
        s.append(box(pa, pb, PINK_FILL, PINK))
        for ns, n in sorted(hist.items()):
            # A count at sample value v means a delay in (v - 5, v] ns (sw/pemu/boardprobe.py, band()).
            assert any(p <= ns - NS and ns <= q for p, q in bands), (label, ns, n)
            h = max((rh - 34) * n / peak, 3)
            s.append(f'<rect x="{x(ns - NS) + 1:.1f}" y="{base_y - h:.1f}" width="{x(ns) - x(ns - NS) - 2:.1f}" height="{h:.1f}" fill="{FIG["s1"]}"/>')
        d = f"M{x(pa):.1f} {base_y}"
        for v, e in sorted(exp.items()):
            ye = base_y - (rh - 34) * e / peak
            d += f"V{ye:.1f}H{x(v):.1f}"
        s.append(f'<path d="{d}V{base_y}" fill="none" stroke="{PINK}" stroke-width="2"/>')
        if note and label in later:
            s.append(f'<text x="{x(bands[1][0] + NS) + 6:.1f}" y="{y0 + 30}" fill="{FIG["ink"]}">{escape(note)}</text>')
        s.append(f'<text x="{L - 12}" y="{y0 + rh / 2}" text-anchor="end">{escape(label)}</text>'
                 f'<path d="M{L} {base_y}H{R}" stroke="{FIG["dim"]}"/>')
    base = top + rh * len(rows) - 22
    ticks = list(range(int(lo), int(hi) + 1, tick))
    for i, ns in enumerate(ticks):
        s.append(f'<path d="M{x(ns):.1f} {base}v5" stroke="{FIG["dim"]}"/>')
        if i % label_every == 0:
            anchor = "start" if i == 0 else "end" if i == len(ticks) - 1 else "middle"
            s.append(f'<text x="{x(ns):.1f}" y="{base + font + 8}" text-anchor="{anchor}" fill="{FIG["dim"]}">{ns:g}</text>')
    y2 = base + 2 * font + 18
    s.append(f'<text x="{R}" y="{y2}" text-anchor="end" fill="{FIG["dim"]}">{escape(xlabel)}</text>')
    keys = [(PINK_FILL, PINK, pred_words + "; outline: expected bars")]
    if later:
        keys.append((ALLOW, FIG["guide"], "allowed: one clock later during program-memory writes (the proof allows it)"))
    for k, (fill, stroke, words) in enumerate(keys):
        yk = y2 + (font + 10) * (k + 1)
        s.append(f'<rect x="20" y="{yk - font * .75:.0f}" width="22" height="{font * .8:.0f}" fill="{fill}" stroke="{stroke}"/>'
                 f'<text x="50" y="{yk}" fill="{FIG["dim"]}">{escape(words)}</text>')
    yk = y2 + (font + 10) * (len(keys) + 1)
    s.append(f'<text x="20" y="{yk}" fill="{FIG["dim"]}" font-size="{font * .85:.0f}">{escape(POSITION)}</text>')
    H += (font + 10) * (len(keys) + 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}" '
            f'font-family="ui-monospace,Menlo,Consolas,monospace" font-size="{font}" fill="{FIG["ink"]}">'
            f'<title>{escape(title)}</title><rect width="{W}" height="{H}" fill="{FIG["bg"]}"/>' + "".join(s) + '</svg>')


def reflex_chart():
    d = load("reflex")
    pad = d["bands"]["none"]["start_ns"] - 60  # fitted fixed delay: band start minus the 60 ns prediction
    rows = []
    for key, label in [("none", "no traffic"), ("hammer", "host traffic"), ("imem", "IMEM writes")]:
        rows.append((label, {b * NS: n for b, n in d["results"][key]["hist"]}))
    return histogram(rows, 65, 120, (60 + pad, 20),
                     "Reflex delay measured on the Basys 3, three traffic cases, in 5 ns samples: every edge inside the predicted "
                     "band of one clock plus one sample, 25 ns, and the bars match the expected shape; 8 of 20,000 edges during "
                     "instruction-memory writes lie in the allowed band one clock later", "IN low to OUT high, ns (5 ns samples)",
                     height=110, note="8 edges, one clock later", later={"IMEM writes": (80 + pad, 20)})


def bridge_chart(compact=False):
    d = load("bridge")
    hist = {b * NS: n for b, n in d["result"]["hist"]}
    pad = load("reflex")["bands"]["none"]["start_ns"] - 60
    band = (1982 * 20 + pad, 120)
    words = "predicted: 6 clocks + one 5 ns sample"
    if compact:
        return histogram([("", hist)], 39630, 39810, band,
                         "Bridge latency on the Basys 3: 5,000 frames inside the predicted window of 120 ns plus one 5 ns sample",
                         "ns, DMX edge to LED edge", height=330, tick=10, label_every=6, font=22, left=20, pred_words="predicted window + 1 sample")
    return histogram([("5,000 frames", hist)], 39630, 39810, band,
                     "Bridge latency measured on the Basys 3: 5,000 frames inside the predicted window of 120 ns plus one 5 ns sample, "
                     "placed by the 12 ns pad delay fitted on the reflex run", "last DMX slot edge to first WS2812 edge, ns",
                     height=170, tick=10, label_every=3, pred_words=words)


def numbers():
    r, b = load("reflex")["bands"], load("bridge")["band"]
    return {"none": r["none"], "hammer": r["hammer"], "imem": r["imem"], "bridge": b,
            "pad": r["none"]["start_ns"] - 60}
