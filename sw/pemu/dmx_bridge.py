"""DMX512 in, WS2812 out, with no host after setup: engine 0 runs
dmx_bridge_rx (full clock speed), engine 1 runs ws2812_bridge (CLKDIV 5),
and the kept channels pass through the packet RAM (docs/bridge.md).

Runs on any bench (Python model or RTL). The latency of every frame is
measured from the falling edge of the start bit of the last kept slot on
the DMX pin to the first rising edge of that frame on the WS2812 pin.
"""

import random

from .host import EngineConfig
from .scenarios import program

DMX_PIN = 10        # ui_in[2]
LED_PIN = 13        # uo_out[5]
CLKDIV_A = 0
CLKDIV_B = 5        # 10 ticks of 120 ns: 1.2 us WS2812 bits
TIMEOUT = 2000      # 40 us at CLKDIV 0
PAD = 0xFFFF
JUNK = 0xA000
BIT = 200           # clocks per DMX bit at 50 MHz (4 us)

# Latency in clocks from the start-bit edge of the last kept slot to the
# first WS2812 rising edge, when engine 1 is waiting (docs/bridge.md):
#   A_FIXED + B_TICKS * (CLKDIV_B + 1) + qb,  qb in [0, CLKDIV_B]
# A_FIXED: 3 clocks for the edge to reach the engine (1 to ui_in in the
# bench, 2 in the synchronizer), then A's ticks from the start-bit wait to
# `set flag` (9.5 bits = 1900, then 19), then 1 for B to see the flag.
# B_TICKS: B's `wait` tick to the tick that drives the line high (10),
# then 1 clock for the pin to show it.
A_TICKS = 1919
B_TICKS = 10


def latency_window(clkdiv_b=CLKDIV_B):
    lo = 3 + A_TICKS + 1 + B_TICKS * (clkdiv_b + 1) + 1
    return lo, lo + clkdiv_b


class DmxSource:
    """A DMX512 controller on ui_in[2], with random timing inside the
    standard: break, mark after break, slots (start bit, 8 data bits LSB
    first, 2 stop bits) with random marks between them, a bit time of
    196-204 clocks (3.92-4.08 us) chosen per frame, and at least 1,204 us
    from one break to the next (the standard's minimum). `starts[k]` lists the
    clock of every slot's start-bit edge in frame k."""

    def __init__(self, frames, rng, lead=500, bits=(196, 204), brk=(4500, 7000),
                 mab=(450, 900), mtbs=(0, 300), idle=(0, 3000)):
        self.level, self.t, self.k = 1, 0, 0
        self.edges = []        # (clock, new level)
        self.starts = []
        t, prev = lead, None
        for slots in frames:
            if prev is not None:
                t = max(t, prev + 60_200)
            t += rng.randint(*idle)
            prev = t
            self.edges.append((t, 0))
            t += rng.randint(*brk)
            self.edges.append((t, 1))
            t += rng.randint(*mab)
            bit = rng.randint(*bits)
            st = []
            for v in slots:
                st.append(t)
                level = 1
                for b in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]:
                    if b != level:
                        self.edges.append((t, b))
                        level = b
                    t += bit
                t += rng.randint(*mtbs)
            self.starts.append(st)
        self.end = t + 4 * BIT

    def step(self, wires):
        while self.k < len(self.edges) and self.edges[self.k][0] <= self.t:
            self.level = self.edges[self.k][1]
            self.k += 1
        self.t += 1
        return self.level

    @property
    def done(self):
        return self.t >= self.end


class LineRecorder:
    """Every change on one output pin: (clock, new level)."""

    def __init__(self, pin):
        self.pin, self.t, self.prev, self.changes = pin, 0, None, []

    def step(self, wires):
        v = (wires >> self.pin) & 1
        if v != self.prev:
            if self.prev is not None:
                self.changes.append((self.t, v))
            self.prev = v
        self.t += 1
        return 0

    def rises(self):
        return [t for t, v in self.changes if v == 1]


def ws2812_frames(changes, clkdiv_b=CLKDIV_B, gap=None):
    """Split the WS2812 line into frames (a low longer than `gap` clocks
    ends one) and decode each: a bit is high for 3 ticks (0) or 6 (1), and
    the next bit starts 10 ticks after a 0 and 11 after a 1. Returns [(first rise clock, bytes)]."""
    tick = clkdiv_b + 1
    gap = gap or 40 * tick
    out, bits, first, last_rise = [], [], None, None
    for (t, v), nxt in zip(changes, changes[1:] + [(None, None)]):
        if v != 1:
            continue
        if last_rise is not None and t - last_rise > gap:
            out.append((first, _bytes(bits)))
            bits, first = [], None
        if first is None:
            first = t
        elif t - last_rise != (11 if bits[-1] else 10) * tick:   # a 1 is 6 + 5 ticks
            raise AssertionError(f"bit period {t - last_rise} at {t}")
        high = (nxt[0] - t) if nxt[0] is not None else None
        if high == 3 * tick:
            bits.append(0)
        elif high == 6 * tick:
            bits.append(1)
        else:
            raise AssertionError(f"high for {high} clocks at {t}")
        last_rise = t
    if first is not None:
        out.append((first, _bytes(bits)))
    return out


def _bytes(bits):
    assert len(bits) % 8 == 0, len(bits)
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


