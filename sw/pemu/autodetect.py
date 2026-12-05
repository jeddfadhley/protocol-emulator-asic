"""What is this wire? Protocol autodetect, decoder auto-load, and VCD export.

Connect an unknown signal to ui_in[1] (and, for a two-wire bus, ui_in[2]).
PEMU records it edge by edge with `record.pasm` (engine 0 -> packet RAM by
DMA, every interval exact to the engine tick; two wires use both engines,
started on the same clock so their timelines line up). The host then:

1. classifies the recording. Every protocol has a *fitter* that tries to
   explain the recording as that protocol: it estimates the timing (bit
   time, unit, tick...), slices the edges into bits and frames, and checks
   the protocol's own redundancy (stop bits, parity, NEC's inverted bytes,
   SENT's CRC-4, DShot's checksum, 1-Wire slot shapes, the Ethernet SFD,
   I2C START/STOP...). Its score is the fraction of the recorded edges that
   land inside frames that pass those checks. The highest score wins; any
   other protocol within 0.05 of it is reported as an ambiguity.
2. loads the matching decoder program from sw/programs/ into engine 0,
   configured from the measured parameters (CLKDIV from the bit time,
   timeouts, sampling point...), and
3. decodes the live traffic that follows.

    det = await what_is_this_wire(b, wait_capture, wait_live)
    print(report(det))

Decoders loaded on the chip:   UART 8N1/8N2 -> uart_rx, DMX512 -> dmx_rx,
S.BUS -> sbus_rx, NEC IR -> nec_ir, SENT -> sent_rx (+ host CRC),
IrDA SIR -> irda_rx, DShot/WS2812 -> pulse_bits (new), Manchester with an
Ethernet-style preamble/SFD -> eth_rx (at CLKDIV = bit/5 - 1).
Decoded by the host from a fresh live recording (no receiver program for
them on the chip): UART with parity or inverted 8N1, PWM/servo, 1-Wire,
I2C and SPI (two wires).

`to_vcd()` writes any recording as a VCD file for PulseView or GTKWave:
PEMU as a logic analyser.
"""

import bisect
import os
from dataclasses import dataclass, field

from .asm import assemble_file
from .host import EngineConfig

PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "programs")

SIG_IN = 9          # ui_in[1]: the unknown wire (as record/replay)
SIG_IN2 = 10        # ui_in[2]: the second wire of a two-wire bus
CLK_HZ = 50e6
MIN_GAP = 6         # record.pasm needs edges at least 6 ticks apart
AMBIGUOUS = 0.05    # scores this close to the winner are reported
MIN_SCORE = 0.6     # below this: "unknown"


def program(name):
    return assemble_file(os.path.join(PROGRAMS, name + ".pasm"))


def _median(v):
    v = sorted(v)
    if not v:
        return 0
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


# ======================================================================
# Recordings
# ======================================================================

class Recording:
    """One wire as record.pasm saw it. `intervals` are in engine ticks;
    the first is from the start of the recording to the first edge (the
    idle level, partial). Times below are in clocks from the start."""

    def __init__(self, level0, intervals, clkdiv=0, end=None, clk_hz=CLK_HZ, name="sig"):
        self.level0, self.intervals = level0 & 1, list(intervals)
        self.clkdiv, self.tick, self.clk_hz, self.name = clkdiv, clkdiv + 1, clk_hz, name
        t, times = 0, []
        for v in self.intervals:
            t += v * self.tick
            times.append(t)
        self.times = times
        last = times[-1] if times else 0
        self.end = max(end if end is not None else last, last)

    @classmethod
    def from_words(cls, words, clkdiv=0, **kw):
        """From the packet RAM words record.pasm wrote (word 0 = level)."""
        return cls(words[0] & 1, words[1:], clkdiv, **kw)

    def __len__(self):
        return len(self.times)

    def after(self, i):
        """The level after edge i."""
        return self.level0 ^ ((i + 1) & 1)

    def level_at(self, t):
        return self.level0 ^ (bisect.bisect_right(self.times, t) & 1)

    def runs(self):
        """(level, start, length) of every complete run between two edges;
        run k lies between edges k and k + 1."""
        t = self.times
        return [(self.after(k), t[k], t[k + 1] - t[k]) for k in range(len(t) - 1)]

    def ns(self, clocks):
        return clocks * 1e9 / self.clk_hz


# ======================================================================
# Fits
# ======================================================================

@dataclass
class Fit:
    protocol: str
    score: float
    params: dict
    data: list
    notes: list = field(default_factory=list)


@dataclass
class Detection:
    protocol: str
    score: float
    params: dict
    data: list
    alternatives: list           # [(protocol, score)] of the other fits, best first
    ambiguous: bool
    notes: list
    recordings: list
    live: object = None          # what the auto-loaded decoder produced
    decoder: str = ""            # the program (or "host") that decoded it


def _score(mask, unit_edges):
    """Fraction of edges explained. Unexplained edges at the very start or
    end (a frame cut by the recording window) are excused, up to one
    unit's worth in total. Fewer than 12 explained edges is no evidence."""
    n = len(mask)
    if sum(mask) < 12:
        return 0.0
    lead = next((k for k, m in enumerate(mask) if m), n)
    tail = next((k for k, m in enumerate(reversed(mask)) if m), n)
    excused = min(lead + tail, unit_edges)
    return sum(mask) / max(1, n - excused)


def _parity_even(v):
    return bin(v).count("1") & 1          # the bit that makes the count even


STD_BAUDS = [300, 600, 1200, 2400, 4800, 9600, 14400, 19200, 28800, 31250, 38400, 57600,
             76800, 100000, 115200, 230400, 250000, 460800, 500000, 921600, 1000000,
             1500000, 2000000, 3000000]


def std_baud(baud, tol=0.025):
    best = min(STD_BAUDS, key=lambda s: abs(baud / s - 1))
    return best if abs(baud / best - 1) <= tol else None


# ----- asynchronous serial: UART, DMX512, S.BUS -----

def _uart_parse(rec, inv, T):
    act = 1 if inv else 0
    t, n = rec.times, len(rec.times)
    frames, breaks = [], []
    i = 0
    while i < n:
        if rec.after(i) != act:
            i += 1
            continue
        t0 = t[i]
        run = (t[i + 1] if i + 1 < n else rec.end) - t0
        if run > 10.5 * T:
            if i + 1 < n:
                breaks.append(dict(t0=t0, length=run, i0=i))
            i += 2
            continue
        if t0 + 10.6 * T > rec.end:
            break                                    # cut by the window
        bits = [rec.level_at(t0 + (k + 0.5) * T) ^ inv for k in range(11)]
        j = i + 1
        while j < n and t[j] < t0 + 9.5 * T:
            j += 1
        frames.append(dict(t0=t0, i0=i, i1=j, bits=bits))
        i = j
    return frames, breaks


