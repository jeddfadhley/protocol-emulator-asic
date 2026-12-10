"""Bench-oscilloscope CSV files: read them and measure edges, periods and delays.

A scope saves one acquisition as CSV. The layouts differ by maker; `load`
accepts the common ones:

- a header line, then rows of `time, ch1, ch2, ...` (Keysight, R&S, Siglent,
  most others; extra unit lines are skipped);
- Rigol's `X,CH1,...,Start,Increment` with a sample index per row
  (time = Start + index x Increment);
- Tektronix's 5-6 columns per row with settings in the first columns and
  time, value in the last two (one channel per file).

Rows that do not parse as numbers are skipped. The column positions that most
rows have numbers in are the data columns; the first is time.

Measurements (`measure(path, spec)` returns {"n", "min", "max"} as
sw/pemu/witness.py's limits expect; spec["stat"] picks one):

    freq          Hz, from the mean rising-edge to rising-edge period
    period_ns     the same as a period
    duty          % high time, whole periods only
    grid_resid_ns how far each edge lies from the nearest whole multiple of
                  nominal_ns after the first falling edge (the grid shot)
    per_frame     rising edges of `ch` per period of `ch2` (BCLK per frame)
    sync_falling  % of the data edges (`ch2`) whose nearest earlier clock
                  edge (`ch`) is a falling one (I2S: data changes on falling)
    delay_ns      from each falling edge of `ch` to the next rising edge of
                  `ch2` (the reflex delay)
    ring          extra crossings of the middle threshold between two clean
                  edges (ringing that crosses vl..vh twice)
    edge_times_ns the time of every edge (after the trigger at 0)
    sine_freq     Hz of an analogue tone: crossings of its own mean
    mean_v        the mean voltage
    pulses_ns     widths of the high (level 1) or low (level 0) pulses in
                  [lo_ns, hi_ns]
    ws2812        WS2812 bit times: class T0H, T1H, T0L or T1L (a high pulse
                  shorter than split_ns is T0H; the low after it is T0L)
    bitrate       bits per second: inner pulses rounded to whole bits at
                  nominal (bit/s), total bits / total time

Edges use two thresholds (vl, vh; default 0.8 V and 2.0 V, the LVCMOS 3.3 V
input levels): a rising edge is a move from below vl to above vh, timed where
the signal crosses the middle (default 1.65 V) by linear interpolation.
"""

import csv
import math
import re
from collections import Counter

VL, VH, MID = 0.8, 2.0, 1.65


def _num(s):
    s = s.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load(path):
    """(times in s, [values of data column 1, 2, ...])."""
    with open(path, newline="", errors="replace") as f:
        rows = [r for r in csv.reader(f) if r]
    head = [c.strip().lower() for c in rows[0]] if rows else []
    if "start" in head and "increment" in head:            # Rigol
        start = inc = None
        for r in rows[1:4]:
            nums = [_num(c) for c in r]
            if len(nums) > head.index("increment") and nums[head.index("increment")] is not None:
                start, inc = nums[head.index("start")], nums[head.index("increment")]
                break
        nch = head.index("start") - 1
        t, chans = [], [[] for _ in range(nch)]
        for r in rows[1:]:
            nums = [_num(c) for c in r[:1 + nch]]
            if None in nums or len(nums) < 1 + nch:
                continue
            t.append(start + nums[0] * inc)
            for k in range(nch):
                chans[k].append(nums[1 + k])
        return t, chans
    parsed = []
    for r in rows:
        nums = [_num(c) for c in r]
        pos = tuple(i for i, v in enumerate(nums) if v is not None)
        if len(pos) >= 2:
            parsed.append((pos, nums))
    if not parsed:
        raise ValueError(f"{path}: no rows of numbers")
    common = Counter(p for p, _ in parsed).most_common(1)[0][0]
    # Tektronix: the settings columns also hold numbers on the first rows;
    # the data columns are the ones every row has.
    t, chans = [], [[] for _ in common[1:]]
    for pos, nums in parsed:
        if not set(common) <= set(pos):
            continue
        t.append(nums[common[0]])
        for k, i in enumerate(common[1:]):
            chans[k].append(nums[i])
    return t, chans


def edges(t, v, vl=VL, vh=VH, mid=MID):
    """[(time, +1 rising / -1 falling)] with hysteresis between vl and vh."""
    out, state, last_mid = [], None, None
    for i in range(len(v)):
        x = v[i]
        if i and (v[i - 1] - mid) * (x - mid) <= 0 and v[i - 1] != x:
            frac = (mid - v[i - 1]) / (x - v[i - 1])
            last_mid = t[i - 1] + frac * (t[i] - t[i - 1])
        if x >= vh and state != 1:
            if state == 0 and last_mid is not None:
                out.append((last_mid, 1))
            state = 1
        elif x <= vl and state != 0:
            if state == 1 and last_mid is not None:
                out.append((last_mid, -1))
            state = 0
    return out


def _span(vals):
    def r(x):
        x = float(x)
        return x if x.is_integer() else float(f"{x:.10g}")
    return {"n": len(vals), "min": r(min(vals)) if vals else None,
            "max": r(max(vals)) if vals else None}


def _mean_period(e):
    rises = [tt for tt, d in e if d > 0]
    if len(rises) < 2:
        return None
    return (rises[-1] - rises[0]) / (len(rises) - 1)


