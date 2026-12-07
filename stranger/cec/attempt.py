"""HDMI-CEC initiator on PEMU, judged by sigrok's "cec" decoder.

The firmware (cec_tx.pasm, engine 0) drives the open-drain CEC line on
pin 0 (uio[0]): start bit, data bits, EOM and the initiator's ACK bit, all
timed by the engine. The host only pushes one word per byte (SOM flag,
byte, EOM). The other side of the bus, a CEC follower that acknowledges
directed frames by holding the ACK bit low, is the stimulus `Follower`
below (a bench GPIO device that pulls the wire low, like a real follower
on the open-drain bus).

Chip clock: CLK (1 MHz by default; CEC needs only 0.1 ms resolution, and
the Python model runs ~75k clocks/s, so 50 MHz would take minutes per
frame). The firmware is clock-independent: CLKDIV = CLK / 10 kHz - 1.
Set PEMU_CEC_CLK=50e6 to check the same run at 50 MHz (slow).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK = float(os.environ.get("PEMU_CEC_CLK", "1e6"))
PIN = 0                        # uio[0], open drain
DIV = int(round(CLK / 10_000)) - 1     # one tick = 0.1 ms
DECODER = "cec"
CHANNELS = {"cec": PIN}
OPTIONS = {}
SAMPLERATE = CLK
ANNOTATION = "frame"
FRAMES = int(os.environ.get("PEMU_CEC_FRAMES", "8"))


class Follower:
    """A CEC follower on the wire: decodes the bit pulses it sees and, for
    a frame not sent to the broadcast address (destination 0xF), holds the
    ACK bit of every block low to 1.5 ms (logical 0 = ACK)."""

    def __init__(self, pin, clk):
        self.pin, self.ms = pin, clk / 1000.0
        self.t = 0
        self.prev = 1
        self.fall = 0
        self.idx = None            # bit index within the frame (None: no frame)
        self.header = 0
        self.release_at = None     # pulling the line low until this clock

    def step(self, wires):
        self.t += 1
        lvl = (wires >> self.pin) & 1
        if self.prev and not lvl:                      # falling edge
            self.fall = self.t
            if self.idx is not None and self.idx % 10 == 9 and (self.header & 0xF) != 0xF:
                self.release_at = self.t + int(1.5 * self.ms)
        elif lvl and not self.prev:                    # rising edge
            low = (self.t - self.fall) / self.ms
            if low > 3.0:                               # start bit
                self.idx, self.header = 0, 0
            elif self.idx is not None:
                bit = 1 if low < 1.0 else 0
                if self.idx < 8:
                    self.header = (self.header << 1) | bit
                self.idx += 1
        self.prev = lvl
        if self.release_at is not None:
            if self.t < self.release_at:
                return 1 << self.pin
            self.release_at = None
        return 0


def message(rng):
    """One CEC frame: header (random initiator/destination) and 0-15 more
    bytes (opcode and operands), all random."""
    n = rng.randint(0, 15)
    return [rng.randrange(256)] + [rng.randrange(256) for _ in range(n)]


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "cec_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, side_base=PIN)
    b.gpio(Follower(PIN, CLK))
    await b.setup(0, prog, 0, cfg)          # PIN_OUT/PIN_OE stay 0: released
    await b.start(1)
    frames = [message(rng) for _ in range(FRAMES)]
    words = []
    for f in frames:
        for i, v in enumerate(f):
            words.append((i == 0) << 15 | v << 7 | (i == len(f) - 1) << 6)
    # One block takes 24 ms; a STATUS poll takes 3 clocks. Allow ~1 s.
    await b.send(0, words, polls=int(CLK // 3) + 100_000)
    # Up to 5 blocks still queued (FIFO + OSR), plus a gap and start bit,
    # plus the decoder's 4.1 ms ACK window after the last bit.
    await b.run(int(CLK * (5 * 0.025 + 0.013 + 0.0045 + 0.010)))
    return [":".join(f"{v:02x}" for v in f) for f in frames]