def _uart_refine(rec, frames, T0):
    num = den = 0.0
    for f in frames:
        for m in range(f["i0"] + 1, f["i1"]):
            dt = rec.times[m] - f["t0"]
            k = round(dt / T0)
            if k >= 1 and abs(dt / T0 - k) < 0.3:
                num += k * dt
                den += k * k
    return num / den if den else T0


def _uart_eval(rec, inv, T):
    frames, breaks = _uart_parse(rec, inv, T)
    t, n = rec.times, len(rec.times)
    best = None
    for framing in ("N", "E", "O"):
        span = 10 if framing == "N" else 11
        mask = [False] * n
        ok = []
        for f in frames:
            b = f["bits"]
            data = sum(b[1 + k] << k for k in range(8))
            if b[0] != 0:
                continue
            if framing == "N" and b[9] != 1:
                continue
            if framing == "E" and (b[9] != _parity_even(data) or b[10] != 1):
                continue
            if framing == "O" and (b[9] != 1 - _parity_even(data) or b[10] != 1):
                continue
            m, edges = f["i0"], []
            while m < n and t[m] - f["t0"] < (span - 0.4) * T:
                edges.append(m)
                m += 1
            tol = max(0.15, 2.0 * rec.tick / T)
            if not all(abs((t[e] - f["t0"]) / T - round((t[e] - f["t0"]) / T)) < tol
                       for e in edges):
                continue
            for e in edges:
                mask[e] = True
            ok.append(dict(f, data=data))
        plain = _score(mask, 12)
        for br in breaks:
            mask[br["i0"]] = True
            if br["i0"] + 1 < n:
                mask[br["i0"] + 1] = True
        cand = (len(ok), _score(mask, 12), framing, ok, plain)
        if best is None or cand[0] > best[0]:
            best = cand
        if framing == "N":
            n_counts = {"N": len(ok)}
        else:
            n_counts[framing] = len(ok)
    count, score, framing, ok, plain = best
    alts = [f for f, c in n_counts.items() if f != framing and c == count and count]
    return dict(score=score, plain=plain, framing=framing, frames=ok, breaks=breaks, T=T, inv=inv,
                framing_alts=alts)


def fit_serial(rec):
    """Asynchronous serial in all its forms: UART (any bit time, either idle
    level, 8 data bits, no/even/odd parity, 1 or 2 stop bits), DMX512
    (UART 8N2 with breaks) and S.BUS (inverted 8E2, frames from 0x0F)."""
    runs = [r[2] for r in rec.runs()]
    if len(runs) < 8:
        return None
    m = min(runs)
    T0 = _median([r for r in runs if r <= 1.5 * m])
    best = None
    for inv in (0, 1):
        for T in (T0, T0 / 2):
            if T < MIN_GAP * rec.tick - 0.5:
                continue
            frames, _ = _uart_parse(rec, inv, T)
            T1 = _uart_refine(rec, frames, T)
            r = _uart_eval(rec, inv, T1)
            # the recording starts on the idle level, unless it starts mid-frame
            r["key"] = r["score"] + (0.03 if rec.level0 == 1 - inv else 0)
            if best is None or r["key"] > best["key"]:
                best = r
    if best is None or len(best["frames"]) < 2:
        return None
    T, inv, frames, framing = best["T"], best["inv"], best["frames"], best["framing"]
    span = 10 if framing == "N" else 11
    # Plausibility: in real serial data both line levels have single-bit
    # runs somewhere. An "explanation" in which one level never lasts less
    # than 1.6 bits (bytes that are nearly all 0xFF, say) only means the
    # edges happen to sit on some grid; it is down-weighted.
    shortest = {0: [], 1: []}
    for lvl, _, L in rec.runs():
        shortest[lvl].append(L)
    degenerate = any(not v or min(v) > 1.6 * T for v in shortest.values())
    if degenerate:
        best["score"] *= 0.5
        best["plain"] *= 0.5
    gaps = [(g["t0"] - f["t0"]) / T - (span - 1) for f, g in zip(frames, frames[1:])
            if g["t0"] - f["t0"] < (span + 4) * T]
    stop = None if not gaps else (2 if min(gaps) >= 1.75 else 1)
    baud = rec.clk_hz / T
    params = dict(bit_clocks=T, baud=baud, std_baud=std_baud(baud), idle_level=1 - inv,
                  inverted=bool(inv), data_bits=8, parity=framing,
                  stop_bits=stop, framing=f"8{framing}{stop or 1}")
    notes = []
    if best["framing_alts"]:
        notes.append("framing also consistent with 8%s: every parity bit matched "
                     "(too few frames to tell)" % "/8".join(best["framing_alts"]))
    long_breaks = [br for br in best["breaks"] if br["length"] >= 20 * T]
    data = [f["data"] for f in frames]
    spacing = _median([(g["t0"] - f["t0"]) / T for f, g in zip(frames, frames[1:])])
    if long_breaks and not inv and framing == "N" and len(frames) >= 2 * len(long_breaks) \
            and spacing <= 14:
        # DMX512 (a console sends its slots nearly back to back)
        # break, mark-after-break, start code + slots
        groups, cur = [], None
        events = sorted([(br["t0"], "brk", None) for br in long_breaks]
                        + [(f["t0"], "slot", f["data"]) for f in frames])
        complete = []
        for _, kind, v in events:
            if kind == "brk":
                if cur is not None:
                    complete.append(cur)
                cur = []
            elif cur is not None:
                cur.append(v)
        groups = complete
        params.update(break_clocks=min(br["length"] for br in long_breaks),
                      channels=max((len(g) - 1 for g in groups), default=None),
                      start_code=groups[0][0] if groups and groups[0] else None)
        return Fit("DMX512", best["score"], params, [g[1:] for g in groups if g], notes)
    if inv and framing == "E":
        # S.BUS: 100 kbaud inverted 8E2; frames of 25 bytes from 0x0F after a gap
        starts = [k for k, f in enumerate(frames)
                  if f["data"] == 0x0F and (k == 0 or frames[k]["t0"] - frames[k - 1]["t0"] > 20 * T)]
        if starts:
            params.update(frame_header=0x0F)
            seg = data[starts[0]:starts[0] + 25]
            return Fit("S.BUS", best["plain"], params, [seg], notes)
    if best["breaks"]:
        notes.append(f"{len(best['breaks'])} low periods longer than a frame (breaks?) "
                     "are not explained")
    return Fit("UART", best["plain"], params, data, notes)


