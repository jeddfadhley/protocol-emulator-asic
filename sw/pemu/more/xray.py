"""The timing X-ray: PEMU measures how other chips are built inside.

PEMU's timing is exact to the clock (20 ns at 50 MHz), and that is proven
(docs/verification.md). So PEMU can make a waveform that is wrong in a
precisely known way - a UART bit 3 % too short, a WS2812 pulse 140 ns long,
a 0.8 us glitch in the middle of a data bit - and watch how another chip
reacts. Sweeping the distortion over two axes gives a "shmoo" map: where
the chip still understands and where it stops. The shape of that map gives
away the chip's insides: how often it samples each bit, where in the bit,
whether it takes a majority vote, how fast its own clock runs.

How one measurement ("shot") works, all on the chip, no host timing:
  stimulus  engine 1 runs `replay` (sw/programs/replay.pasm): the packet RAM
            holds an edge list, played out on uo_out[0] (pin 8) by DMA with
            every edge on its clock.
  response  engine 0 reads the device's answer on ui_in[1] (pin 9), into
            the other end of the packet RAM by the second DMA channel:
            `record` (edge times, for a WS2812's forwarded data) or
            `uart_rx` (bytes, for a UART that echoes).
  host      writes the edge list, starts both engines in the same clock,
            waits, reads the response words. It never touches the timing.
The RAM is split: stimulus words first, response words after them.

Everything above the shot (probes, sweeps, the models fitted to the maps)
is ordinary Python in xray_fit.py, and runs unchanged on the Python model
(ModelBench with the real firmware), on a direct simulation without the chip
(DirectLink, for big statistics) and on real hardware (pemu/xray_cli.py).

Pins: stimulus uo_out[0] (pin 8), response ui_in[1] (pin 9).
"""

import math
import random

from ..host import EngineConfig, ctrl
from ..model import A_CTRL, A_PIN_CLR, A_PIN_SET, RAM_WORDS
from . import program
from .xray_devices import UartEcho, Wire, Ws2812, drive

STIM_PIN = 8            # uo_out[0]
RESP_PIN = 9            # ui_in[1]
MIN_GAP = 8             # replay: ticks between edges (record takes 6)
MAX_GAP = 65535
CLK_NS = 20.0           # one clock at 50 MHz
BENCH_OFFSET = 20       # record tick -> stimulus timeline, on the model bench
                        # (measured by calibrate(); see PemuLink)


class ProbeError(ValueError):
    """A stimulus PEMU cannot play (edges closer than 8 clocks, ...)."""


# ======================================================================
# Waveforms -> edge lists
# ======================================================================

class Wave:
    """A logic waveform made of (time, level) breakpoints, times in clocks
    (floats): the level is `level` from `time` on. Times are rounded to
    whole clocks only at the end, each from its absolute value, so rounding
    errors never accumulate."""

    def __init__(self, idle):
        self.idle = idle
        self.points = []

    def add(self, t, level):
        self.points.append((t, level))
        return self

    def level_at(self, t, pts=None):
        v = self.idle
        for pt, lv in (pts or self.points):
            if pt <= t:
                v = lv
            else:
                break
        return v

    def invert(self, t0, t1):
        """Invert the line over [t0, t1) (a glitch)."""
        pts = sorted(self.points)
        times = sorted({p for p, _ in pts} | {t0, t1})
        out = []
        for t in times:
            v = self.level_at(t, pts)
            out.append((t, v ^ 1 if t0 <= t < t1 else v))
        self.points = out
        return self

    def edges(self):
        """Toggle times (integer clocks), merged and checked."""
        pts = sorted(self.points)
        out, level = [], self.idle
        for t, v in pts:
            if v != level:
                out.append(int(math.floor(t + 0.5)))
                level = v
        # two toggles on the same clock cancel
        merged = []
        for t in out:
            if merged and merged[-1] == t:
                merged.pop()
            else:
                merged.append(t)
        return merged


