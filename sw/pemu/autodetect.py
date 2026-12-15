"""What is this wire? Protocol autodetect, decoder auto-load, and VCD export.

Connect an unknown signal to ui_in[1] (and, for a two-wire bus, ui_in[2]).
PEMU records it edge by edge with `record.pasm` (engine 0 -> packet RAM by
DMA, every interval exact to the engine tick; two wires use both engines,
started on the same clock so their timelines line up). The host then:

1. classifies the recording. Every protocol has a *fitter* that tries to
   explain the recording as that protocol: it estimates the timing with a
   glitch-robust grid fit (bit time, unit, tick...), slices the edges into
   bits and frames, and checks the protocol's own redundancy (stop bits
   and parity, NEC's inverted bytes, SENT's CRC-4, DShot's checksum, a
   PRBS's recurrence, LIN's protected ID, a real Ethernet preamble before
   the SFD, PS/2 parity, Wiegand H10301 parity, I2C START/STOP, SPI clock
   phase). Its score is the fraction of recorded edges inside frames that
   pass those checks. The highest score wins; any other protocol within
   0.05 of it, or a winner with thin evidence (`weak`: e.g. UART on a line
   that never rests at its idle level, so it could be any NRZ code), is
   reported as ambiguous. Below 0.6: "unknown". Each fitter also runs on a
   glitch-filtered copy (`deglitch`) and keeps the better result.
2. loads the matching decoder program from sw/programs/ into engine 0,
   configured from the measured parameters (CLKDIV from the bit time,
   timeouts, sampling point...), and
3. decodes the live traffic that follows.

    det = await what_is_this_wire(b, wait_capture, wait_live)
    print(report(det))

Supported, with the program loaded for the live decode:
  UART 8N1/8N2 -> uart_rx, DMX512 -> dmx_rx, S.BUS -> sbus_rx, NEC IR ->
  nec_ir, SENT -> sent_rx (+ host CRC), IrDA SIR -> irda_rx, DShot and
  WS2812 -> pulse_bits (new), Manchester with an Ethernet-style preamble
  and SFD -> eth_rx (CLKDIV = bit/5 - 1), PRBS-7/15 at 11 ticks per bit ->
  bert_rx. Each only when the measured rate fits the program's fixed
  ticks-per-bit (uart_rx within 1% for gap-free streams, 4% otherwise).
Decoded by the host from a fresh live recording (no receiver program, or
the rate does not fit): UART with 7 data bits, parity or inverted, LIN,
PWM/servo, 1-Wire, PRBS-7/9/15/23/31, generic Manchester (RC-5 and DALI
are reported as this), I2C, SPI modes 0-3, PS/2 (device to host), Wiegand.

Limits. The host does not choose CLKDIV: the caller does (CLKDIV 0 gives
20 ns resolution at 50 MHz and gaps up to 1.3 ms; a gap over 65,535 ticks
wraps silently); classify() only adds `clkdiv_advice` when intervals
approach the limit. One recording holds 127 edges on one wire, 63 per wire
on two, so a long frame (an S.BUS frame, a 26-bit Wiegand frame per wire
pair) may not fit whole. Edges closer than 6 ticks are lost, so real
10 Mbit/s 10BASE-T and USB full speed cannot be recorded. UART data bits
are 5 to 9; 7N1 and 8N1-with-the-top-bit-set, or 8N2 and 8N1 followed by
idle, cannot be told apart. Not recognised: CAN, USB, RC-6, S/PDIF, 1-Wire
overdrive, I2S, SWD, JTAG, anything on more than two wires.

Checked in simulation (sw/tests/test_autodetect.py, a declared study) and
on public real logic-analyser captures (sw/pemu/realcaptures.py:
sigrok-dumps, tuned on the VAL split only, TEST run once: 46.1 % of
windows right at family level, 72 % when it answers; see
docs/instruments.md). Fitters accept a recording that starts anywhere (in
the middle of a frame), take the line's idle level from its longest runs,
and an IR LED's carrier is demodulated (demodulate()) before its envelope
is classified. No live wire has been classified with the chip yet.

`to_vcd()` writes any recording as a VCD file for PulseView or GTKWave:
PEMU as a logic analyser.
"""

import bisect
import collections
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
        """From the packet RAM words record.pasm wrote (word 0 bit 0 = the
        level after the first edge, word 1 = the time to it, then intervals)."""
        return cls(1 - (words[0] & 1), words[1:], clkdiv, **kw)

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