# ----- NEC infrared -----

def fit_nec(rec):
    """NEC IR (as an IR receiver module outputs it: low during bursts)."""
    runs = rec.runs()
    lows = [L for lvl, _, L in runs if lvl == 0]
    if len(lows) < 10 or rec.level0 != 1:
        return None
    m = min(lows)
    u = _median([L for L in lows if L <= 2 * m])
    n = len(rec)
    mask = [False] * n
    items, units = [], []
    k = 0
    while k < len(runs):
        lvl, _, L = runs[k]
        if lvl == 0 and 13 * u <= L <= 19 * u and k + 1 < len(runs):
            H = runs[k + 1][2]
            if 6.5 * u <= H <= 9.5 * u:
                bits, kk, ok = [], k + 2, True
                for _ in range(32):
                    if kk + 1 >= len(runs):
                        ok = False
                        break
                    lo, hi = runs[kk][2], runs[kk + 1][2]
                    if not 0.5 * u <= lo <= 1.6 * u:
                        ok = False
                        break
                    if 0.5 * u <= hi <= 1.7 * u:
                        bits.append(0)
                    elif 2.3 * u <= hi <= 3.8 * u:
                        bits.append(1)
                    else:
                        ok = False
                        break
                    kk += 2
                if ok and kk < len(runs) and runs[kk][0] == 0 and 0.5 * u <= runs[kk][2] <= 1.6 * u:
                    w = sum(b << i for i, b in enumerate(bits))
                    a, na, c, nc = w & 255, w >> 8 & 255, w >> 16 & 255, w >> 24 & 255
                    if c ^ nc == 0xFF:
                        items.append(("frame", a, c) if a ^ na == 0xFF else ("frame16", a | na << 8, c))
                        units.append(sum(r[2] for r in runs[k:kk + 1])
                                     / (25 + sum(4 if b else 2 for b in bits)))
                        for e in range(k, kk + 2):
                            mask[e] = True
                        k = kk + 1
                        continue
            elif 3 * u <= H <= 5 * u and k + 2 < len(runs) and 0.5 * u <= runs[k + 2][2] <= 1.6 * u:
                items.append(("repeat",))
                for e in range(k, k + 4):
                    mask[e] = True
                k += 3
                continue
        k += 1
    if not items:
        return None
    unit = _median(units) if units else u
    params = dict(unit_clocks=unit, unit_us=rec.ns(unit) / 1000,
                  carrier="38 kHz (removed by the receiver module)")
    return Fit("NEC IR", _score(mask, 70), params, items)


# ----- SENT (SAE J2716) -----

def _sent_frames(intervals, tol=0.3):
    """Like more.sent.decode, with the index of each frame's sync interval."""
    from .more.sent import NIBBLE_BASE, SYNC_TICKS, crc4
    out, i = [], 0
    while i + 9 <= len(intervals):
        tick = intervals[i] / SYNC_TICKS
        ticks = [v / tick for v in intervals[i + 1:i + 9]] if tick else []
        whole = [round(x) for x in ticks]
        if tick and all(NIBBLE_BASE <= w <= NIBBLE_BASE + 15 and abs(x - w) <= tol
                        for x, w in zip(ticks, whole)):
            nib = [w - NIBBLE_BASE for w in whole]
            out.append(dict(i=i, status=nib[0], data=nib[1:7], crc=nib[7],
                            crc_ok=crc4(nib[1:7]) == nib[7], tick=tick))
            i += 9
        else:
            i += 1
    return out


def fit_sent(rec):
    t, n = rec.times, len(rec)
    falls = [k for k in range(n) if rec.after(k) == 0]
    if len(falls) < 10 or rec.level0 != 1:
        return None
    ft = [t[k] for k in falls]
    ints = [b - a for a, b in zip(ft, ft[1:])]
    frames = [f for f in _sent_frames(ints) if f["crc_ok"]]
    if not frames:
        return None
    spans = []
    for f, g in zip(frames, frames[1:] + [None]):
        hi = f["i"] + 9
        if g is not None and g["i"] == hi + 1:
            hi += 1                                  # a pause pulse between frames
        spans.append((ft[f["i"]], ft[hi]))
    mask = [any(a <= x <= b for a, b in spans) for x in t]
    tick = _median([f["tick"] for f in frames])
    params = dict(tick_clocks=tick, tick_us=rec.ns(tick) / 1000,
                  low_clocks=_median([t[k + 1] - t[k] for k in falls if k + 1 < n]))
    data = [(f["status"], tuple(f["data"]), f["crc_ok"]) for f in frames]
    return Fit("SENT", _score(mask, 20), params, data)


# ----- IrDA SIR -----

def fit_irda(rec):
    t, n = rec.times, len(rec)
    falls = [k for k in range(n - 1) if rec.after(k) == 0]
    if len(falls) < 8 or rec.level0 != 1:
        return None
    widths = [t[k + 1] - t[k] for k in falls]
    w = _median(widths)
    ft = [t[k] for k in falls]
    d = [b - a for a, b in zip(ft, ft[1:])]
    T0 = _median([x for x in d if x <= 1.5 * min(d)])
    if not 0.02 <= w / T0 <= 0.3:
        return None

    def parse(T):
        frames, j = [], 0
        while j < len(ft):
            t0, zeros, members, bad, jj = ft[j], set(), [j], False, j + 1
            while jj < len(ft) and ft[jj] < t0 + 9.5 * T:
                x = (ft[jj] - t0) / T
                k = round(x)
                if abs(x - k) < 0.2 and 1 <= k <= 9:
                    zeros.add(k)
                    members.append(jj)
                else:
                    bad = True
                jj += 1
            done = t0 + 9.5 * T <= rec.end
            frames.append(dict(t0=t0, zeros=zeros, members=members, ok=done and not bad
                               and 9 not in zeros, done=done))
            j = jj
        return frames

    frames = parse(T0)
    num = den = 0.0
    for f in frames:
        for j in f["members"][1:]:
            dt = ft[j] - f["t0"]
            k = round(dt / T0)
            num, den = num + k * dt, den + k * k
    T = num / den if den else T0
    frames = parse(T)
    mask = [False] * n
    for f in frames:
        if f["ok"]:
            for j in f["members"]:
                if abs(widths[j] - w) <= max(1.5 * rec.tick, 0.25 * w):
                    mask[falls[j]] = mask[falls[j] + 1] = True
    data = [sum(1 << (k - 1) for k in range(1, 9) if k not in f["zeros"])
            for f in frames if f["ok"]]
    if not data:
        return None
    params = dict(bit_clocks=T, baud=rec.clk_hz / T, std_baud=std_baud(rec.clk_hz / T),
                  pulse_clocks=w, pulse_fraction=w / T)
    return Fit("IrDA SIR", _score(mask, 20), params, data)


