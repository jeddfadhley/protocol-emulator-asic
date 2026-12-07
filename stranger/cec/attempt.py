"""HDMI-CEC initiator on PEMU, judged by sigrok's "cec" decoder.

Engine 0 runs cec_tx.pasm: it makes every start bit, data bit, EOM bit and
the initiator's half of each ACK slot on uio[0], used as an open-drain line
(PIN_OUT = 0, the program drives PINDIRS). The host only feeds one word per
byte (SOF flag, data byte, EOM flag) and reads back one word of sampled ACK
bits per frame.

The other side of the bus is a follower device model (below, part of the
stimulus): it watches the wire and, for frames to a single device
(destination != 0xF), pulls the line low from the ACK slot's falling edge to
1.5 ms, which is how a CEC follower acknowledges. For broadcast frames it
stays silent (a broadcast ACK slot left at '1' means "accepted").
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 0                        # uio[0], open drain
CLK = 50_000_000
DIV = CLK // 10_000 - 1        # one tick = 0.1 ms
DECODER = "cec"
CHANNELS = {"cec": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "frame"

MS = CLK // 1000


class CecFollower:
    """A CEC follower that acknowledges every directly addressed frame."""

    def __init__(self, pin):
        self.pin = pin
        self.t = 0
        self.level = 1
        self.fall = 0
        self.bitpos = None     # None: waiting for a start bit
        self.byte = 0
        self.first = True
        self.dst = 0
        self.hold_until = -1
        self.acks = 0

    def step(self, wires):
        t = self.t
        self.t += 1
        lvl = (wires >> self.pin) & 1
        if lvl != self.level:
            self.level = lvl
            if lvl == 0:                       # falling edge: a new bit
                self.fall = t
                if self.bitpos == 9 and self.dst != 0xF:
                    self.hold_until = t + 3 * MS // 2      # ACK: low to 1.5 ms
                    self.acks += 1
            else:                              # rising edge: classify the bit
                low = t - self.fall
                if low > 3 * MS:
                    self.bitpos, self.byte = 0, 0
                    self.first = True
                elif self.bitpos is not None:
                    bit = 1 if low < MS else 0
                    if self.bitpos < 8:
                        self.byte = (self.byte << 1) | bit
                    if self.bitpos == 7 and self.first:
                        self.dst = self.byte & 0xF
                    self.bitpos += 1
                    if self.bitpos == 10:
                        self.bitpos, self.byte, self.first = 0, 0, False
        return (1 << self.pin) if t < self.hold_until else 0


def frame_words(msg):
    """One TX word per byte: bit 15 SOF, bits 14..7 data, bit 6 EOM."""
    n = len(msg)
    return [(int(i == 0) << 15) | (b << 7) | (int(i == n - 1) << 6)
            for i, b in enumerate(msg)]


async def scenario(b, rng):
    msgs = []
    for _ in range(4):
        n = rng.randint(1, 16)                 # CEC frames: header + up to 15 bytes
        msgs.append([rng.randrange(256) for _ in range(n)])
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "cec_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, in_base=PIN)
    b.gpio(CecFollower(PIN))
    await b.setup(0, prog, 0, cfg)             # PIN_OUT/PIN_OE reset to 0: released
    await b.start(1)
    for msg in msgs:
        await b.send(0, frame_words(msg), polls=10_000_000)
        (acks,) = await b.drain(0, 1, polls=10_000_000)
        want = 0 if (msg[0] & 0xF) != 0xF else (1 << len(msg)) - 1
        if acks & ((1 << len(msg)) - 1) != want:
            raise RuntimeError(f"ACK bits {acks:#x}, expected {want:#x}")
    await b.run(8 * MS)                        # the decoder ends a frame 4.1 ms after the last ACK
    return [":".join(f"{v:02x}" for v in m) for m in msgs]