def make_frames(rng, n, first, count, extra=(0, 3)):
    """n DMX frames of slot values: start code 0, then channels 1 ..
    first + count - 1 + a random 0-3 more."""
    return [[0] + [rng.randrange(256) for _ in range(first + count - 1 + rng.randint(*extra))]
            for _ in range(n)]


async def setup(b, first, count, base=0, junk=True):
    """Load both engines, fill the ring with junk, put the 4 pads at BASE,
    start both channels and both engines. Nothing else touches the chip."""
    await b.setup(0, program("dmx_bridge_rx"), 0,
                  EngineConfig(clkdiv=CLKDIV_A, in_base=DMX_PIN, jmp_pin=DMX_PIN,
                               in_right=True, timeout=TIMEOUT, crc_init=count))
    await b.setup(1, program("ws2812_bridge"), 0,
                  EngineConfig(clkdiv=CLKDIV_B, side_base=LED_PIN, autopull=True,
                               pull_thresh=8, crc_init=8 * count - 1))
    if junk:
        start = (base + 4) % 1024
        await b.ram_write(start, [JUNK | ((start + i) % 1024) for i in range(1020)]
                          if junk is True else [JUNK | ((start + i) % 1024) for i in range(junk)])
    await b.ram_write(base, [PAD] * 4)
    await b.push(0, first + count - 1)
    await b.dma_wide(1, base, 0x7FF)
    await b.dma_wide(0, (base + 4) % 1024, 0x7FF, rx=True)
    await b.run(40)
    watch = b.monitor(RestartWatch(b)) if hasattr(b, "monitor") else None
    await b.start(3)
    return watch


class RestartWatch:
    """Finds the clock in which the engines restart (the CTRL write's pulse),
    on the model or the RTL, so that both benches can start the DMX source the
    same number of clocks later and be compared clock for clock. On a bench
    where the pulse cannot be seen (gate level), `at` stays None."""

    def __init__(self, b):
        self.t, self.at = 0, None
        if hasattr(b, "core"):
            self.probe = lambda: b.core.pulses[0][1]
        else:
            try:
                sig = b.dut.user_project.u_core.restart
                self.probe = lambda: (int(sig.value) >> 1) & 1
            except AttributeError:
                self.probe = None

    def step(self, wires):
        if self.at is None and self.probe is not None and self.probe():
            self.at = self.t
        self.t += 1
        return 0


async def run(b, frames, first, count, rng, base=0, junk=True, trace=None, align=60, **src):
    """Set up, then play `frames` on the DMX pin, starting `align` clocks
    after the engines restart. Returns (source, led)."""
    watch = await setup(b, first, count, base, junk)
    if watch.probe is not None:
        await b.run_until(lambda: watch.at is not None, 10_000)
        assert watch.t - watch.at <= align, (watch.t, watch.at)
        await b.run(align - (watch.t - watch.at))
    dmx = DmxSource(frames, rng, **src)
    dmx.aligned = watch.probe is not None
    b.ui(dmx, DMX_PIN - 8)
    led = b.monitor(LineRecorder(LED_PIN))
    if trace is not None:
        b.monitor(trace)
    await b.run_until(lambda: dmx.done, dmx.end + 10)
    await b.run(8 * count * 10 * (CLKDIV_B + 1) + 3000)
    return dmx, led


def check(dmx, led, frames, first, count):
    """The strip got exactly channels first .. first + count - 1 of every
    frame, frame by frame. Returns the latency of every frame (clocks)."""
    got = ws2812_frames(led.changes)
    want = [f[first:first + count] for f in frames]
    assert [g for _, g in got] == want, _diff(got, want)
    return [t - dmx.starts[k][first + count - 1] for k, (t, _) in enumerate(got)]


def _diff(got, want):
    for k, ((t, g), w) in enumerate(zip(got, want)):
        if g != w:
            return f"frame {k} (rise {t}): got {g}, want {w}"
    return f"frames: got {len(got)}, want {len(want)}"


def random_case(seed, n):
    """A run's parameters from a seed: N, M, ring base and the frames."""
    rng = random.Random(f"dmx-bridge-{seed}")
    first = rng.randint(1, 12)
    count = rng.choice([3, 6, 9, 12])
    base = rng.randrange(1024)
    return rng, first, count, base, make_frames(rng, n, first, count)


async def case_on(b, seed, n):
    """Run random case `seed` (n frames) on bench b and check it. When the
    bench shows the restart pulse (model, RTL), run the same case on a fresh
    model too and require the same WS2812 line, change for change, to the
    clock. Returns (latencies, matched the model)."""
    from .bench import ModelBench
    rng, first, count, base, frames = random_case(seed, n)
    junk = n * (count + 4 + 8) + 16
    dmx, led = await run(b, frames, first, count, rng, base=base, junk=junk)
    lat = check(dmx, led, frames, first, count)
    lo, hi = latency_window()
    assert all(lo <= t <= hi for t in lat), (lat, lo, hi)
    if not hasattr(b, "core") and dmx.aligned:
        rng2, first2, count2, base2, frames2 = random_case(seed, n)
        m = ModelBench()
        dmx2, led2 = await run(m, frames2, first2, count2, rng2, base=base2, junk=junk)
        assert led.changes == led2.changes, (led.changes[:8], led2.changes[:8])
        assert check(dmx2, led2, frames2, first2, count2) == lat
        return lat, True
    return lat, False