# ----- pulse-width codes: DShot, WS2812 -----

def _pulse_bursts(rec):
    t, n = rec.times, len(rec)
    rises = [k for k in range(n) if rec.after(k) == 1]
    if len(rises) < 8:
        return None
    rt = [t[k] for k in rises]
    P_all = [b - a for a, b in zip(rt, rt[1:])]
    Pm = _median(P_all)
    G = 1.6 * Pm
    bursts, cur = [], [0]
    for j in range(1, len(rises)):
        if rt[j] - rt[j - 1] > G:
            bursts.append(cur)
            cur = []
        cur.append(j)
    bursts.append(cur)
    out = []
    for bi, br in enumerate(bursts):
        idx = [rises[j] for j in br]
        highs = [t[k + 1] - t[k] if k + 1 < n else None for k in idx]
        per = [rt[b] - rt[a] for a, b in zip(br, br[1:])]
        Pb = _median(per) if per else Pm
        steady = all(abs(p - Pb) <= 0.12 * Pb for p in per)
        before = rt[br[0]] - (t[idx[0] - 1] if idx[0] > 0 else 0)
        last = idx[-1] + 1
        after = (t[last + 1] if last + 1 < n else rec.end) - (t[last] if last < n else rec.end)
        complete = (bi > 0 or before >= G - Pm or idx[0] == 0) and last < n and after >= G - Pm \
            and all(h is not None for h in highs)
        out.append(dict(edges=list(range(idx[0], min(last + 1, n))), highs=highs, P=Pb,
                        steady=steady, complete=complete))
    return out, Pm


