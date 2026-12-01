"""DShot: the digital throttle signal a drone's flight controller sends to
each motor's speed controller (ESC). PEMU plays the flight controller.

A DShot frame is 16 bits, most significant first: an 11-bit throttle value
(0 = motor stop, 1-47 = special commands, 48-2047 = throttle), one
"please send telemetry" bit, and a 4-bit checksum. Each bit starts with the
line going high; a short high pulse (37.5% of the bit) is a 0 and a long
one (75%) is a 1. DShot600 sends 600,000 bits a second (1.67 us per bit).

At 50 MHz the firmware (sw/programs/dshot.pasm, CLKDIV = 0) makes every bit
83 clocks (1.66 us, 0.4% fast), a 0 high for 31 clocks (0.62 us) and a 1
high for 62 clocks (1.24 us). CLKDIV = 1 gives DShot300, 3 gives DShot150.

The ESC model below is written from the DShot description, not from the
firmware: it watches the pin, measures each high pulse and each bit period
in nanoseconds, accepts a pulse only inside a tolerance window around the
nominal width, finds frame boundaries by the idle gap, counts 16 bits, and
checks the checksum. Frames that fail any check are rejected.

Not done: bidirectional DShot (inverted line, the ESC answering with
GCR-coded eRPM telemetry at 5/4 of the bit rate). That would need the pin
turned around and a second, differently timed receiver; it was not
attempted.
"""

from ..host import EngineConfig
from . import program

CLOCK_NS = 20                 # 50 MHz
DSHOT_PIN = 8                 # uo_out[0]
GAP_Y = 15                    # frame gap: 23 + 32 * (Y + 1) ticks low

BIT_TICKS, T0H_TICKS, T1H_TICKS = 83, 31, 62   # from dshot.pasm


def dshot_crc(v12):
    """The DShot checksum over the 12-bit value (throttle << 1 | telemetry)."""
    return (v12 ^ (v12 >> 4) ^ (v12 >> 8)) & 0xF


def dshot_frame(throttle, telemetry=False, bad_crc=False):
    """The 16-bit frame for a throttle value (0-2047). bad_crc flips the
    checksum, as a corrupted frame would arrive."""
    assert 0 <= throttle <= 2047
    v = throttle << 1 | int(bool(telemetry))
    crc = dshot_crc(v) ^ (0xF if bad_crc else 0)
    return v << 4 | crc


class DshotEsc:
    """An ESC's DShot input. A monitor: watches `pin`, drives nothing.

    Spec timing at `bitrate`: bit time T, a 0 is high 0.375 T, a 1 high
    0.75 T. A high pulse is accepted as a 0 or a 1 if it is within
    +-`tol` x T of the nominal width; a bit period (rising edge to rising
    edge inside a frame) must be within +-`period_tol` x T. A low longer
    than 2 T ends a frame. A frame is accepted only with exactly 16 bits,
    every pulse valid and a correct checksum.

    `frames` gets (throttle, telemetry) for each accepted frame, `rejected`
    gets (reason, raw bits) for the others. `highs` / `periods` keep every
    measured width in clocks, for timing checks."""

    def __init__(self, pin, bitrate=600_000, clock_ns=CLOCK_NS, tol=0.08, period_tol=0.05):
        self.pin, self.clock_ns = pin, clock_ns
        self.T = 1e9 / bitrate
        self.tol, self.period_tol = tol, period_tol
        self.frames, self.rejected = [], []
        self.highs, self.periods, self.gaps = [], [], []
        self.t = 0
        self.level = 0
        self.rise = self.fall = None
        self.bits, self.bad = [], None

    def _ns(self, clocks):
        return clocks * self.clock_ns

    def step(self, wires):
        v = (wires >> self.pin) & 1
        t = self.t
        if v and not self.level:                       # rising edge
            if self.bits and self.rise is not None:
                p = t - self.rise
                self.periods.append(p)
                if abs(self._ns(p) - self.T) > self.period_tol * self.T and not self.bad:
                    self.bad = f"bit period {self._ns(p):.0f} ns"
            elif self.fall is not None:
                self.gaps.append(t - self.fall)
            self.rise = t
        elif self.level and not v and self.rise is not None:   # falling edge
            h = t - self.rise
            self.highs.append(h)
            ns = self._ns(h)
            if abs(ns - 0.375 * self.T) <= self.tol * self.T:
                self.bits.append(0)
            elif abs(ns - 0.75 * self.T) <= self.tol * self.T:
                self.bits.append(1)
            else:
                self.bits.append(None)
                self.bad = self.bad or f"high pulse {ns:.0f} ns"
            self.fall = t
        elif not v and self.bits and self._ns(t - self.fall) > 2 * self.T:
            self._end_frame()
        self.level = v
        self.t += 1
        return 0

    def _end_frame(self):
        bits, bad = self.bits, self.bad
        self.bits, self.bad = [], None
        if bad is None and len(bits) != 16:
            bad = f"{len(bits)} bits"
        if bad is None:
            w = int("".join(map(str, bits)), 2)
            if dshot_crc(w >> 4) != w & 0xF:
                bad = "checksum"
            else:
                self.frames.append((w >> 5, w >> 4 & 1))
                return
        self.rejected.append((bad, bits))


