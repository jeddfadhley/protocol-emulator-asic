"""SENT (SAE J2716, Single Edge Nibble Transmission): the one-wire link
from automotive sensors (throttle position, pressure, temperature) to an
engine controller. The chip is the receiver.

The sensor talks in clock ticks of nominally 3 us. It pulls the line low
for 5 ticks at the start of every nibble; the information is the time
from one falling edge to the next:

    calibration/sync pulse   56 ticks
    status nibble            12 + value ticks (value 0-15)
    6 data nibbles           12 + value ticks each
    CRC nibble               12 + value ticks
    pause pulse (optional)   12-768 ticks, often to make every frame the same length

The sensor's clock may be off by up to 20%, so a receiver measures the
sync pulse and scales the nibbles by it (tick = sync / 56). The CRC is the
4-bit CRC of J2716 (polynomial x^4 + x^3 + x^2 + 1, seed 0101) over the 6
data nibbles (not the status nibble), in the "recommended" form of the
2008/2010 revisions: one extra zero nibble is fed in after the data. (The
"legacy" form without the zero nibble is `crc4(..., legacy=True)`.)

The firmware (`sent_rx`) measures every falling-edge-to-falling-edge
interval to one engine tick and pushes it; the host here finds the sync
pulses, converts the nibbles and checks the CRC. `SentSensor` is a sensor
model written from the spec, with its own (possibly drifted) tick.

Pin: SENT line = ui_in[1] (pin 9), idle high.
"""

from ..host import EngineConfig
from . import program

SENT = 9            # ui_in[1]

SYNC_TICKS = 56
NIBBLE_BASE = 12
LOW_TICKS = 5
CRC_SEED = 0b0101
CRC_POLY = 0b11101  # x^4 + x^3 + x^2 + 1

# Real speed: CLKDIV = tick_us - 1 at 50 MHz gives 50 engine ticks per SENT
# tick (3 us: CLKDIV = 2). The simulations use CLKDIV = 0 and a 20-clock
# SENT tick (0.4 us at 50 MHz, 7.5x real speed): 20 engine ticks per tick.
CLKDIV_3US = 2
SIM_DIV = 0
SIM_TICK = 20       # clocks per nominal SENT tick in the simulations


def cfg(clkdiv=SIM_DIV):
    return EngineConfig(clkdiv=clkdiv, in_base=SENT, autopush=True, push_thresh=16)


# ----- CRC-4 (two independent implementations) -----

_TABLE = [0, 13, 7, 10, 14, 3, 9, 4, 1, 12, 6, 11, 15, 2, 8, 5]   # (i * x^4) mod P


def crc4(nibbles, legacy=False):
    """J2716 CRC-4 over data nibbles, table form (as in sensor datasheets)."""
    crc = CRC_SEED
    for n in nibbles:
        crc = _TABLE[crc] ^ n
    return crc if legacy else _TABLE[crc]


def crc4_bitwise(nibbles):
    """The same CRC by polynomial long division: (seed, nibbles, 0) mod P."""
    r = 0
    for n in [CRC_SEED] + list(nibbles) + [0]:
        for i in range(3, -1, -1):
            r = r << 1 | (n >> i) & 1
            if r & 0x10:
                r ^= CRC_POLY
    return r


# ----- host side: intervals to frames -----

def decode(intervals, tol=0.3):
    """Find SENT frames in a list of edge-to-edge intervals (any unit).
    A frame is a sync interval whose tick (sync / 56) makes the next 8
    intervals whole nibbles (12-27 ticks, each within `tol` ticks of a
    whole number). Pause pulses and garbage between frames are skipped.
    Returns dicts: status, data (6 nibbles), crc, crc_ok, tick (in the
    intervals' unit)."""
    frames, i = [], 0
    while i + 9 <= len(intervals):
        tick = intervals[i] / SYNC_TICKS
        ticks = [v / tick for v in intervals[i + 1:i + 9]]
        whole = [round(t) for t in ticks]
        if all(NIBBLE_BASE <= w <= NIBBLE_BASE + 15 and abs(t - w) <= tol
               for t, w in zip(ticks, whole)):
            nib = [w - NIBBLE_BASE for w in whole]
            frames.append(dict(status=nib[0], data=nib[1:7], crc=nib[7],
                               crc_ok=crc4(nib[1:7]) == nib[7], tick=tick))
            i += 9
        else:
            i += 1
    return frames


def sync_ok(frames):
    """J2716: successive calibration pulses may differ by at most 1/64."""
    return all(abs(b["tick"] - a["tick"]) <= a["tick"] / 64 for a, b in zip(frames, frames[1:]))


# ----- sensor model -----