class Stim:
    """One shot's stimulus: the line starts at `level0` and toggles at each
    clock in `edges` (absolute, from the shot's start; the first edge is
    after the lead-in)."""

    def __init__(self, level0, edges, meta=None):
        self.level0, self.edges, self.meta = level0, list(edges), meta or {}
        prev = 0
        for t in self.edges:
            gap = t - prev
            if gap < MIN_GAP or gap > MAX_GAP:
                raise ProbeError(f"edge gap {gap} clocks outside {MIN_GAP}..{MAX_GAP}")
            prev = t

    def words(self):
        """The replay words, in record's format: the level after the first
        edge (the inverse of the starting level), then the intervals."""
        prev, out = 0, [1 - self.level0]
        for t in self.edges:
            out.append(t - prev)
            prev = t
        return out

    @property
    def end(self):
        return self.edges[-1] if self.edges else 0

    def level_at(self, t):
        return self.level0 ^ (sum(1 for e in self.edges if e <= t) & 1)


def uart_wave(w, t0, byte, bit, stop=1.0):
    """Add one 8N1 frame (LSB first) to a Wave, start bit at t0, bit time
    `bit` clocks (float), stop bit `stop` bits long; the line idles high."""
    bits = [0] + [(byte >> i) & 1 for i in range(8)]
    for i, b in enumerate(bits):
        w.add(t0 + i * bit, b)
    w.add(t0 + 9 * bit, 1)
    return t0 + (9 + stop) * bit


# ======================================================================
# Responses
# ======================================================================

class Response:
    """What came back from one shot.
    edges: [(t, level)] changes of the device's output in the stimulus
    timeline (record mode); level0: its level at the start.
    bytes: bytes received (uart modes); framing: a framing error was seen."""

    def __init__(self, level0=None, edges=(), data=(), framing=False, words=0):
        self.level0, self.edges = level0, list(edges)
        self.bytes, self.framing, self.words = list(data), framing, words

    def pulses(self, level=1):
        """(start, width) of every pulse at `level` (complete pulses only)."""
        out, start = [], None
        cur = self.level0
        for t, v in self.edges:
            if v == level and cur != level:
                start = t
            elif v != level and cur == level and start is not None:
                out.append((start, t - start))
                start = None
            cur = v
        return out


# ======================================================================
# Links: how a shot reaches a device
# ======================================================================

def _replay_cfg():
    return EngineConfig(clkdiv=0, out_base=STIM_PIN, out_count=1, out_right=True, autopull=True)


def _record_cfg():
    return EngineConfig(clkdiv=0, in_base=RESP_PIN, autopush=True, push_thresh=16)


def _uart_rx_cfg(clkdiv, pin):
    return EngineConfig(clkdiv=clkdiv, in_base=pin, jmp_pin=pin, in_right=True)