async def _send(b, words, clkdiv, bitrate):
    esc = b.monitor(DshotEsc(DSHOT_PIN, bitrate=bitrate))
    cfg = EngineConfig(clkdiv=clkdiv, set_base=DSHOT_PIN, set_count=1, out_base=DSHOT_PIN,
                       out_count=1, y=GAP_Y)
    await b.setup(0, program("dshot"), 0, cfg)
    await b.ram_write(0, words)
    await b.dma(0, 0, len(words))            # TX DMA keeps the FIFO full
    await b.start(1)
    await b.run_until(lambda: len(esc.frames) + len(esc.rejected) >= len(words),
                      limit=40_000 * (clkdiv + 1))
    return esc


async def dshot600(b):
    """DShot600 at real speed: stop (0), the lowest throttle (48), mid
    throttles with and without the telemetry bit, full throttle (2047) and a
    command (13, with telemetry as commands require), plus one frame whose
    checksum the host got wrong, which the ESC must reject. Every pulse and
    bit period is checked against the clock counts and the spec."""
    want = [(0, 0), (48, 0), (1046, 1), (2047, 0), (13, 1), (777, 0), (1500, 1)]
    words = [dshot_frame(t, k) for t, k in want]
    bad_at = 5
    words[bad_at] = dshot_frame(*want[bad_at], bad_crc=True)
    esc = await _send(b, words, clkdiv=0, bitrate=600_000)
    assert esc.frames == want[:bad_at] + want[bad_at + 1:], esc.frames
    assert [r for r, _ in esc.rejected] == ["checksum"], esc.rejected
    # exact timing: every high is 31 or 62 clocks, every bit 83 clocks
    assert set(esc.highs) == {T0H_TICKS, T1H_TICKS}, set(esc.highs)
    assert set(esc.periods) == {BIT_TICKS}, set(esc.periods)
    gap = 23 + 32 * (GAP_Y + 1)                  # low after a frame's last bit
    assert all(g >= gap for g in esc.gaps), esc.gaps


async def dshot300(b):
    """The same firmware at CLKDIV = 1 is DShot300 (3.32 us bits), accepted
    by an ESC model set to 300 kbit/s. Also: a 600 kbit/s ESC rejects
    every one of those frames (pulses twice too long), so the model really
    measures widths."""
    want = [(48, 1), (2047, 1), (1234, 0)]
    words = [dshot_frame(t, k) for t, k in want]
    fast = b.monitor(DshotEsc(DSHOT_PIN, bitrate=600_000))
    esc = await _send(b, words, clkdiv=1, bitrate=300_000)
    assert esc.frames == want, esc.frames
    assert not esc.rejected, esc.rejected
    assert set(esc.highs) == {2 * T0H_TICKS, 2 * T1H_TICKS}
    assert set(esc.periods) == {2 * BIT_TICKS}
    assert not fast.frames and len(fast.rejected) == len(words), (fast.frames, fast.rejected)


SCENARIOS = [dshot600, dshot300]