def fit_pulse_code(rec):
    """DShot (16-bit frames, checksum) and WS2812 (24 bits per LED)."""
    from .more.dshot import dshot_crc
    if rec.level0 != 0:
        return None
    r = _pulse_bursts(rec)
    if r is None:
        return None
    bursts, Pm = r
    full = [b for b in bursts if b["complete"] and b["steady"] and len(b["highs"]) >= 8]
    if not full:
        return None
    for b in full:
        b["bits"] = [int(h > 0.5 * b["P"]) for h in b["highs"]]
    h0 = [h / b["P"] for b in full for h, x in zip(b["highs"], b["bits"]) if not x]
    h1 = [h / b["P"] for b in full for h, x in zip(b["highs"], b["bits"]) if x]
    d0, d1 = (_median(h0) if h0 else None), (_median(h1) if h1 else None)
    ok_shape = all(abs(h / b["P"] - (d1 if x else d0)) <= 0.08
                   for b in full for h, x in zip(b["highs"], b["bits"]))
    if not ok_shape:
        return None

    def words(b):
        return sum(x << (len(b["bits"]) - 1 - k) for k, x in enumerate(b["bits"]))

    mask = [False] * len(rec)
    dshot = [b for b in full if len(b["bits"]) == 16 and dshot_crc(words(b) >> 4) == words(b) & 15]
    P = _median([b["P"] for b in full])
    params = dict(bit_clocks=P, bitrate=rec.clk_hz / P, t0h_fraction=d0, t1h_fraction=d1,
                  t0h_ns=rec.ns(d0 * P) if d0 else None, t1h_ns=rec.ns(d1 * P) if d1 else None)
    if len(dshot) >= max(1, 0.8 * len(full)):
        for b in dshot:
            for e in b["edges"]:
                mask[e] = True
        tail = bursts[-1]
        if not tail["complete"] and tail["steady"]:
            for e in tail["edges"]:
                mask[e] = True
        nominal = min((150e3, 300e3, 600e3, 1200e3), key=lambda x: abs(params["bitrate"] / x - 1))
        params["variant"] = "DShot%d" % (nominal / 1000) \
            if abs(params["bitrate"] / nominal - 1) < 0.05 else None
        data = [(words(b) >> 5, words(b) >> 4 & 1) for b in dshot]
        return Fit("DShot", _score(mask, 34), params, data)
    ws = [b for b in full if len(b["bits"]) % 8 == 0]
    if len(ws) >= max(1, 0.8 * len(full)):
        for b in ws:
            for e in b["edges"]:
                mask[e] = True
        tail = bursts[-1]
        if not tail["complete"] and tail["steady"]:
            for e in tail["edges"]:
                mask[e] = True
        frames = [[sum(b["bits"][8 * i + k] << (7 - k) for k in range(8))
                   for i in range(len(b["bits"]) // 8)] for b in ws]
        lengths = {len(b["bits"]) for b in ws}
        params["bits_per_frame"] = sorted(lengths)
        params["leds"] = [x // 24 for x in sorted(lengths)] if all(x % 24 == 0 for x in lengths) else None
        return Fit("WS2812", _score(mask, 50), params, frames)
    return None


# ----- PWM / servo -----

def fit_pwm(rec):
    t, n = rec.times, len(rec)
    rises = [k for k in range(n) if rec.after(k) == 1]
    if len(rises) < 6:
        return None
    rt = [t[k] for k in rises]
    per = [b - a for a, b in zip(rt, rt[1:])]
    P = _median(per)
    tol = max(1.5 * rec.tick, 0.01 * P)
    good = sum(abs(p - P) <= tol for p in per)
    if good < 0.95 * len(per) or max(per) > 1.5 * P:
        return None
    highs = [t[k + 1] - t[k] for k in rises if k + 1 < n]
    ms = rec.ns(P) / 1e6
    hi_ms = [rec.ns(h) / 1e6 for h in highs]
    servo = 2.5 <= ms <= 30 and all(0.4 <= h <= 2.6 for h in hi_ms)
    params = dict(period_clocks=P, freq_hz=rec.clk_hz / P,
                  duty_min=min(highs) / P, duty_max=max(highs) / P, servo=servo)
    mask = [True] * n
    return Fit("Servo PWM" if servo else "PWM", good / len(per) * _score(mask, 2), params, highs)


# ----- 1-Wire -----

def fit_onewire(rec):
    t, n = rec.times, len(rec)
    if rec.level0 != 1:
        return None
    lows = [(k, t[k + 1] - t[k]) for k in range(n - 1) if rec.after(k) == 0]
    if len(lows) < 10:
        return None
    R = max(w for _, w in lows)
    if R < 4 * _median([w for _, w in lows]):
        return None
    resets = {k for k, w in lows if w >= 0.5 * R}
    groups, cur = [], None
    for k, w in lows:
        if k in resets:
            if cur is not None:
                groups.append(cur)
            cur = dict(reset=k, presence=None, slots=[])
        elif cur is not None:
            rel = t[k] - t[cur["reset"] + 1]
            if cur["presence"] is None and not cur["slots"] and rel < 0.15 * R \
                    and 0.1 * R <= w <= 0.55 * R:
                cur["presence"] = k
            else:
                cur["slots"].append((k, w))
    if cur is not None:
        cur["last"] = True
        groups.append(cur)
    fall_d = [t[b[0]] - t[a[0]] for g in groups for a, b in zip(g["slots"], g["slots"][1:])]
    if not fall_d:
        return None
    S = _median([d for d in fall_d if d <= 1.5 * min(fall_d)])
    mask = [False] * n
    data = []
    for g in groups:
        bits, ok = [], True
        for k, w in g["slots"]:
            if w < 0.35 * S:
                bits.append(1)
            elif 0.5 * S <= w <= 1.05 * S:
                bits.append(0)
            else:
                ok = False
        for a, b in zip(g["slots"], g["slots"][1:]):
            if t[b[0]] - t[a[0]] < 0.85 * S:
                ok = False
        if not g.get("last") and len(bits) % 8:
            ok = False
        if not ok:
            continue
        for k in [g["reset"]] + ([g["presence"]] if g["presence"] is not None else []) \
                + [k for k, _ in g["slots"]]:
            mask[k] = mask[k + 1] = True
        data.append([sum(bits[8 * i + j] << j for j in range(8)) for i in range(len(bits) // 8)])
    if not any(data):
        return None
    params = dict(slot_clocks=S, reset_clocks=R, slot_us=rec.ns(S) / 1000,
                  reset_us=rec.ns(R) / 1000,
                  presence=any(g["presence"] is not None for g in groups))
    return Fit("1-Wire", _score(mask, 18), params, data)


# ----- Manchester (10BASE-T-like) -----

SFD_BITS = [1, 0, 1, 0, 1, 0, 1, 1]


def fit_manchester(rec):
    t, n = rec.times, len(rec)
    runs = rec.runs()
    if len(runs) < 16:
        return None
    m = min(r[2] for r in runs)
    h = _median([r[2] for r in runs if r[2] <= 1.5 * m])
    T = 2 * h
    bursts, cur = [], [0]
    for k in range(1, n):
        if t[k] - t[k - 1] > 2.6 * h:
            bursts.append(cur)
            cur = []
        cur.append(k)
    bursts.append(cur)
    mask = [False] * n
    frames, conv, spans = [], None, []
    for br in bursts:
        if len(br) < 8:
            continue
        lens = [t[b] - t[a] for a, b in zip(br, br[1:])]
        if not all(0.6 * h <= x <= 1.4 * h or 1.6 * h <= x <= 2.4 * h for x in lens):
            continue
        best = None
        for s in (0, 1):
            mid, bits, used, j = t[br[s]], [rec.after(br[s])], {br[s]}, s + 1
            mids_s = {br[s]}
            while j < len(br):
                e = br[j]
                if t[e] < mid + 0.75 * T:
                    if abs(t[e] - mid - h) <= 0.25 * T:
                        used.add(e)
                        j += 1
                        continue
                    break
                if t[e] <= mid + 1.25 * T:
                    mid = t[e]
                    bits.append(rec.after(e))
                    used.add(e)
                    mids_s.add(e)
                    j += 1
                    continue
                break
            if s == 1 and abs(t[br[1]] - t[br[0]] - h) <= 0.25 * T:
                used.add(br[0])
            if best is None or len(used) > len(best[1]):
                best = (bits, used, mids_s)
        bits, used, mid_edges = best
        for e in used:
            mask[e] = True
        mids = [t[e] for e in sorted(used) if e in mid_edges]
        if len(mids) >= 2:
            spans.append((mids[-1] - mids[0], len(mids) - 1))
        for c, bb in (("IEEE 802.3", bits), ("G.E. Thomas", [1 - b for b in bits])):
            for i in range(len(bb) - 7):
                if bb[i:i + 8] == SFD_BITS:
                    conv = conv or c
                    pay = bb[i + 8:]
                    frames.append([sum(pay[8 * q + k] << k for k in range(8))
                                   for q in range(len(pay) // 8)])
                    break
            else:
                continue
            break
    if not any(mask):
        return None
    if spans:
        T = sum(a for a, _ in spans) / sum(k for _, k in spans)
    params = dict(bit_clocks=T, bitrate=rec.clk_hz / T, convention=conv,
                  sfd=bool(frames))
    return Fit("Manchester" + (" (Ethernet-style framing)" if frames else ""),
               _score(mask, 20), params, frames)


FITTERS = [fit_serial, fit_nec, fit_sent, fit_irda, fit_pulse_code, fit_pwm, fit_onewire,
           fit_manchester]


# When two fits explain the recording equally well (within AMBIGUOUS), the
# one with more redundancy checked wins: a CRC or an inverted byte is much
# stronger evidence than a stop bit. Generic UART and PWM are last: almost
# any signal whose edges sit on one time grid is *also* a valid UART byte
# stream (at some baud rate, with "breaks"), which is reported as an
# ambiguity rather than hidden.
SPECIFICITY = ["SENT", "NEC IR", "DShot", "S.BUS", "1-Wire", "DMX512", "IrDA SIR",
               "Manchester (Ethernet-style framing)", "WS2812", "I2C", "SPI", "Servo PWM",
               "UART", "PWM", "Manchester"]


def _rank(f):
    return SPECIFICITY.index(f.protocol) if f.protocol in SPECIFICITY else len(SPECIFICITY)


def _decide(fits, recs):
    fits = sorted([f for f in fits if f], key=lambda f: -f.score)
    if fits:
        top = [f for f in fits if fits[0].score - f.score <= AMBIGUOUS]
        win = min(top, key=_rank)
        fits.remove(win)
        fits.insert(0, win)
    if not fits or fits[0].score < MIN_SCORE:
        return Detection("unknown", fits[0].score if fits else 0.0, {}, [],
                         [(f.protocol, round(f.score, 3)) for f in fits], False,
                         ["no protocol explains the recording"], recs)
    best = fits[0]
    alts = [(f.protocol, round(f.score, 3)) for f in fits[1:]]
    amb = any(abs(best.score - f.score) <= AMBIGUOUS for f in fits[1:])
    notes = list(best.notes)
    if amb:
        notes.append("ambiguous: " + ", ".join(f"{p} also fits ({s:.2f})" for p, s in alts
                                               if abs(best.score - s) <= AMBIGUOUS))
    return Detection(best.protocol, best.score, best.params, best.data, alts, amb, notes, recs)


def classify(rec):
    """Name the protocol on one recorded wire."""
    return _decide([f(rec) for f in FITTERS], [rec])


# ----- two wires: I2C and SPI -----

def _events(ra, rb):
    ev = [(t, 0, ra.after(k)) for k, t in enumerate(ra.times)] + \
         [(t, 1, rb.after(k)) for k, t in enumerate(rb.times)]
    return sorted(ev, key=lambda e: (e[0], e[1]))


def fit_i2c(ra, rb, clk):
    """clk = 0: wire a is SCL; 1: wire b."""
    if ra.level0 != 1 or rb.level0 != 1:
        return None
    ev = _events(ra, rb)
    lv = [1, 1]
    trans, cur, n = [], None, len(ev)
    mask = [False] * n
    for k, (_, w, v) in enumerate(ev):
        if w == clk:
            lv[w] = v
            if cur is not None:
                cur["edges"].append(k)
                if v == 1:
                    cur["bits"].append(lv[1 - clk])
            continue
        if lv[clk] == 1:                       # data edge while SCL is high
            if cur is not None and len(cur["bits"]) % 9 == 1:
                cur["bits"].pop()              # the SCL rise of the STOP/START itself
            if v == 0:                         # START (or repeated START)
                if cur is not None:
                    cur["end"] = "restart"
                    trans.append(cur)
                cur = dict(edges=[k], bits=[], end=None)
            elif cur is not None:              # STOP
                cur["edges"].append(k)
                cur["end"] = "stop"
                trans.append(cur)
                cur = None
        elif cur is not None:
            cur["edges"].append(k)
        lv[w] = v
    if cur is not None:
        trans.append(cur)
    data = []
    for tr in trans:
        b = tr["bits"]
        if tr["end"] and len(b) % 9:
            continue
        nbytes = len(b) // 9
        if not nbytes:
            continue
        by = [sum(b[9 * i + j] << (7 - j) for j in range(8)) for i in range(nbytes)]
        acks = [b[9 * i + 8] == 0 for i in range(nbytes)]
        for e in tr["edges"]:
            mask[e] = True
        data.append((by[0] >> 1, "read" if by[0] & 1 else "write", by[1:], acks))
    if not data:
        return None
    sc = ra if clk == 0 else rb
    rises = [t for k, t in enumerate(sc.times) if sc.after(k) == 1]
    per = _median([b - a for a, b in zip(rises, rises[1:])])
    params = dict(scl="a" if clk == 0 else "b", sda="b" if clk == 0 else "a",
                  scl_period_clocks=per, scl_hz=sc.clk_hz / per if per else None)
    return Fit("I2C", _score(mask, 20), params, data)


def fit_spi(ra, rb, clk):
    ck, dt = (ra, rb) if clk == 0 else (rb, ra)
    if len(ck) < 8:
        return None
    cpol = ck.level0
    ct = ck.times
    lead_t = [t for k, t in enumerate(ct) if ck.after(k) != cpol]
    trail_t = [t for k, t in enumerate(ct) if ck.after(k) == cpol]
    per = _median([b - a for a, b in zip(lead_t, lead_t[1:])])
    if not per:
        return None
    tol = max(1.5 * ck.tick, 0.1 * per)
    kinds = []                                 # where each data edge falls
    for t in dt.times:
        nl = min(lead_t, key=lambda x: abs(x - t))
        nt = min(trail_t, key=lambda x: abs(x - t)) if trail_t else 1e18
        if abs(nt - t) <= tol:
            kinds.append("trail")
        elif abs(nl - t) <= tol:
            kinds.append("lead")
        else:
            kinds.append("idle" if ck.level_at(t) == cpol else "active")
    # CPHA 0: data moves at the trailing edge or while the clock idles, and
    # is sampled on the leading edge; CPHA 1 the other way round. A data
    # edge in the wrong phase (an I2C START/STOP, say) is not SPI.
    v0 = sum(k in ("trail", "idle") for k in kinds)
    v1 = sum(k in ("lead", "active") for k in kinds)
    cpha = 0 if v0 >= v1 else 1
    bad = sum(k == ("active" if cpha == 0 else "idle") for k in kinds)
    sample = lead_t if cpha == 0 else trail_t
    frames, cur = [], [sample[0]] if sample else []
    for a, b in zip(sample, sample[1:]):
        if b - a > 4 * per:
            frames.append(cur)
            cur = []
        cur.append(b)
    if cur:
        frames.append(cur)
    data = []
    span_ok = []
    for f in frames:
        bits = [dt.level_at(t) for t in f]
        if len(bits) % 8:
            continue
        data.append([sum(bits[8 * i + j] << (7 - j) for j in range(8)) for i in range(len(bits) // 8)])
        span_ok.append((f[0] - per, f[-1] + per))
    if not data:
        return None
    ev = _events(ra, rb)
    mask = [any(a <= e[0] <= b for a, b in span_ok) for e in ev]
    if bad:
        mask = [False] * len(mask)
    params = dict(sck="a" if clk == 0 else "b", mosi="b" if clk == 0 else "a",
                  mode=cpol * 2 + cpha, sck_period_clocks=per, sck_hz=ck.clk_hz / per)
    return Fit("SPI", _score(mask, 20), params, data)


def classify2(ra, rb):
    """Name the bus on two recorded wires (I2C or SPI clock + data)."""
    return _decide([fit_i2c(ra, rb, 0), fit_i2c(ra, rb, 1), fit_spi(ra, rb, 0),
                    fit_spi(ra, rb, 1)], [ra, rb])


# ======================================================================
# On the chip: capture, classify, auto-load the decoder
# ======================================================================

def rec_cfg(pin, clkdiv):
    return EngineConfig(clkdiv=clkdiv, in_base=pin, autopush=True, push_thresh=16)


async def capture(b, wait, clkdiv=0, pins=(SIG_IN,), clk_hz=CLK_HZ):
    """Record one wire (engine 0, 128 words) or two (both engines, 64 words
    each, started on the same clock). `wait` is an async callable that
    returns when enough signal has gone by."""
    prog = program("record")
    two = len(pins) == 2
    count = 64 if two else 128
    for e, pin in enumerate(pins):
        await b.setup(e, prog, 0, rec_cfg(pin, clkdiv))
        await b.dma(e, 64 * e, count, rx=True)
    await b.start(3 if two else 1)
    t0 = b.cycles
    # record.pasm arms its first `wait any edge` 3 ticks after the start
    # (plus the 2-clock input synchronizer); an edge before that would be
    # taken as the starting level and every level after it inverted.
    await b.run(4 * (clkdiv + 1) + 4)
    await wait()
    await b.run(8 * (clkdiv + 1) + 4)
    end = b.cycles - t0
    recs = []
    for e, pin in enumerate(pins):
        addr, left = await b.dma_state(e)
        recs.append((e, addr, count - left))       # (ADDR wraps after 128 words)
    await b.start(0)
    out = []
    for e, addr, n in recs:
        await b.dma(e, addr, 0)
        words = await b.ram_read(64 * e, n) if n else [0]
        out.append(Recording.from_words(words, clkdiv, end=end, clk_hz=clk_hz,
                                        name=f"ui_in[{pins[e] - 8}]"))
    return out


def _div(T, ticks_per_bit, tol=0.04):
    """CLKDIV for a program with `ticks_per_bit`, or None if the nearest
    one is more than `tol` off the measured bit time."""
    d = max(0, round(T / ticks_per_bit) - 1)
    return d if abs(ticks_per_bit * (d + 1) / T - 1) <= tol else None


def decoder_for(det):
    """(program name, description) the host will load for a detection."""
    p, q = det.protocol, det.params
    # uart_rx needs 3 ticks after a stop bit before it waits for the next
    # start bit, so on a stream with no idle between frames it only keeps up
    # with a sender within ~1% of its own bit time (measured: 1.5% fails).
    tol = 0.01 if q.get("stop_bits") == 1 else 0.04
    if p == "UART" and not q["inverted"] and q["parity"] == "N" \
            and _div(q["bit_clocks"], 8, tol) is not None:
        return "uart_rx"
    if p == "DMX512" and _div(q["bit_clocks"], 8) is not None and q.get("channels"):
        return "dmx_rx"
    if p == "S.BUS" and _div(q["bit_clocks"], 10) is not None:
        return "sbus_rx"
    if p == "NEC IR" and _div(q["unit_clocks"], 8, 0.08) is not None:
        return "nec_ir"
    if p == "SENT":
        return "sent_rx"
    if p == "IrDA SIR" and _div(q["bit_clocks"], 16) is not None:
        return "irda_rx"
    if p in ("DShot", "WS2812"):
        return "pulse_bits"
    if p.startswith("Manchester") and q["sfd"] and q["convention"] == "IEEE 802.3" \
            and _div(q["bit_clocks"], 5, 0.15) is not None:
        return "eth_rx"
    return "host"                              # live recording, decoded by the host


def _eth_frames(words, x_init):
    """Split eth_rx output (several frames back to back) into payloads.
    Each frame ends with its unused-bit count, which gives its length, so
    the buffer is parsed from the end."""
    from .eth import rx_decode
    out, end = [], len(words)
    while end >= 2:
        nbits = (x_init - words[end - 1]) & 0xFFFF
        L = nbits // 16 + 2
        if nbits > x_init + 1 or L > end:
            break
        data, _ = rx_decode(words[end - L:end], x_init)
        out.insert(0, list(data))
        end -= L
    return out


async def live_decode(b, det, wait, pins=(SIG_IN,), clkdiv=0):
    """Load the decoder for `det` into engine 0, start it, let the live
    traffic run (`wait`), and return what it decoded (same form as
    det.data). Sets det.live and det.decoder."""
    from .more import sbus as sb
    from .more.dshot import dshot_crc
    name = decoder_for(det)
    det.decoder = name
    q, pin = det.params, pins[0]
    if name == "host":
        recs = await capture(b, wait, clkdiv, pins)
        if len(pins) == 2:
            fit = {"I2C": fit_i2c, "SPI": fit_spi}[det.protocol](
                *recs, 0 if q.get("scl", q.get("sck")) == "a" else 1)
        else:                                  # the fitter that named it decodes it
            fit = next((f for f in (g(recs[0]) for g in FITTERS)
                        if f and f.protocol == det.protocol), None)
        det.live = fit.data if fit else []
        return det.live

    prog = program(name)
    words_n = 128
    pre = []
    if name == "uart_rx":
        cfg = EngineConfig(clkdiv=round(q["bit_clocks"] / 8) - 1, in_base=pin, jmp_pin=pin,
                           in_right=True)
    elif name == "dmx_rx":
        cfg = EngineConfig(clkdiv=_div(q["bit_clocks"], 8), in_base=pin, jmp_pin=pin, in_right=True,
                           timeout=100, crc_init=q["channels"])
        pre = [1]                                     # start address 1: every channel
    elif name == "sbus_rx":
        cfg = EngineConfig(clkdiv=_div(q["bit_clocks"], 10), in_base=pin, jmp_pin=pin,
                           in_right=True, crc_in=True, crc_poly=0x8000, timeout=sb.GAP_TICKS, y=1)
    elif name == "nec_ir":
        cfg = EngineConfig(clkdiv=_div(q["unit_clocks"], 8, 0.08), in_base=pin, jmp_pin=pin,
                           in_right=True, autopush=True, timeout=80)
    elif name == "sent_rx":
        sdiv = max(0, int(q["tick_clocks"] / 20) - 1)
        cfg = EngineConfig(clkdiv=sdiv, in_base=pin, autopush=True, push_thresh=16)
    elif name == "irda_rx":
        cfg = EngineConfig(clkdiv=_div(q["bit_clocks"], 16), in_base=pin, in_right=True, timeout=9)
    elif name == "pulse_bits":
        P = q["bit_clocks"]
        pdiv = max(0, int(P / 40) - 1)
        tk = pdiv + 1
        thr = (q["t0h_fraction"] or 0.375) + (q["t1h_fraction"] or 0.75)
        thr = thr / 2 * P / tk
        cfg = EngineConfig(clkdiv=pdiv, in_base=pin, autopush=True,
                           push_thresh=16 if det.protocol == "DShot" else 8,
                           x=max(0, round(thr) - 3), timeout=round(1.2 * P / tk))
    elif name == "eth_rx":
        x = 8 * 30 - 1
        cfg = EngineConfig(clkdiv=_div(q["bit_clocks"], 5, 0.15), in_base=pin, jmp_pin=pin,
                           in_right=True, autopush=True, timeout=4, x=x, y=x)
    await b.setup(0, prog, 0, cfg)
    for w in pre:
        await b.push(0, w)
    await b.dma(0, 0, words_n, rx=True)
    await b.start(1)
    await wait()
    await b.run(64)
    addr, left = await b.dma_state(0)
    await b.start(0)
    await b.dma(0, addr, 0)
    n = words_n - left
    words = await b.ram_read(0, n) if n else []

    if name == "uart_rx":
        out = [w & 0xFF for w in words]
    elif name == "dmx_rx":
        M = q["channels"]
        vals = [w >> 8 for w in words]
        out = [vals[i:i + M] for i in range(0, len(vals) - M + 1, M)]
    elif name == "sbus_rx":
        out = [sb.unpack_frame(d) for d, e in sb.decode(words) if not e and len(d) == 25]
    elif name == "nec_ir":
        out = []
        for a, c in zip(words[0::2], words[1::2]):
            if a == 0 and c == 0:
                out.append(("repeat",))
            elif (a & 255) ^ (a >> 8) == 0xFF:
                out.append(("frame", a & 255, c & 255))
            else:
                out.append(("frame16", a, c & 255))
    elif name == "sent_rx":
        out = [(f["status"], tuple(f["data"]), f["crc_ok"]) for f in _sent_frames(words[1:])]
    elif name == "irda_rx":
        out = [w & 0xFF for w in words if w >> 8 & 1]
    elif name == "pulse_bits":
        if det.protocol == "DShot":
            out = [(w >> 5, w >> 4 & 1) for w in words if dshot_crc(w >> 4) == w & 15]
        else:
            out = [w & 0xFF for w in words]
    elif name == "eth_rx":
        out = _eth_frames(words, cfg.x)
    det.live = out
    return out


async def what_is_this_wire(b, wait_capture, wait_live, clkdiv=0, two_wire=False):
    """The whole feature on any bench (model, RTL, or the real chip through
    a bench-like host): record -> classify -> load decoder -> decode."""
    pins = (SIG_IN, SIG_IN2) if two_wire else (SIG_IN,)
    recs = await capture(b, wait_capture, clkdiv, pins)
    det = classify2(*recs) if two_wire else classify(recs[0])
    if det.protocol != "unknown":
        await live_decode(b, det, wait_live, pins, clkdiv)
    return det


# ======================================================================
# Report and VCD export
# ======================================================================

def _fmt(v):
    if isinstance(v, float):
        return f"{v:.4g}"
    return str(v)


def report(det):
    lines = [f"Protocol: {det.protocol}  (score {det.score:.2f})"]
    for k, v in det.params.items():
        lines.append(f"  {k}: {_fmt(v)}")
    if det.alternatives:
        lines.append("  runner-up: " + ", ".join(f"{p} {s:.2f}" for p, s in det.alternatives[:3]))
    for n in det.notes:
        lines.append(f"  note: {n}")
    lines.append(f"  from the recording: {det.data!r}"[:400])
    if det.live is not None:
        lines.append(f"  decoder: {det.decoder}")
        lines.append(f"  live: {det.live!r}"[:400])
    return "\n".join(lines)


def to_vcd(recs, path=None, timescale_ps=None):
    """A VCD file of one or more recordings (same timebase) for PulseView
    or GTKWave. Returns the text; also writes it to `path` if given."""
    if isinstance(recs, Recording):
        recs = [recs]
    clk_hz = recs[0].clk_hz
    ps = timescale_ps or 1
    scale = 1e12 / clk_hz / ps
    ids = [chr(33 + k) for k in range(len(recs))]
    out = ["$version PEMU record.pasm (sw/pemu/autodetect.py) $end",
           f"$comment clock {clk_hz:g} Hz, CLKDIV {recs[0].clkdiv} $end",
           f"$timescale {ps} ps $end", "$scope module pemu $end"]
    for i, r in zip(ids, recs):
        out.append(f"$var wire 1 {i} {r.name.replace(' ', '_')} $end")
    out += ["$upscope $end", "$enddefinitions $end", "#0", "$dumpvars"]
    out += [f"{r.level0}{i}" for i, r in zip(ids, recs)]
    out.append("$end")
    ev = sorted((round(t * scale), k, r.after(e)) for k, r in enumerate(recs)
                for e, t in enumerate(r.times))
    last = None
    for t, k, v in ev:
        if t != last:
            out.append(f"#{t}")
            last = t
        out.append(f"{v}{ids[k]}")
    out.append(f"#{round(max(r.end for r in recs) * scale)}")
    text = "\n".join(out) + "\n"
    if path:
        with open(path, "w") as f:
            f.write(text)
    return text


def from_vcd(text):
    """Minimal VCD reader (single-bit wires): {name: (initial, [(t, v)])}
    and the timescale in ps. Enough to check what to_vcd() writes."""
    ids, sig, t, ts = {}, {}, 0, 1
    toks = text.split()
    i = 0
    units = {"s": 1e12, "ms": 1e9, "us": 1e6, "ns": 1e3, "ps": 1, "fs": 1e-3}
    while i < len(toks):
        tok = toks[i]
        if tok == "$timescale":
            v = toks[i + 1]
            num = "".join(c for c in v if c.isdigit())
            unit = v[len(num):] or toks[i + 2]
            ts = int(num) * units[unit]
            i = toks.index("$end", i)
        elif tok == "$var":
            ids[toks[i + 3]] = toks[i + 4]
            sig[toks[i + 4]] = [None, []]
            i += 5
        elif tok.startswith("#"):
            t = int(tok[1:])
        elif tok[0] in "01" and tok[1:] in ids:
            s = sig[ids[tok[1:]]]
            if s[0] is None:
                s[0] = int(tok[0])
            else:
                s[1].append((t, int(tok[0])))
        i += 1
    return {k: (v[0], v[1]) for k, v in sig.items()}, ts


def classify_words(words, clkdiv=0, clk_hz=CLK_HZ):
    """Classify a raw record.pasm RAM dump (e.g. read from a real board)."""
    return classify(Recording.from_words(words, clkdiv, clk_hz=clk_hz))


if __name__ == "__main__":
    import argparse
    import asyncio
    import random
    ap = argparse.ArgumentParser(description="What is this wire? (runs on the Python model "
                                 "with a random signal from sw/pemu/more/autodetect.py)")
    ap.add_argument("protocol", nargs="?", help="one of: " + ", ".join(
        __import__("pemu.more.autodetect", fromlist=["GENERATORS"]).GENERATORS))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--vcd", help="also write the recording as a VCD file")
    a = ap.parse_args()
    from .bench import ModelBench
    from .more import autodetect as ad
    proto = a.protocol or random.Random(a.seed).choice(list(ad.GENERATORS))
    b = ModelBench()
    trial = ad.GENERATORS[proto](random.Random(a.seed))
    det = asyncio.run(ad.run_trial(b, trial))
    print(f"(signal: {proto}, seed {a.seed})")
    print(report(det))
    if a.vcd:
        to_vcd(det.recordings, a.vcd)
        print(f"wrote {a.vcd}")