class PemuLink:
    """Shots through PEMU itself, with the real firmware. `b` is anything
    with the bench/host API of sw/pemu/hostapi.py: ModelBench (the Python
    model), the cocotb RTL bench, or the board adapter in xray_cli.py.

    Modes for the response engine (engine 0):
      "record"  record.pasm on pin 9: the device's output edges
      "uart"    uart_rx.pasm on pin 9 at CLKDIV rx_div: the bytes it sends
      "self"    uart_rx.pasm on pin 8 itself, in loopback (CTRL.LOOPBACK):
                PEMU's own receiver is the device under test. No wiring.
    `offset`: record tick minus stimulus time of the same edge. On the model
    bench it is 20 clocks (fixed by how replay and record start: replay
    plays its first edge word 1 + 10 ticks after its starting level; then
    the device answers on its next clock, and the 2-flop input
    synchronizer); on hardware run calibrate() with a wire from pin 8 to
    pin 9.
    """

    def __init__(self, b, offset=BENCH_OFFSET):
        self.b, self.offset = b, offset
        self.mode = None
        self.clocks = 0            # clocks spent in shots (for reports)
        self.shots = 0
        self.edges_played = 0

    async def _set_mode(self, mode, rx_div, level0):
        b = self.b
        if self.mode == (mode, rx_div):
            return
        await b.write(A_CTRL, 0)
        await b.setup(1, program("replay"), 0, _replay_cfg())
        if mode == "record":
            await b.setup(0, program("record"), 0, _record_cfg())
        else:
            pin = STIM_PIN if mode == "self" else RESP_PIN
            await b.setup(0, program("uart_rx"), 0, _uart_rx_cfg(rx_div, pin))
        # the line's idle level before the first shot
        await b.write(A_PIN_SET if level0 else A_PIN_CLR, 1 << STIM_PIN)
        if self.mode is None:
            await b.run(2000)                 # let a device see the idle line
            if mode == "uart":
                await self._settle(rx_div)
        self.mode = (mode, rx_div)

    async def _settle(self, rx_div, tries=40):
        """Wait until a UART device has stopped talking. From the chip's
        reset until the idle level is set above, the stimulus pin is low:
        a UART sees a "break" and may receive (and echo) a string of 0x00
        bytes. On a real board that takes many milliseconds of link time,
        so those echoes would arrive during the first shots and spoil
        them. Listen with uart_rx in 32-bit windows until one is silent."""
        b = self.b
        window = 32 * 8 * (rx_div + 1)
        for _ in range(tries):
            await b.write(A_CTRL, ctrl(flush=1))
            await b.dma(0, 0, 64, rx=True)
            await b.write(A_CTRL, ctrl(enable=1, restart=1))
            await b.run(window)
            await b.write(A_CTRL, 0)
            addr, _ = await b.dma_state(0)
            if addr == 0:
                return
        raise RuntimeError("the device on pin 9 never went quiet")

    async def shot(self, stim, mode="record", rx_div=0, tail=300, resp_cap=None, after=0):
        """Play `stim`; return the Response. `after`: no response edge can
        come before this stimulus time (used to unwrap 16-bit intervals)."""
        b = self.b
        await self._set_mode(mode, rx_div, stim.level0)
        words = stim.words()
        n = len(words)
        cap = resp_cap or (RAM_WORDS - n)
        if n + cap > RAM_WORDS:
            raise ProbeError(f"{n} stimulus + {cap} response words do not fit in the RAM")
        loop = mode == "self"
        await b.write(A_CTRL, ctrl(flush=3))
        await b.ram_write(0, words)
        await b.flag_clr(1)
        await b.dma(1, 0, n)
        await b.dma(0, n, cap, rx=True)
        await b.write(A_CTRL, ctrl(enable=3, loopback=loop, restart=3))
        await b.run(stim.end + tail + 12)
        await b.write(A_CTRL, ctrl(loopback=loop))
        addr, _ = await b.dma_state(0)
        got = await b.ram_read(n, (addr - n) % RAM_WORDS)
        framing = bool(await b.flags() & 1)
        self.clocks += stim.end + tail
        self.shots += 1
        self.edges_played += len(stim.edges)
        if mode == "record":
            return self._edges(got, max(after, stim.meta.get("after", 0)))
        return Response(data=[w & 0xFF for w in got], framing=framing, words=len(got))

    def _edges(self, got, after):
        if not got:
            return Response(level0=None, edges=[])
        level = 1 - (got[0] & 1)            # record: word 0 is the level after the first edge
        out, e = [], -1                     # record: the first interval is from tick -1
        for i, iv in enumerate(got[1:]):
            e += iv
            if i == 0:                      # unwrap a first interval longer than 16 bits:
                while e - self.offset < after - 2000:   # no answer comes before `after`
                    e += 65536
            level ^= 1
            out.append((e - self.offset, level))
        return Response(level0=1 - (got[0] & 1), edges=out, words=len(got))

    async def calibrate(self, stim=None):
        """With a wire (or the Wire model) from pin 8 to pin 9, find the
        offset that maps record ticks onto stimulus times; check that every
        edge came back exactly where it was sent. Returns the offset."""
        stim = stim or Stim(0, [200 + 37 * k + (k * k) % 11 for k in range(40)])
        self.offset = 0
        r = await self.shot(stim, "record")
        got = [t for t, _ in r.edges]
        if len(got) != len(stim.edges):
            raise RuntimeError(f"calibration: sent {len(stim.edges)} edges, got {len(got)}")
        diffs = {g - s for g, s in zip(got, stim.edges)}
        if len(diffs) != 1:
            raise RuntimeError(f"calibration: edge delays differ: {sorted(diffs)}")
        self.offset = diffs.pop()
        return self.offset