class SentSensor:
    """A SENT sensor on a ui pin, written from J2716. `tick` is its clock
    tick in chip clocks (fractional: a fast or slow sensor clock). Frames
    are (status, [6 data nibbles]); each nibble starts with a 5-tick low
    pulse. `pause` adds a pause pulse that makes every frame `pause` ticks
    long in total. Frames listed in `bad_crc` are sent with a wrong CRC.
    After the last frame one more falling edge ends the last CRC nibble.
    Starts when `go` is set."""

    def __init__(self, frames, tick, pause=None, bad_crc=()):
        self.go, self.done = False, False
        self.level = 1
        self.sent = []
        self._plan = self._run(frames, tick, pause, set(bad_crc))

    def _run(self, frames, tick, pause, bad_crc):
        lengths = []                        # interval lengths in ticks
        for k, (status, data) in enumerate(frames):
            crc = crc4_bitwise(data) ^ (0b0110 if k in bad_crc else 0)
            nib = [status] + list(data) + [crc]
            assert all(0 <= n <= 15 for n in nib)
            f = [SYNC_TICKS] + [NIBBLE_BASE + n for n in nib]
            if pause:
                f.append(pause - sum(f))
                assert 12 <= f[-1] <= 768, "pause pulse out of range"
            lengths += f
            self.sent.append((status, list(data), crc))
        edges, t = [], 10 * tick
        for n in lengths + [0]:
            edges.append(t)
            t += n * tick
        now = 0
        for e in edges:
            fall, rise = round(e), round(e + LOW_TICKS * tick)
            while now < fall:
                yield 1
                now += 1
            while now < rise:
                yield 0
                now += 1
        for _ in range(round(20 * tick)):
            yield 1
        self.done = True
        while True:
            yield 1

    def step(self, wires):
        if self.go:
            self.level = next(self._plan)
        return self.level


# ----- scenarios -----

async def _run(b, sensor):
    sensor = b.ui(sensor, SENT - 8)
    await b.setup(0, program("sent_rx"), 0, cfg())
    await b.dma(0, 0, 100, rx=True)
    await b.start(1)
    sensor.go = True
    await b.run_until(lambda: sensor.done, limit=290_000)
    addr, _ = await b.dma_state(0)
    return sensor, await b.ram_read(0, addr)


FRAMES = [(0x0, [0x0, 0xF, 0x3, 0x9, 0xC, 0x5]),       # nibble values 0 and 15
          (0xF, [0xF, 0xF, 0x0, 0x0, 0x7, 0x8]),
          (0x4, [0x1, 0x2, 0x3, 0xA, 0xB, 0xC])]


def _check(sensor, frames, tick):
    assert [(f["status"], f["data"], f["crc"]) for f in frames] == sensor.sent, frames
    assert all(abs(f["tick"] - tick) <= 0.05 for f in frames), [f["tick"] for f in frames]
    assert sync_ok(frames)


async def sent(b):
    """Three frames from a sensor with a nominal tick (20 clocks): nibble
    values 0 and 15, every CRC right, and the measured tick within 1/400
    of a tick of the truth (one engine tick is 1/20 of a sensor tick)."""
    sensor, words = await _run(b, SentSensor(FRAMES, SIM_TICK))
    frames = decode(words)
    _check(sensor, frames, SIM_TICK)
    assert all(f["crc_ok"] for f in frames)
    assert all(w == round(w / SIM_TICK) * SIM_TICK for w in words[1:]), words  # exact intervals


async def sent_slow(b):
    """A sensor whose clock is 15% slow, sending pause pulses (every frame
    282 ticks long, as constant-length sensors do): the host scales by the
    measured sync pulse and gets every nibble; the pauses are skipped."""
    tick = SIM_TICK * 1.15
    sensor, words = await _run(b, SentSensor(FRAMES, tick, pause=282))
    frames = decode(words)
    _check(sensor, frames, tick)
    assert all(f["crc_ok"] for f in frames)
    # A receiver that assumed the nominal 20-clock tick would misread it:
    k = next(i for i, w in enumerate(words) if abs(w - SYNC_TICKS * tick) < tick)
    naive = [round(w / SIM_TICK) - NIBBLE_BASE for w in words[k + 2:k + 8]]
    assert naive != FRAMES[0][1], naive


async def sent_bad_crc(b):
    """The second frame arrives with a corrupted CRC nibble (sensor clock
    10% fast): the host flags it, and the frames around it are fine."""
    sensor, words = await _run(b, SentSensor(FRAMES, SIM_TICK * 0.9, bad_crc=[1]))
    frames = decode(words)
    _check(sensor, frames, SIM_TICK * 0.9)
    assert [f["crc_ok"] for f in frames] == [True, False, True], frames
    assert frames[1]["data"] == FRAMES[1][1] and frames[1]["crc"] != crc4(FRAMES[1][1])


assert all(crc4(d) == crc4_bitwise(d) for d in ([0] * 6, [15] * 6, [1, 2, 3, 4, 5, 6], [0, 15, 3, 9, 12, 5]))

SCENARIOS = [sent, sent_slow, sent_bad_crc]
