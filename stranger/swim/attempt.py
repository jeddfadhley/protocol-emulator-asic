"""SWIM (STM8 Single Wire Interface Module), host side, low speed.

The firmware (swim_tx.pasm, engine 0) sends every host frame (start bit,
command or byte, parity it computes itself) on GPIO pin 0, open drain, and
reads the target's ACK bit. The target (an STM8 model below, a bench GPIO
device) decodes the frames, checks the parity and drives the ACK on the same
wire, as a real target does.

Messages: write-on-the-fly transactions (WOTF, byte count N, 24-bit address,
N data bytes) with random N, address and data, plus an occasional system
reset command (SRST), all from rng. The checked annotation class is
"byte-write": the decoder's text for every host frame (commands and bytes).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR, A_FLAGS   # noqa: E402

PIN = 0                        # uio[0]: open drain with pull-up
DIV = 5                        # 6 clocks per tick = one SWIM clock (8.33 MHz)
BIT = 22 * (DIV + 1)           # 132 clocks per bit
DECODER = "swim"
CHANNELS = {"swim": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "byte-write"

SRST, ROTF, WOTF = 0, 1, 2


class Stm8Target:
    """The target end of SWIM: decodes host frames by pulse width, checks
    parity and answers each frame with an ACK bit ('1': 2 SWIM clocks low)
    starting one SWIM clock after the parity bit ends; NACK ('0') on a parity
    or start-bit error. Follows the command/count/address/data framing."""

    def __init__(self, pin, bit):
        self.pin, self.bit = pin, bit
        self.t = 0
        self.prev = 1
        self.fall = None
        self.bits = []
        self.state = "CMD"
        self.count = 0
        self.ack_at = None     # (start clock, low clocks)
        self.driving = False
        self.log = []          # (state, value, parity_ok)

    def frame_len(self):
        return 5 if self.state == "CMD" else 10

    def step(self, wires):
        self.t += 1
        v = (wires >> self.pin) & 1
        if self.ack_at is not None:
            start, low = self.ack_at
            if start <= self.t < start + low:
                self.driving = True
                self.prev = v
                return 1 << self.pin
            if self.t >= start + low and v == 1:   # own pulse over, wire back high
                self.ack_at = None
                self.driving = False
                self.fall = None
            self.prev = v
            return 0
        if self.prev == 1 and v == 0:
            self.fall = self.t
        elif self.prev == 0 and v == 1 and self.fall is not None:
            low = self.t - self.fall
            self.bits.append(1 if low < self.bit // 2 else 0)
            if len(self.bits) == self.frame_len():
                self.end_frame()
        self.prev = v
        return 0

    def end_frame(self):
        b = self.bits
        self.bits = []
        value = 0
        for x in b[1:-1]:
            value = value << 1 | x
        ok = b[0] == 0 and (sum(b[1:-1]) & 1) == b[-1]
        self.log.append((self.state, value, ok))
        # ACK bit: starts one SWIM clock after the parity bit's 22 clocks.
        self.ack_at = (self.fall + self.bit + self.bit // 22,
                       2 * self.bit // 22 if ok else 20 * self.bit // 22)
        if not ok:
            return
        if self.state == "CMD":
            if value in (ROTF, WOTF):
                self.state = "N"
        elif self.state == "N":
            self.count, self.state = value, "A1"
        elif self.state == "A1":
            self.state = "A2"
        elif self.state == "A2":
            self.state = "A3"
        elif self.state == "A3":
            self.state = "D"
        else:
            self.count -= 1
            if self.count == 0:
                self.state = "CMD"


def frame(nbits, value):
    """TX word: [15:12] bit count, [11] start bit 0, then the bits MSB first."""
    return nbits << 12 | (value & ((1 << nbits) - 1)) << (11 - nbits)


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "swim_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       in_base=PIN, jmp_pin=PIN, crc_out=True, crc_poly=0x8000,
                       timeout=200)
    target = b.gpio(Stm8Target(PIN, BIT))
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)       # open drain: value 0, drive by direction
    await b.start(1)

    words, want = [], []
    for _ in range(rng.randint(4, 7)):
        if rng.random() < 0.2:
            words.append(frame(3, SRST))
            want.append("0x00")
            continue
        n = rng.randint(1, 8)
        addr = rng.randrange(1 << 24)
        data = [rng.randrange(256) for _ in range(n)]
        msg = [n, addr >> 16, (addr >> 8) & 0xFF, addr & 0xFF] + data
        words.append(frame(3, WOTF))
        want.append("0x%02x" % WOTF)
        words += [frame(8, v) for v in msg]
        want += ["0x%02x" % v for v in msg]
    await b.send(0, words)
    # the last frames are still in the FIFO: run until the target has
    # answered every frame, then one more bit time of idle
    await b.run_until(lambda: len(target.log) == len(words) and target.ack_at is None,
                      limit=len(words) * 20 * BIT)
    await b.run(2 * BIT)
    flags = await b.read(A_FLAGS, pop=False)
    if flags & 3:
        raise RuntimeError(f"target did not ACK every frame (flags {flags:#x})")
    if len(target.log) != len(words) or not all(ok for _, _, ok in target.log):
        raise RuntimeError(f"target saw {target.log}")
    return want