class DirectLink:
    """The same shots with no chip: the device model is driven straight from
    the edge list. This is what PEMU's pins do, because replay is exact to
    the clock (checked edge by edge in the tests), so it gives the same
    answers far faster. Between shots a random idle time passes, as the host
    takes a varying time on the real link, so the device's free-running clock
    meets each shot at a new phase."""

    def __init__(self, dev, seed=0, idle=(300, 3000)):
        self.dev, self.rng, self.idle = dev, random.Random(seed), idle
        self.line = 1 if isinstance(dev, UartEcho) else 0
        self.clocks = 0
        self.shots = 0
        self.edges_played = 0
        self.offset = 0

    async def shot(self, stim, mode="record", rx_div=0, tail=300, resp_cap=None, after=0):
        dev = self.dev
        o = dev.t + self.rng.randint(*self.idle)
        n_tx = len(getattr(dev, "tx_log", []))
        drive(dev, self.line, [], o)                     # idle up to the shot
        start_out = dev.out
        out = drive(dev, stim.level0, [o + e for e in stim.edges], o + stim.end + tail)
        self.line = stim.level_at(stim.end)
        self.clocks += stim.end + tail
        self.shots += 1
        self.edges_played += len(stim.edges)
        if mode == "record":
            return Response(level0=start_out, edges=[(c - o, v) for c, v in out])
        return Response(data=list(dev.tx_log[n_tx:]))


# ======================================================================
# Sweeps: full grid and row-by-row bisection
# ======================================================================

async def raster(passes, xs, ys):
    """Full grid: grid[iy][ix] = await passes(x, y)."""
    return [[await passes(x, y) for x in xs] for y in ys]


async def row_edges(passes, xs, y, start):
    """Adaptive boundary search along one row. `passes(x, y)` is assumed to
    pass on one interval of xs containing xs[start]. Returns (lo, hi): the
    indices of the first and last passing x, found by bisection on each
    side (about 2 * log2(len(xs)) shots instead of len(xs)).
    Returns None when xs[start] itself fails."""
    if not await passes(xs[start], y):
        return None

    async def search(good, bad):        # good passes, bad fails (or is out of range)
        while abs(bad - good) > 1:
            mid = (good + bad) // 2
            if await passes(xs[mid], y):
                good = mid
            else:
                bad = mid
        return good

    lo = 0 if await passes(xs[0], y) else await search(start, 0)
    hi = len(xs) - 1 if await passes(xs[-1], y) else await search(start, len(xs) - 1)
    return lo, hi


# ======================================================================
# Scenarios for the bench (small; also suitable for the RTL bench)
# ======================================================================

def _bench_device(b, dev):
    b.ui(dev, RESP_PIN - 8)
    return dev


async def xray_calibrate(b):
    """A wire from pin 8 to pin 9: every one of 60 edges comes back exactly
    where it was sent, after a fixed delay, through replay and record at
    the same time (the RAM split between the two DMA channels)."""
    wire = _bench_device(b, Wire())
    link = PemuLink(b)
    rng = random.Random(3)
    t, edges = 150, []
    for _ in range(60):
        t += rng.randint(MIN_GAP, 90)
        edges.append(t)
    off = await link.calibrate(Stim(1, edges))
    assert off == BENCH_OFFSET, off
    # the device itself saw exactly the requested intervals
    seen = [c for c, _ in wire.seen][-len(edges):]
    assert [y - x for x, y in zip(seen, seen[1:])] == [y - x for x, y in zip(edges, edges[1:])]