def deglitch(rec):
    """A glitch filter: pulses shorter than half the signal's 10th-
    percentile run, if they are rare (at most 4% of the runs, or 2), are
    removed with both their edges. A glitch next to a real edge leaves two
    short runs (a sliver of the real level, then the glitch); of those, the
    one whose removal leaves the merged run closest to a whole number of
    the signal's time unit (grid_T) goes. Returns (Recording, count); count 0 means nothing
    looked like a glitch."""
    L = [r[2] for r in rec.runs()]
    if len(L) < 10:
        return rec, 0
    srt = sorted(L)
    lim = 0.5 * srt[len(srt) // 10]
    short = [k for k, x in enumerate(L) if x < lim]
    if not short or len(short) > max(2, 0.04 * len(L)):
        return rec, 0
    typ = grid_T(L, rec.tick)[0] or _median(srt)       # the signal's time unit

    def cost(k):                             # run k lies between edges k and k + 1
        if k == 0 or k + 1 >= len(L):
            return 1.0
        m = (L[k - 1] + L[k] + L[k + 1]) / typ
        return abs(m - round(m))

    drop = set()
    for k in sorted(short, key=cost):
        if not {k, k + 1} & drop and not {k - 1, k + 2} & drop:
            drop |= {k, k + 1}
    keep = [x for i, x in enumerate(rec.times) if i not in drop]
    iv = [keep[0] / rec.tick] + [(b - a) / rec.tick for a, b in zip(keep, keep[1:])] if keep else []
    out = Recording(rec.level0, iv, rec.clkdiv, end=rec.end, clk_hz=rec.clk_hz, name=rec.name)
    return out, len(drop) // 2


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
    weak: bool = False           # fits, but the evidence is thin: always reported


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


# ----- time grids -----

def grid_T(lengths, tick=1, kmax=12, tol=0.25):
    """The bit time of a signal whose runs are whole multiples of it,
    robust to glitches and jitter: candidates are short runs divided by
    1-3; a candidate's fit is the fraction of runs (up to kmax bits long)
    within `tol` bits of a whole multiple. The largest candidate within
    0.05 of the best fit wins (so not a sub-multiple), then it is refined by
    least squares over the runs that fit. Returns (T, fit)."""
    L = sorted(x for x in lengths if x > 0)
    if len(L) < 4:
        return None, 0.0
    low = L[:max(4, int(0.6 * len(L)))]
    cands = sorted({round(x / k, 3) for x in low for k in (1, 2, 3)
                    if x / k >= MIN_GAP * tick - 0.5})
    def fit_of(T):
        use = [x for x in L if x <= (kmax + 0.5) * T]
        if len(use) < 0.6 * len(L):
            return None
        tl = max(tol, 1.5 * tick / T)
        return sum(abs(x / T - round(x / T)) <= tl and round(x / T) >= 1 for x in use) / len(use)

    scored = [(f, T) for T in cands for f in [fit_of(T)] if f is not None]
    if not scored:
        return None, 0.0
    top = max(f for f, _ in scored)
    T = max(T for f, T in scored if f >= top - 0.05)
    # ... unless a third or a half of it explains 1% more of the runs: then
    # single-unit runs are just rare (data that is mostly 0x00, say)
    for _ in range(3):
        f0 = fit_of(T) or 0.0
        sub = [T / k for k in (2, 3) if T / k >= MIN_GAP * tick - 0.5
               and (fit_of(T / k) or 0.0) >= f0 + 0.01]
        if not sub:
            break
        T = max(sub)
    num = den = 0.0
    for x in L:
        k = round(x / T)
        if 1 <= k <= kmax and abs(x / T - k) <= max(tol, 1.5 * tick / T):
            num, den = num + k * x, den + k * k
    return (num / den if den else T), top


# ----- asynchronous serial: UART, DMX512, S.BUS, LIN -----

FRAMINGS = [(8, "N"), (8, "E"), (8, "O"), (7, "N"), (7, "E"), (7, "O"),
            (9, "N"), (6, "N"), (6, "E"), (6, "O"), (5, "N"), (5, "E"), (5, "O")]
GRID_TOL = 0.3           # an edge inside a frame may be 0.3 bit off the grid (jitter)
PASS_RATE = 0.9          # frames that must pass their stop/parity checks


def _span(nb, par):
    return 1 + nb + (par != "N") + 1           # start + data + parity + stop


def _uart_parse(rec, inv, T, span):
    """Frames of `span` bits: each starts at an edge to the active level;
    the next is searched for from the middle of this one's stop bit."""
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
        if run > (span + 0.5) * T:
            if i + 1 < n:
                breaks.append(dict(t0=t0, length=run, i0=i))
            i += 2
            continue
        if t0 + (span + 0.6) * T > rec.end:
            break                                    # cut by the window
        bits = [rec.level_at(t0 + (k + 0.5) * T) ^ inv for k in range(span)]
        j = i + 1
        while j < n and t[j] < t0 + (span - 0.5) * T:
            j += 1
        frames.append(dict(t0=t0, i0=i, i1=j, bits=bits))
        i = j
    return frames, breaks


def _uart_framing(rec, inv, T, nb, par):
    span = _span(nb, par)
    frames, breaks = _uart_parse(rec, inv, T, span)
    t, n = rec.times, len(rec)
    mask = [False] * n
    ok = []
    for f in frames:
        b = f["bits"]
        data = sum(b[1 + k] << k for k in range(nb))
        good = b[0] == 0 and b[span - 1] == 1
        if par != "N":
            good = good and b[1 + nb] == _parity_even(data) ^ (par == "O")
        edges, m = [], f["i0"]
        while m < n and t[m] - f["t0"] < (span - 0.4) * T:
            edges.append(m)
            m += 1
        good = good and all(abs((t[e] - f["t0"]) / T - round((t[e] - f["t0"]) / T)) < GRID_TOL
                            for e in edges)
        if good:
            for e in edges:
                mask[e] = True
            ok.append(dict(f, data=data))
    plain = _score(mask, 2 * span)
    for br in breaks:
        mask[br["i0"]] = True
        if br["i0"] + 1 < n:
            mask[br["i0"] + 1] = True
    return dict(nb=nb, par=par, span=span, frames=ok, tried=len(frames), breaks=breaks,
                plain=plain, score=_score(mask, 2 * span), T=T, inv=inv)


def _lin_pid_ok(p):
    i = [(p >> k) & 1 for k in range(8)]
    return i[6] == i[0] ^ i[1] ^ i[2] ^ i[4] and i[7] == 1 - (i[1] ^ i[3] ^ i[4] ^ i[5])


def _unsliced(best, cands):
    """A shorter framing can cut every real frame in two and so pass with
    more frames than the true one: ASCII letters sent 8N1 also pass as 6N1
    (bit 6, a 1, lands where 6N1 wants its stop bit; the last data bit 0,
    the stop bit and the idle line then read as a second frame of 0x3F).
    Ranking by frame count favours the slicer. If a longer framing of the
    same polarity also passes, every one of its frames starts a frame of
    the shorter one, and the shorter one's frames all start inside the
    longer one's frames, the longer one explains the same line with fewer
    frames: take it. (Equal frame counts are left to the ranking: 7E1
    followed by idle is also a valid 8O1, and the shorter one wins.)"""
    def starts(r):
        return {f["i0"] for f in r["frames"]}

    def sliced_by(c):
        if c["inv"] != best["inv"] or c["span"] <= best["span"] or not c["key"][0] \
                or len(c["frames"]) >= len(best["frames"]) or not starts(c) <= starts(best):
            return False
        spans = [(f["t0"], f["t0"] + c["span"] * c["T"]) for f in c["frames"]]
        inside = sum(any(a <= f["t0"] < b for a, b in spans) for f in best["frames"])
        return inside >= PASS_RATE * len(best["frames"])

    longer = [c for c in cands if sliced_by(c)]
    return max(longer, key=lambda c: c["key"]) if longer else best


def fit_serial(rec):
    """Asynchronous serial in all its forms: UART (any bit time, either idle
    level, 5 to 9 data bits, no/even/odd parity, 1 or 2 stop bits), DMX512
    (8N2 with breaks), LIN (break, sync 0x55, protected ID) and S.BUS
    (inverted 8E2, frames from 0x0F).

    Evidence required beyond "the edges sit on a grid": at least
    PASS_RATE of the frames must pass their stop bit (and parity) check;
    random NRZ data passes about half. A recording in which the line never
    rests at the idle level for a whole frame is flagged `weak`: a gap-free
    bit stream could equally be any NRZ code (a PRBS, for example)."""
    runs = rec.runs()
    if len(runs) < 8:
        return None
    T0, gfit = grid_T([r[2] for r in runs], rec.tick)
    if T0 is None or gfit < 0.6:
        return None
    best = None
    cands = []
    for inv in (0, 1):
        for nb, par in FRAMINGS:
            r = _uart_framing(rec, inv, T0, nb, par)
            if not r["frames"]:
                continue
            # refine the bit time from the edges inside the passing frames
            num = den = 0.0
            for f in r["frames"]:
                for m in range(f["i0"] + 1, f["i1"]):
                    dt = rec.times[m] - f["t0"]
                    k = round(dt / T0)
                    if k >= 1 and abs(dt / T0 - k) < GRID_TOL:
                        num, den = num + k * dt, den + k * k
            if den:
                r = _uart_framing(rec, inv, num / den, nb, par)
            if not r["frames"]:
                continue
            # rank: passing frames, then more checks (parity), then the
            # polarity whose idle level the recording starts on
            # (a parity framing beats "N" only when the data varies: a
            # repeated byte matches some parity by chance every time)
            # On a tie the shorter frame wins: a longer framing that also
            # passes only relies on idle bits after the frame (7E1 followed
            # by idle is a valid 8O1).
            varied = len({f["data"] for f in r["frames"]}) >= 6
            rate_ok = len(r["frames"]) >= PASS_RATE * r["tried"]
            r["key"] = (rate_ok, len(r["frames"]), varied and par != "N", -r["span"], nb in (7, 8),
                        nb == 8, rec.level0 == 1 - inv)
            r["alts"] = []
            cands.append(r)
            if best is None or r["key"] > best["key"]:
                if best is not None and best["key"][:2] == r["key"][:2]:
                    r["alts"] = best["alts"] + [best]
                best = r
            elif best["key"][:2] == r["key"][:2]:
                best["alts"].append(r)
    if best is not None:
        best = _unsliced(best, cands)
    if best is None or len(best["frames"]) < 2:
        return None
    T, inv, frames, nb, par, span = (best[k] for k in ("T", "inv", "frames", "nb", "par", "span"))
    rate = len(frames) / max(1, best["tried"])
    if rate < PASS_RATE:
        return None
    # Plausibility: in real serial data both line levels have single-bit
    # runs somewhere; if one level never lasts less than 1.6 bits (bytes
    # nearly all 0xFF, say) the edges only happen to sit on some grid.
    shortest = {0: [], 1: []}
    for lvl, _, L in runs:
        shortest[lvl].append(L)
    if any(not v or min(v) > 1.6 * T for v in shortest.values()):
        best["score"] *= 0.5
        best["plain"] *= 0.5
        best["halved"] = True
    idle = 1 - inv
    idle_runs = [L for lvl, _, L in runs if lvl == idle]
    idle_runs.append(rec.intervals[0] * rec.tick if rec.level0 == idle and rec.intervals else 0)
    idle_runs.append(rec.end - rec.times[-1] if rec.after(len(rec) - 1) == idle else 0)
    rested = max(idle_runs) >= (span + 1) * T
    gaps = [(g["t0"] - f["t0"]) / T - (span - 1) for f, g in zip(frames, frames[1:])
            if g["t0"] - f["t0"] < (span + 8) * T]
    stop = None if not gaps else (2 if min(gaps) >= 1.75 else 1)
    baud = rec.clk_hz / T
    framing = f"{nb}{par}{stop or 1}"
    params = dict(bit_clocks=T, baud=baud, std_baud=std_baud(baud), idle_level=idle,
                  inverted=bool(inv), data_bits=nb, parity=par,
                  stop_bits=stop, framing=framing, frames_checked=best["tried"],
                  frames_passed=len(frames))
    notes = []
    alts = sorted({f"{a['nb']}{a['par']}" + ("/inverted" if a["inv"] != inv else "")
                   for a in best["alts"]})
    if alts:
        notes.append("framing also consistent with " + ", ".join(alts)
                     + f" (all {len(frames)} frames pass either way)")
    if stop is None:
        notes.append("stop bits unknown: no two frames close enough to measure the gap")
    weak = not rested or bool(alts)
    if weak:
        notes.append("the line never rests at the idle level for a whole frame: a gap-free "
                     "stream could also be some other NRZ code")
    data = [f["data"] for f in frames]
    long_breaks = [br for br in best["breaks"] if br["length"] >= 11 * T]
    spacing = _median([(g["t0"] - f["t0"]) / T for f, g in zip(frames, frames[1:])])
    if long_breaks and not inv and (nb, par) == (8, "N"):
        events = sorted([(br["t0"], "brk", br) for br in long_breaks]
                        + [(f["t0"], "slot", f["data"]) for f in frames], key=lambda e: e[0])
        groups, cur = [], None
        for _, kind, v in events:
            if kind == "brk":
                if cur is not None:
                    groups.append(cur)
                cur = []
            elif cur is not None:
                cur.append(v)
        # the last group counts too once the line has rested 8 bits after it
        rested_after = bool(cur) and rec.end - frames[-1]["t0"] >= (span + 8) * T
        if rested_after:
            groups.append(cur)
        lin = [g for g in groups + ([] if rested_after or not cur else [cur])
               if len(g) >= 2 and g[0] == 0x55]
        if lin and all(_lin_pid_ok(g[1]) for g in lin) and len(lin) >= 0.5 * len(long_breaks):
            params.update(break_clocks=min(br["length"] for br in long_breaks))
            return Fit("LIN", best["score"], params,
                       [(g[1] & 0x3F, g[2:]) for g in groups if len(g) >= 2 and g[0] == 0x55],
                       notes)
        dmx_breaks = [br for br in long_breaks if br["length"] >= 20 * T]
        if dmx_breaks and len(frames) >= 2 * len(dmx_breaks) and spacing <= 14:
            # DMX512: break, mark-after-break, start code + slots
            # (a console sends its slots nearly back to back)
            groups = [g for g in groups]
            params.update(break_clocks=min(br["length"] for br in dmx_breaks),
                          channels=max(set(len(g) - 1 for g in groups),
                                       key=[len(g) - 1 for g in groups].count) if groups else None,
                          start_code=groups[0][0] if groups and groups[0] else None)
            # (breaks and marks-after-break are evidence of their own: a
            # stream of all-zero channels is still DMX, not halved)
            sc = best["score"] * (2 if best.get("halved") else 1)
            return Fit("DMX512", min(1.0, sc), params, [g[1:] for g in groups if g], notes)
    if inv and (nb, par) == (8, "E"):
        # S.BUS: 100 kbaud inverted 8E2; frames of 25 bytes from 0x0F after a gap
        starts = [k for k, f in enumerate(frames)
                  if f["data"] == 0x0F and (k == 0 or frames[k]["t0"] - frames[k - 1]["t0"] > 20 * T)]
        if starts:
            params.update(frame_header=0x0F)
            seg = data[starts[0]:starts[0] + 25]
            return Fit("S.BUS", best["plain"], params, [seg], notes)
    if best["breaks"]:
        notes.append(f"{len(best['breaks'])} active-level periods longer than a frame "
                     "(breaks?) are not explained")
    return Fit("UART", best["plain"] * (0.97 if weak else 1), params, data, notes, weak=weak)


# ----- NEC infrared -----

def fit_nec(rec):
    """NEC IR (as an IR receiver module outputs it: low during bursts)."""
    runs = rec.runs()
    lows = [L for lvl, _, L in runs if lvl == 0]
    if len(lows) < 10 or idle_level(rec) != 1:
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


# ----- Sony SIRC infrared -----

def fit_sirc(rec):
    """Sony SIRC (as an IR receiver module outputs it: low during bursts).
    A 4-unit leader burst, then per bit a 1-unit space and a burst of 2
    units (1) or 1 unit (0), 12, 15 or 20 bits, LSB first: a 7-bit
    command, then a 5-, 8- or 13-bit address. Frames repeat every 45 ms."""
    if idle_level(rec) != 1:
        return None
    runs = rec.runs()
    highs = [L for lvl, _, L in runs if lvl == 1]
    if len(highs) < 12:
        return None
    m = min(highs)
    u = _median([L for L in highs if L <= 1.6 * m])
    n = len(rec)
    mask = [False] * n
    items, k = [], 0
    while k < len(runs):
        lvl, _, L = runs[k]
        if lvl == 0 and 3.2 * u <= L <= 4.8 * u:
            bits, kk = [], k + 1
            while kk + 1 < len(runs) and runs[kk][0] == 1 and 0.6 * u <= runs[kk][2] <= 1.5 * u:
                lo = runs[kk + 1][2]
                if 0.6 * u <= lo <= 1.5 * u:
                    bits.append(0)
                elif 1.6 * u <= lo <= 2.5 * u:
                    bits.append(1)
                else:
                    break
                kk += 2
            ended = kk >= len(runs) or (runs[kk][0] == 1 and runs[kk][2] > 3 * u)
            if len(bits) in (12, 15, 20) and ended:
                v = sum(b << i for i, b in enumerate(bits))
                items.append((len(bits), v & 0x7F, v >> 7))
                for e in range(k, min(kk + 1, n)):
                    mask[e] = True
                k = kk
                continue
        k += 1
    if not items:
        return None
    params = dict(unit_clocks=u, unit_us=rec.ns(u) / 1000,
                  bits=sorted({b for b, _, _ in items}))
    return Fit("Sony SIRC", _score(mask, 42), params, [(c, a) for _, c, a in items])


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
    if len(falls) < 10 or idle_level(rec) != 1:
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
    if len(falls) < 8 or idle_level(rec) != 1:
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
    if idle_level(rec) != 0:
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
        same = _one_value(full)
        return Fit("DShot", _score(mask, 34), params, data,
                   ["every bit has the same value: could be a plain clock"] if same else [],
                   weak=same)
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
        same = _one_value(full)
        return Fit("WS2812", _score(mask, 50), params, frames,
                   ["every bit has the same value: could be a plain clock"] if same else [],
                   weak=same)
    return None


def _one_value(bursts):
    """True when (nearly) every bit of the bursts has the same value."""
    bits = [x for b in bursts for x in b["bits"]]
    return not bits or min(sum(bits), len(bits) - sum(bits)) < 0.05 * len(bits)


def idle_level(rec):
    """The level the line rests at: the one with the longest run, counting
    the partial runs before the first and after the last edge (a capture
    may start anywhere, even in the middle of a frame)."""
    if not rec.times:
        return rec.level0
    best = {rec.level0: rec.times[0], rec.after(len(rec) - 1): rec.end - rec.times[-1]}
    for lvl, _, L in rec.runs():
        best[lvl] = max(best.get(lvl, 0), L)
    return max(best, key=best.get)


# ----- a clock -----

def fit_clock(rec):
    """A clock: bursts (or one endless train) of regular pulses with one
    duty cycle, resting at the idle level between bursts: an SPI or I2C
    clock wire, or any square wave. Tolerances are 25% of the period, so a
    clock sampled at 2-3 samples per half period still fits."""
    t, n = rec.times, len(rec)
    if n < 16:
        return None
    idle = idle_level(rec)
    lead = [k for k in range(n) if rec.after(k) != idle]   # edges leaving idle
    if len(lead) < 8:
        return None
    lt = [t[k] for k in lead]
    per_all = [b - a for a, b in zip(lt, lt[1:])]
    P = _median(per_all)
    if not P:
        return None
    bursts, cur = [], [0]
    for j in range(1, len(lead)):
        if lt[j] - lt[j - 1] > 2.5 * P:
            bursts.append(cur)
            cur = []
        cur.append(j)
    bursts.append(cur)
    active = [t[k + 1] - t[k] for k in lead if k + 1 < n]  # widths away from idle
    W = _median(active)
    mask = [False] * n
    good = []
    for br in bursts:
        if len(br) < 4:
            continue
        per = [lt[b] - lt[a] for a, b in zip(br, br[1:])]
        wid = [t[lead[j] + 1] - t[lead[j]] for j in br if lead[j] + 1 < n]
        if any(abs(p - P) > 0.25 * P for p in per) or any(abs(w - W) > 0.25 * P for w in wid):
            continue
        good.append(len(br))
        for j in br:
            mask[lead[j]] = True
            if lead[j] + 1 < n:
                mask[lead[j] + 1] = True
    if not good or not 0.25 <= W / P <= 0.75:     # (a clock is near 50% duty)
        return None
    pulses = collections.Counter(good)
    params = dict(period_clocks=P, freq_hz=rec.clk_hz / P, duty=W / P, idle_level=idle,
                  pulses_per_burst=sorted(pulses), bursts=len(good))
    notes = []
    if len(good) > 1:
        if all(k % 9 == 0 for k in good):
            notes.append("bursts of 9n pulses: an I2C clock (SCL)?")
        elif all(k % 8 == 0 for k in good):
            notes.append("bursts of 8n pulses: an SPI clock?")
    return Fit("Clock", _score(mask, 8), params, [], notes)


# ----- PWM / servo -----

def fit_pwm(rec):
    t, n = rec.times, len(rec)
    rises = [k for k in range(n) if rec.after(k) == 1]
    if len(rises) < 6:
        return None
    rt = [t[k] for k in rises]
    per = [b - a for a, b in zip(rt, rt[1:])]
    P = _median(per)
    tol = max(2.5 * rec.tick, 0.02 * P)
    good = sum(abs(p - P) <= tol for p in per)
    if good < 0.9 * len(per) or max(per) > 1.5 * P:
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
    # (no idle-level test: the 480 us reset is often the longest run, and
    # the reset/presence/slot structure below fixes the polarity anyway)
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
            elif w <= 1.05 * S:                # (a read 0: the device holds the
                bits.append(0)                 # line low 15-60 us of the slot)
            else:
                ok = False
        for a, b in zip(g["slots"], g["slots"][1:]):
            if t[b[0]] - t[a[0]] < 0.85 * S:
                ok = False
        if not g.get("last") and (len(bits) % 8 or not bits):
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
PREAMBLE_MIN = 12


def fit_manchester(rec):
    t, n = rec.times, len(rec)
    runs = rec.runs()
    if len(runs) < 16:
        return None
    h, _ = grid_T([r[2] for r in runs], rec.tick, kmax=2)
    if h is None:
        return None
    T = 2 * h
    # bursts are separated by idle (6 half-bits or more); a run of 2.4-6
    # half-bits cannot occur in Manchester and breaks the burst
    bursts, cur = [], [0]
    for k in range(1, n):
        gap = t[k] - t[k - 1]
        if gap > 2.4 * h:
            bursts.append(cur if gap >= 6 * h else [])
            cur = []
        cur.append(k)
    bursts.append(cur)
    mask = [False] * n
    frames, conv, spans = [], None, []
    for br in bursts:
        if len(br) < 16:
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
            for i in range(PREAMBLE_MIN, len(bb) - 7):
                # an SFD counts only after a real preamble: PREAMBLE_MIN
                # alternating bits (random data has a 10101011 every 256 bits)
                if bb[i:i + 8] == SFD_BITS and all(bb[j] != bb[j + 1]
                                                   for j in range(i - PREAMBLE_MIN, i)):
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


# ----- PRBS (pseudo-random bit sequences, e.g. the chip's own prbs_tx) -----

# taps (a, b): s[n] = s[n-a] ^ s[n-b]; both the polynomial and its reciprocal
PRBS_TAPS = {7: [(6, 7), (1, 7)], 9: [(5, 9), (4, 9)], 15: [(14, 15), (1, 15)],
             23: [(18, 23), (5, 23)], 31: [(28, 31), (3, 31)]}


def nrz_bits(rec, T, kmax=40):
    """The bits of an NRZ line on a grid of T (runs rounded to whole bits;
    the partial first run is skipped). Returns (bits, fraction on grid)."""
    bits, good, runs = [], 0, rec.runs()
    for lvl, _, L in runs:
        k = round(L / T)
        good += 1 <= k <= kmax and abs(L / T - k) <= GRID_TOL
        bits += [lvl] * min(max(k, 1), kmax)
    return bits, good / max(1, len(runs))


def fit_prbs(rec):
    """A PRBS-7/9/15/23/31 at any bit rate: every bit must obey the
    sequence's linear recurrence (random data obeys it half the time).
    Up to 5% of the bits may break it (bit errors, glitches)."""
    runs = rec.runs()
    if len(runs) < 16:
        return None
    T, gfit = grid_T([r[2] for r in runs], rec.tick, kmax=32)
    if T is None or gfit < 0.8:
        return None
    bits, on = nrz_bits(rec, T)
    best = None
    for order, taps in PRBS_TAPS.items():
        for a, b in taps:
            total = len(bits) - b
            if total < 2 * order + 16:
                continue
            for c in (0, 1):
                bad = [n for n in range(b, len(bits)) if bits[n] != bits[n - a] ^ bits[n - b] ^ c]
                if len(bad) <= 0.05 * total and (best is None or len(bad) / total < best[0]):
                    best = (len(bad) / total, order, (a, b), c, total, len(bad))
    if best is None:
        return None
    _, order, taps, c, total, nbad = best
    # one bit error breaks the recurrence at up to 3 places
    params = dict(bit_clocks=T, bitrate=rec.clk_hz / T, order=order,
                  recurrence=f"s[n] = s[n-{taps[0]}] ^ s[n-{taps[1]}]" + (" ^ 1" if c else ""),
                  taps=taps, inverted=bool(c), bits_checked=total)
    mask = [True] * len(rec)
    return Fit(f"PRBS-{order}", on * _score(mask, 2), params, [(nbad + 2) // 3])


FITTERS = [fit_clock, fit_serial, fit_prbs, fit_nec, fit_sirc, fit_sent, fit_irda,
           fit_pulse_code, fit_pwm, fit_onewire, fit_manchester]


# When two fits explain the recording equally well (within AMBIGUOUS), the
# one with more redundancy checked wins: a CRC or an inverted byte is much
# stronger evidence than a stop bit. Generic UART and PWM are last: almost
# any signal whose edges sit on one time grid is *also* a valid UART byte
# stream (at some baud rate, with "breaks"), which is reported as an
# ambiguity rather than hidden.
SPECIFICITY = ["SENT", "NEC IR", "Sony SIRC", "DShot", "S.BUS", "PRBS-7", "PRBS-9", "PRBS-15", "PRBS-23",
               "PRBS-31", "LIN", "DMX512", "1-Wire", "IrDA SIR",
               "Manchester (Ethernet-style framing)", "WS2812", "I2C", "PS/2", "Wiegand", "SPI",
               "Servo PWM", "PWM", "Clock", "UART", "Manchester"]


def _rank(f):
    return SPECIFICITY.index(f.protocol) if f.protocol in SPECIFICITY else len(SPECIFICITY)


def _decide(fits, recs):
    fits = sorted([f for f in fits if f], key=lambda f: -f.score)
    if fits:
        top = [f for f in fits if fits[0].score - f.score <= AMBIGUOUS]
        win = min(top, key=lambda f: (f.weak, _rank(f)))
        fits.remove(win)
        fits.insert(0, win)
    if not fits or fits[0].score < MIN_SCORE:
        return Detection("unknown", fits[0].score if fits else 0.0, {}, [],
                         [(f.protocol, round(f.score, 3)) for f in fits], False,
                         ["no protocol explains the recording"], recs)
    best = fits[0]
    alts = [(f.protocol, round(f.score, 3)) for f in fits[1:]]
    close = [(p, s) for p, s in alts if abs(best.score - s) <= AMBIGUOUS]
    amb = bool(close) or best.weak
    notes = list(best.notes)
    if close:
        notes.append("ambiguous: " + ", ".join(f"{p} also fits ({s:.2f})" for p, s in close))
    elif best.weak:
        notes.append("ambiguous: weak evidence (see the notes above)")
    return Detection(best.protocol, best.score, best.params, best.data, alts, amb, notes, recs)


def _both(fitter, rec, clean, n):
    """The better of a fit on the raw and on the deglitched recording."""
    a = fitter(rec)
    if not n:
        return a
    b = fitter(clean)
    if b and (not a or b.score > a.score):
        b.notes = b.notes + [f"{n} glitch(es) filtered out"]
        b.params["glitches_filtered"] = n
        return b
    return a


WRAP_WARN = 32768      # ticks: an interval this long may hide one that wrapped


def _wrap_advice(det, recs):
    """A recording's intervals are 16 bits: a gap of 65,536 ticks or more
    wraps and reads as a short one. Intervals past half that range mean the
    signal has gaps near the limit, so some may have wrapped: advise a
    larger CLKDIV (the host chooses it; autodetect cannot)."""
    worst = max((max(r.intervals[1:], default=0) for r in recs), default=0)
    if worst >= WRAP_WARN:
        div = recs[0].clkdiv
        det.params["clkdiv_advice"] = 2 * div + 1
        det.notes.append(f"intervals up to {worst} ticks: gaps of 65,536 ticks or more wrap; "
                         f"record again at CLKDIV {2 * div + 1} or more to be sure")
    return det


def demodulate(rec):
    """An IR LED's drive (or any carrier) recorded directly: bursts of a
    fast regular pulse train. Returns (the envelope as an IR receiver
    module would output it: high when idle, low during each burst, the
    carrier in Hz), or None if the wire is not a carrier."""
    c = fit_clock(rec)
    if c is None or c.score < 0.6:
        return None
    P = c.params["period_clocks"]
    t = rec.times
    bursts, cur = [], [t[0]]
    for a, b in zip(t, t[1:]):
        if b - a > 3 * P:
            bursts.append(cur)
            cur = []
        cur.append(b)
    bursts.append(cur)
    if len(bursts) < 4 or _median([len(b) for b in bursts]) < 8:
        return None                            # a clock in a few long bursts, not a carrier
    # Bursts and the spaces between them, in ticks. A space is one recorded
    # interval, so a long one may have wrapped at 65,536 ticks (the carrier's
    # many short intervals hide that from CLKDIV ranging): a space that is
    # off the envelope's own grid but lands on it once 65,536 ticks are
    # added (once or twice) is unwrapped.
    marks = [(b[-1] - b[0]) / rec.tick for b in bursts]
    spaces = [(c[0] - b[-1]) / rec.tick for b, c in zip(bursts, bursts[1:])]
    unit = grid_T(marks, 1, kmax=16)[0] or _median(marks)   # (bursts never wrap)
    fixed = 0

    def off(x):
        return abs(x / unit - round(x / unit))

    for k, sp in enumerate(spaces):
        if off(sp) > 0.2:
            for w in (1, 2):
                if off(sp + 65536 * w) <= 0.2:
                    spaces[k] = sp + 65536 * w
                    fixed += 1
                    break
    iv = [bursts[0][0] / rec.tick]
    for k, m in enumerate(marks):
        iv.append(m)
        if k < len(spaces):
            iv.append(spaces[k])
    env = Recording(1, iv, rec.clkdiv, end=rec.end, clk_hz=rec.clk_hz, name=rec.name)
    env.unwrapped = fixed
    return env, rec.clk_hz / P


CARRIED = ("NEC IR", "Sony SIRC", "Manchester", "Manchester (Ethernet-style framing)")


def classify(rec):
    """Name the protocol on one recorded wire. A carrier (an IR LED's
    drive) is demodulated first; an IR protocol found in its envelope is
    the answer."""
    clean, n = deglitch(rec)
    det = _decide([_both(f, rec, clean, n) for f in FITTERS], [rec])
    dm = demodulate(rec) if det.protocol in ("Clock", "PWM", "unknown") or det.ambiguous else None
    if dm:
        env, hz = dm
        e = _decide([f(env) for f in FITTERS if f not in (fit_clock, fit_pwm)], [rec])
        if e.protocol in CARRIED and e.score >= 0.8:
            e.params["carrier_hz"] = hz
            e.notes.insert(0, f"on a {hz / 1000:.1f} kHz carrier: classified its envelope"
                           + (f" ({env.unwrapped} wrapped gaps repaired)" if env.unwrapped else ""))
            e.alternatives.append((det.protocol, round(det.score, 3)))
            det = e
    return _wrap_advice(det, [rec])


# ----- two wires: I2C and SPI -----

def _events(ra, rb):
    ev = [(t, 0, ra.after(k)) for k, t in enumerate(ra.times)] + \
         [(t, 1, rb.after(k)) for k, t in enumerate(rb.times)]
    return sorted(ev, key=lambda e: (e[0], e[1]))


def fit_i2c(ra, rb, clk):
    """clk = 0: wire a is SCL; 1: wire b. SCL must rest high; the capture
    may start anywhere (decoding starts at the first START).
    Edges on the same sample (a coarse capture) are taken in I2C's order:
    SCL falls, then SDA changes, then SCL rises."""
    scl = ra if clk == 0 else rb
    if not scl.times or not (scl.level0 == 1 or scl.after(len(scl) - 1) == 1
                             or idle_level(scl) == 1):
        return None                            # SCL rests high (SDA may be low for long)
    ev = [(t, (0 if v == 0 else 2) if w == clk else 1, w, v) for t, w, v in _events(ra, rb)]
    ev = [(t, w, v) for t, _, w, v in sorted(ev)]
    lv = [ra.level0, rb.level0]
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
    """SPI clock + one data line, modes 0-3. The clock's idle level is
    CPOL; CPHA is whichever edge the data changes on (it is sampled on the
    other). Inside a frame every data edge must sit on a clock edge of the
    changing kind (10% slack), and the clock must be regular (+-25%)."""
    ck, dt = (ra, rb) if clk == 0 else (rb, ra)
    if len(ck) < 8:
        return None
    cpol = idle_level(ck)                      # (a capture may start mid-transfer)
    ct = ck.times
    lead_t = [t for k, t in enumerate(ct) if ck.after(k) != cpol]
    trail_t = [t for k, t in enumerate(ct) if ck.after(k) == cpol]
    if len(lead_t) < 4 or not trail_t:
        return None
    per = _median([b - a for a, b in zip(lead_t, lead_t[1:])])
    tol = max(1.5 * ck.tick, 0.25 * per)       # (coarse captures: 2 samples per half clock)
    # frames: runs of clock pulses separated by more than 4 periods
    frames, cur = [], [0]
    for k in range(1, len(lead_t)):
        if lead_t[k] - lead_t[k - 1] > 4 * per:
            frames.append(cur)
            cur = []
        cur.append(k)
    frames.append(cur)
    # (a frame may have no trailing edge in reach: a capture that begins in
    # a long active-level pulse; its span then ends at its last leading edge)
    spans = [(lead_t[f[0]] - tol,
              max((x for x in trail_t if x <= lead_t[f[-1]] + 4 * per), default=lead_t[f[-1]]) + tol)
             for f in frames]
    kinds = []
    for t in dt.times:
        if not any(a <= t <= b for a, b in spans):
            continue                           # between frames: anything goes
        nl = min(abs(x - t) for x in lead_t)
        nt = min(abs(x - t) for x in trail_t)
        kinds.append("trail" if nt <= tol else "lead" if nl <= tol else "mid")
    if not kinds:
        return None                            # a clock and a silent line
    cpha = 0 if kinds.count("trail") >= kinds.count("lead") else 1
    good = kinds.count("trail" if cpha == 0 else "lead")
    if good < 0.9 * len(kinds):
        return None
    sample = lead_t if cpha == 0 else trail_t
    data, span_ok = [], []
    for (a, b) in spans:
        f = [x for x in sample if a <= x <= b]
        per_f = [y - x for x, y in zip(f, f[1:])]
        if per_f and any(abs(p / _median(per_f) - 1) > 0.25 for p in per_f):
            continue
        bits = [dt.level_at(t) for t in f]
        if not bits or len(bits) % 8:
            continue
        data.append([sum(bits[8 * i + j] << (7 - j) for j in range(8)) for i in range(len(bits) // 8)])
        span_ok.append((a, b))
    if not data:
        return None
    ev = _events(ra, rb)
    mask = [any(a - per <= e[0] <= b + per for a, b in span_ok) for e in ev]
    params = dict(sck="a" if clk == 0 else "b", mosi="b" if clk == 0 else "a",
                  mode=cpol * 2 + cpha, sck_period_clocks=per, sck_hz=ck.clk_hz / per)
    return Fit("SPI", _score(mask, 20), params, data)


def fit_ps2(ra, rb, clk):
    """PS/2 device-to-host: CLK and DATA idle high; 11 bits per frame read
    on the falling CLK edge: start 0, 8 data bits LSB first, odd parity,
    stop 1."""
    ck, dt = (ra, rb) if clk == 0 else (rb, ra)
    if idle_level(ck) != 1 or idle_level(dt) != 1 or len(ck) < 22:
        return None
    falls = [t for k, t in enumerate(ck.times) if ck.after(k) == 0]
    per = _median([b - a for a, b in zip(falls, falls[1:])])
    frames, cur = [], [falls[0]]
    for a, b in zip(falls, falls[1:]):
        if b - a > 3 * per:
            frames.append(cur)
            cur = []
        cur.append(b)
    frames.append(cur)
    ev = _events(ra, rb)
    mask = [False] * len(ev)
    data = []
    for f in frames:
        if len(f) != 11:
            continue
        if any(min(abs(x - t) for x in f) < max(1.5 * ck.tick, 0.1 * per) for t in dt.times):
            continue                           # data must not move at a falling edge
        bits = [dt.level_at(t) for t in f]
        v = sum(bits[1 + k] << k for k in range(8))
        if bits[0] != 0 or bits[10] != 1 or bits[9] != 1 - _parity_even(v):
            continue
        data.append(v)
        for k, e in enumerate(ev):
            if f[0] - per <= e[0] <= f[-1] + per:
                mask[k] = True
    if not data:
        return None
    params = dict(clock="a" if clk == 0 else "b", data="b" if clk == 0 else "a",
                  clock_period_clocks=per, clock_hz=ck.clk_hz / per, direction="device to host")
    return Fit("PS/2", _score(mask, 44), params, data)


def fit_wiegand(ra, rb, d0):
    """Wiegand: D0 and D1 idle high; each bit is a short low pulse on D0 (a
    0) or D1 (a 1), never both. Frames end at a long quiet gap. 26-bit
    frames are checked against the H10301 parity bits."""
    w0, w1 = (ra, rb) if d0 == 0 else (rb, ra)
    if idle_level(w0) != 1 or idle_level(w1) != 1:
        return None
    pulses = []
    for bit, w in ((0, w0), (1, w1)):
        for k in range(len(w) - 1):
            if w.after(k) == 0:
                pulses.append((w.times[k], w.times[k + 1] - w.times[k], bit))
    pulses.sort()
    if len(pulses) < 8:
        return None
    width = _median([p[1] for p in pulses])
    space = _median([b[0] - a[0] for a, b in zip(pulses, pulses[1:])])
    if space < 2 * width or any(abs(p[1] / width - 1) > 0.3 for p in pulses):
        return None
    if any(b[0] < a[0] + a[1] for a, b in zip(pulses, pulses[1:])):
        return None                            # both lines low at once
    frames, cur = [], [pulses[0]]
    for a, b in zip(pulses, pulses[1:]):
        if b[0] - a[0] > 5 * space:
            frames.append(cur)
            cur = []
        cur.append(b)
    frames.append(cur)
    data, checked, bad = [], 0, 0
    for f in frames:
        bits = [p[2] for p in f]
        if len(bits) == 26:
            checked += 1
            bad += bits[0] != sum(bits[1:13]) % 2 or bits[25] != 1 - sum(bits[13:25]) % 2
        data.append(bits)
    checked -= bad
    params = dict(d0="a" if d0 == 0 else "b", d1="b" if d0 == 0 else "a", pulse_clocks=width,
                  interval_clocks=space, bits=[len(f) for f in data],
                  parity_checked=checked)
    ev = _events(ra, rb)
    return Fit("Wiegand", _score([True] * len(ev), 4), params, data,
               ([f"{bad} 26-bit frame(s) fail the H10301 parity"] if bad else [])
               + ([] if checked else ["no 26-bit frame with good parity: D0/D1 may be swapped"]),
               weak=not checked)


def classify2(ra, rb):
    """Name the bus on two recorded wires: I2C, SPI (clock + one data
    line), PS/2 (device to host) or Wiegand."""
    (ca, na), (cb, nb) = deglitch(ra), deglitch(rb)

    def both(f, k):
        a = f(ra, rb, k)
        if not (na or nb):
            return a
        b = f(ca, cb, k)
        if b and (not a or b.score > a.score):
            b.notes = b.notes + [f"{na + nb} glitch(es) filtered out"]
            b.params["glitches_filtered"] = na + nb
            return b
        return a

    fits = [both(f, k) for f in (fit_i2c, fit_spi, fit_ps2) for k in (0, 1)]
    w = [f for f in (both(fit_wiegand, k) for k in (0, 1)) if f]
    if len(w) == 2:                            # keep the assignment the parity bits confirm
        w = [max(w, key=lambda f: f.params["parity_checked"])]
    return _wrap_advice(_decide(fits + w, [ra, rb]), [ra, rb])


# ======================================================================
# On the chip: capture, classify, auto-load the decoder
# ======================================================================

async def flush_fifos(b):
    """Stop both engines and empty their FIFOs. A signal that goes on after
    a recording's DMA is full leaves up to 4 words in the RX FIFO; the next
    program's DMA would otherwise take them first as if they were its own.
    A bench with its own flush() (one that keeps a demo generator running
    on engine 1, say) is asked to do it."""
    flush = getattr(b, "flush", None)         # a bench may need to keep an engine running
    if flush:
        await flush()
        return
    from .host import ctrl
    from .model import A_CTRL
    await b.write(A_CTRL, ctrl(flush=3))


def rec_cfg(pin, clkdiv):
    return EngineConfig(clkdiv=clkdiv, in_base=pin, autopush=True, push_thresh=16)


async def capture(b, wait, clkdiv=0, pins=(SIG_IN,), clk_hz=CLK_HZ):
    """Record one wire (engine 0, 128 words) or two (both engines, 64 words
    each, started on the same clock). `wait` is an async callable that
    returns when enough signal has gone by."""
    prog = program("record")
    two = len(pins) == 2
    count = 64 if two else 128
    await flush_fifos(b)
    for e, pin in enumerate(pins):
        await b.setup(e, prog, 0, rec_cfg(pin, clkdiv))
        await b.dma(e, 64 * e, count, rx=True)
    await b.start(3 if two else 1)
    t0 = b.cycles
    # record.pasm arms its first edge wait 6 ticks after the start (plus
    # the 2-clock input synchronizer); gated test signals start after that.
    await b.run(8 * (clkdiv + 1) + 4)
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
    await flush_fifos(b)                       # words recorded after the DMA was full
    pin_in = None
    for e, addr, n in recs:
        words = await b.ram_read(64 * e, n) if n else []
        if words:                              # the level after the first edge, then intervals
            level0, iv = 1 - (words[0] & 1), words[1:]
        else:                                  # (no edge yet: read the level)
            if pin_in is None:
                from .model import A_PIN_IN
                pin_in = await b.read(A_PIN_IN, pop=False)
            level0, iv = (pin_in >> pins[e]) & 1, []
        out.append(Recording(level0, iv, clkdiv, end=end, clk_hz=clk_hz,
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
    if p == "UART" and not q["inverted"] and q["parity"] == "N" and q["data_bits"] == 8 \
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
    if p in ("PRBS-7", "PRBS-15") and q["taps"] in ((6, 7), (14, 15)) \
            and _div(q["bit_clocks"], 11, 0.003) is not None:
        return "bert_rx"                       # needs the exact rate: it never re-syncs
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


async def live_decode(b, det, wait, pins=(SIG_IN,), clkdiv=0, clock=None):
    """Load the decoder for `det` into engine 0, start it, let the live
    traffic run (`wait`), and return what it decoded (same form as
    det.data). Sets det.live and det.decoder. Both FIFOs are flushed
    first, so nothing the recorder left behind is decoded as live.
    `clock`: the host's clock in seconds (only the PRBS check uses it)."""
    from .more import sbus as sb
    from .more.dshot import dshot_crc
    name = decoder_for(det)
    det.decoder = name
    q, pin = det.params, pins[0]
    if name == "host":
        recs = await capture(b, wait, clkdiv, pins)
        if len(pins) == 2:                     # the same fitter, same wire assignment
            keys = [k for k in ("scl", "sck", "clock", "d0") if k in q]
            cl = [deglitch(r)[0] for r in recs]
            fits = [f(*rr, k) for rr in (cl, recs)
                    for f in (fit_i2c, fit_spi, fit_ps2, fit_wiegand) for k in (0, 1)]
            fit = next((f for f in fits if f and f.protocol == det.protocol
                        and all(f.params.get(k) == q[k] for k in keys)), None)
        else:                                  # the fitter that named it decodes it
            clean, n = deglitch(recs[0])
            fit = next((f for f in (_both(g, recs[0], clean, n) for g in FITTERS)
                        if f and f.protocol == det.protocol), None)
        det.live = fit.data if fit else []
        return det.live

    if name == "bert_rx":
        return await _bert_live(b, det, wait, pin, clock)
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
    await flush_fifos(b)                       # nothing stale reaches the decoder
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


async def _bert_live(b, det, wait, pin, clock=None):
    """bert_rx (another firmware-only program) checks every bit of the live
    PRBS on the chip; the host turns its syndromes into bit errors.

    The number of bits checked comes from engine TIME (16 bits, reset by
    the restart), unwrapped with the host's clock: `clock()` in seconds is
    read on both sides of the restart and of the final TIME read (default:
    the bench's `clock`, else its serial link's clock() (fpga.SerialLink:
    real time, or the model's time behind a test bridge), else b.cycles at
    50 MHz on a simulated bench, where it is exact, else time.monotonic). If that bracket
    leaves more than one possible count of TIME wraps (a host as slow as
    USB at a fast CLKDIV), the count is reported as None and no error
    positions are claimed. Syndrome TIMEs are unwrapped in order; if the
    run is longer than one TIME period that assumes no two reports are a
    whole period apart, and live_exact is False."""
    from .model import R_TIME, engine_base
    from .more import bert
    q = det.params
    order, inv = q["order"], q["inverted"]
    div = _div(q["bit_clocks"], 11, 0.003)
    tick_s = (div + 1) / CLK_HZ
    if clock is None:                          # the bench's, else its serial link's
        clock = getattr(b, "clock", None) or \
            getattr(getattr(getattr(b, "chip", None), "link", None), "clock", None)
    if clock is None:
        if hasattr(b, "core") or hasattr(b, "dut"):    # a simulation: cycles are exact
            clock = lambda: b.cycles / CLK_HZ          # noqa: E731
        else:                                          # a board: real time
            import time
            clock = time.monotonic
    await flush_fifos(b)
    await b.setup(0, bert.rx_program(order, inv), 0, bert.rx_cfg(pin, div))
    await b.dma(0, 0, 128, rx=True)
    c0 = clock()
    await b.start(1)                           # TIME = 0 from here (between c0 and c0b)
    c0b = clock()
    await wait()
    c1 = clock()
    now = await b.read(engine_base(0) + R_TIME, pop=False)
    c2 = clock()
    addr, left = await b.dma_state(0)
    await b.start(0)
    await b.dma(0, addr, 0)
    words = await b.ram_read(0, 128 - left) if left < 128 else []
    await flush_fifos(b)
    if not words:
        det.live = None
        return None
    # absolute TIME of the final read: now + 65536 k, within the host's bracket
    lo, hi = (c1 - c0b) / tick_s - 4, (c2 - c0) / tick_s + 4
    ks = [k for k in range(max(0, int(lo // 65536) - 1), int(hi // 65536) + 2)
          if lo <= now + 65536 * k <= hi]
    start = words[0]                           # the first edge, soon after the restart
    abs_t, prev = [], start
    for t in words[1:]:                        # reports come in time order
        prev += (t - prev) & 0xFFFF
        abs_t.append(prev)
    syn = [(t - start - bert.REPORT) // bert.TICKS for t in abs_t]
    if len(ks) != 1:
        det.params["live_bits_checked"] = None
        det.params["live_exact"] = False
        det.notes.append("bits checked unknown: the host's clock cannot tell how often TIME "
                         "wrapped; errors counted from the reports")
        real = [n for n in syn if n >= order]   # the first `order` reports: empty history
        det.live = [(len(real) + 2) // 3]      # each bit error gives up to 3 reports
        return det.live
    nbits = (now + 65536 * ks[0] - start - bert.SAMPLE) // bert.TICKS + 1
    det.params["live_bits_checked"] = nbits
    det.params["live_exact"] = now + 65536 * ks[0] - start < 65536
    det.live = [len(bert.decode(syn, order, nbits))]
    return det.live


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
    period = 1e12 / clk_hz
    if timescale_ps:
        ps = timescale_ps
    else:
        # the largest VCD unit (1/10/100 x s..ps) that divides the clock
        # period, so a viewer's sample rate is near the clock (10 ns at
        # 50 MHz), not 1 THz; 1 ps if none does
        ps = next((10 ** k for k in range(12, 0, -1)
                   if abs(period / 10 ** k - round(period / 10 ** k)) < 1e-9), 1)
    scale = period / ps
    unit = next((f"{ps // u} {n}" for u, n in ((10 ** 12, "s"), (10 ** 9, "ms"), (10 ** 6, "us"),
                                             (10 ** 3, "ns"), (1, "ps"))
                 if isinstance(ps, int) and ps % u == 0 and ps // u in (1, 10, 100)), f"{ps} ps")
    ids = [chr(33 + k) for k in range(len(recs))]
    out = ["$version PEMU record.pasm (sw/pemu/autodetect.py) $end",
           f"$comment clock {clk_hz:g} Hz, CLKDIV {recs[0].clkdiv} $end",
           f"$timescale {unit} $end", "$scope module pemu $end"]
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