def compute(t, chans, spec):
    """The value list for one measurement spec (see the module doc)."""
    def ch(key):
        return chans[spec.get(key, 1) - 1]
    vl, vh, mid = spec.get("vl", VL), spec.get("vh", VH), spec.get("mid", MID)
    stat = spec["stat"]
    if stat == "mean_v":
        v = ch("ch")
        return [sum(v) / len(v)]
    if stat == "sine_freq":
        v = ch("ch")
        m = sum(v) / len(v)
        amp = max(abs(x - m) for x in v)
        e = edges(t, v, m - 0.3 * amp, m + 0.3 * amp, m)
        p = _mean_period(e)
        return [1 / p] if p else []
    e = edges(t, ch("ch"), vl, vh, mid)
    if stat == "edge_times_ns":
        return [tt * 1e9 for tt, _ in e]
    if stat in ("freq", "period_ns"):
        p = _mean_period(e)
        if not p:
            return []
        return [1 / p] if stat == "freq" else [p * 1e9]
    if stat == "duty":
        out = []
        for (t0, d0), (t1, _), (t2, d2) in zip(e, e[1:], e[2:]):
            if d0 > 0 and d2 > 0:
                out.append(100 * (t1 - t0) / (t2 - t0))
        return out
    if stat == "grid_resid_ns":
        nom = spec["nominal_ns"] * 1e-9
        falls = [tt for tt, d in e if d < 0]
        if not falls:
            return []
        t0 = falls[0]
        return [abs((tt - t0) - round((tt - t0) / nom) * nom) * 1e9 for tt, _ in e]
    if stat == "per_frame":
        frame = edges(t, ch("ch2"), vl, vh, mid)
        fr = [tt for tt, d in frame if d > 0]
        rises = [tt for tt, d in e if d > 0]
        return [sum(1 for r in rises if a <= r < b) for a, b in zip(fr, fr[1:])]
    if stat == "sync_falling":
        data = edges(t, ch("ch2"), vl, vh, mid)
        ok = n = 0
        for td, _ in data:
            before = [d for tt, d in e if tt <= td]
            if before:
                n += 1
                ok += before[-1] < 0
        return [100 * ok / n] if n else []
    if stat == "delay_ns":
        out2 = edges(t, ch("ch2"), vl, vh, mid)
        rises = [tt for tt, d in out2 if d > 0]
        vals = []
        for tt, d in e:
            if d < 0:
                nxt = [r for r in rises if r >= tt]
                if nxt and (not spec.get("max_ns") or (nxt[0] - tt) * 1e9 <= spec["max_ns"]):
                    vals.append((nxt[0] - tt) * 1e9)
        return vals
    if stat == "ring":
        v = ch("ch")
        crossings = [i for i in range(1, len(v)) if (v[i - 1] - mid) * (v[i] - mid) < 0]
        times = [t[i] for i in crossings]
        clean = [tt for tt, _ in e]
        extra = 0
        for a, b in zip([t[0]] + clean, clean + [t[-1]]):
            k = sum(1 for x in times if a < x < b)
            extra += max(0, k - 1)
        return [extra]
    widths = [(d0, (t1 - t0) * 1e9) for (t0, d0), (t1, _) in zip(e, e[1:])]  # d0 > 0: high
    if stat == "pulses_ns":
        lvl = 1 if spec.get("level", 1) else -1
        lo, hi = spec.get("lo_ns", 0), spec.get("hi_ns", math.inf)
        return [w for d, w in widths if d == lvl and lo <= w <= hi]
    if stat == "ws2812":
        split, cls = spec.get("split_ns", 550), spec["class"]
        out, prev = [], None
        for d, w in widths:
            if d > 0:
                prev = "0" if w < split else "1"
                if cls == f"T{prev}H":
                    out.append(w)
            else:
                if w < 5000 and prev is not None and cls == f"T{prev}L":
                    out.append(w)
                prev = None
        return out
    if stat == "bitrate":
        bit_ns = 1e9 / spec["nominal"]
        tot_ns = bits = 0
        for _, w in widths:
            k = round(w / bit_ns)
            if 1 <= k <= spec.get("max_units", 10):
                tot_ns += w
                bits += k
        return [bits / tot_ns * 1e9] if bits else []
    raise ValueError(f"unknown stat {stat!r}")


def measure(path, spec):
    t, chans = load(path)
    return _span(compute(t, chans, spec))


def sample_interval(path):
    t, _ = load(path)
    return (t[-1] - t[0]) / (len(t) - 1) if len(t) > 1 else None


def write(path, t, chans, names=None):
    """Write a CSV in the plain layout (time, ch1, ...): for tests and the
    sim rehearsal, which writes what the scope would see from the model."""
    names = names or [f"CH{k + 1}" for k in range(len(chans))]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["TIME"] + list(names))
        for i, tt in enumerate(t):
            w.writerow([f"{tt:.12g}"] + [f"{c[i]:.4g}" for c in chans])


def square(edge_times, levels, t0, t1, dt, rise=1e-9, hi=3.3):
    """Sample a logic signal with linear edges: what a scope records.
    edge_times: sorted times of level changes; levels: level after each."""
    t, v = [], []
    k, lvl = 0, levels[0] ^ 1 if levels else 0
    n = int(round((t1 - t0) / dt))
    for i in range(n + 1):
        tt = t0 + i * dt
        while k < len(edge_times) and edge_times[k] + rise <= tt:
            lvl = levels[k]
            k += 1
        if k < len(edge_times) and edge_times[k] <= tt:
            f = (tt - edge_times[k]) / rise
            x = (levels[k] * f + (1 - levels[k]) * (1 - f)) if levels[k] != lvl else lvl
        else:
            x = lvl
        t.append(tt)
        v.append(x * hi)
    return t, v


FILENAME = re.compile(r"^lab-(\d{8})-([A-Z])(\d+)-([a-z0-9-]+)\.(png|csv|jpg|bmp)$", re.I)