async def xray_self_glitch(b):
    """PEMU X-rays its own uart_rx (loopback, no wiring): 0xFF frames with a
    one-clock-resolution glitch walked across data bit 0, at every start
    phase. Every received byte equals the byte predicted from uart_rx's
    instruction timing (xray_fit.predict_uart_rx), clock for clock."""
    from .xray_fit import predict_uart_rx, self_glitch_stims, self_tail
    link = PemuLink(b)
    div = 3
    for stim in self_glitch_stims(div, k=1, positions=range(8, 30, 3), width=8, phases=4):
        r = await link.shot(stim, "self", rx_div=div, tail=self_tail(div))
        want, fe = predict_uart_rx(stim, div)
        assert (r.bytes, r.framing) == (want, fe), (stim.meta, r.bytes, want)


async def xray_ws2812_threshold(b):
    """A WS2812B-like LED with a hidden threshold: PEMU finds it by
    bisection on the high time of the bits LED 1 forwards, reading LED 1's
    data out with `record`. The result brackets the hidden threshold."""
    from .xray_fit import ws_shot, ws_decode
    dev = _bench_device(b, Ws2812(tau=5.3, ns=6, out0=4, out1=8, lat=7, rst=40, free=True, phase=0.4))
    link = PemuLink(b)
    lo, hi = 10, 50                       # high times in clocks: reads 0 / reads 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        r = await link.shot(ws_shot([mid] * 12, lead=600), "record", after=24 * 62)
        ones = ws_decode(r)
        assert ones is not None, "LED did not forward 16 bits"
        if sum(ones) == 12:
            hi = mid
        else:
            lo = mid
    # every test bit reads 1 from hi up: the threshold plus one oscillator tick
    assert 6 * 5.3 <= hi <= 7 * 5.3 + 1, hi


async def xray_uart_vote(b):
    """A UART with 16 ticks a bit and a 3-sample majority vote echoes
    through PEMU's uart_rx.
    A glitch narrower than one sample spacing cannot flip a bit (it covers
    at most one of the three votes); a wider one can."""
    from .xray_fit import uart_shot, uart_outcome
    bit = 160
    dev = _bench_device(b, UartEcho(bit, n=16, taps=(7, 8, 9), err=0.004, phase=0.2))
    link = PemuLink(b)
    rng = random.Random(5)
    div = bit // 8 - 1
    narrow = ("G", 1, 0.44, 0.045)
    wide = ("G", 1, 0.40, 0.2)
    r = await link.shot(uart_shot(narrow, 6, bit, rng), "uart", rx_div=div, tail=22 * bit)
    assert uart_outcome(narrow, 6, r) == 6, r.bytes
    r = await link.shot(uart_shot(wide, 6, bit, rng), "uart", rx_div=div, tail=22 * bit)
    assert uart_outcome(wide, 6, r) == 0, r.bytes
    assert r.bytes == dev.tx_log[-6:]               # PEMU read exactly what it sent


async def xray_self_map(b):
    """120 cells spread over PEMU's three full self maps (glitch on bit 1,
    glitch on bit 8, baud error x late rising edges), each measured with the
    real firmware and compared with the prediction from uart_rx's
    instruction timing: every byte and the framing flag must agree. For a
    bigger slice call xray_study.self_map_slice(b, count, offset)."""
    from .xray_study import self_map_slice
    res, pred, bad, shots = await self_map_slice(b, 120)
    assert not bad, bad[:2]
    assert sum(v is False for v in pred.values()) > 10      # the slice has failures to predict


SCENARIOS = [xray_calibrate, xray_self_glitch, xray_ws2812_threshold, xray_uart_vote,
             xray_self_map]
