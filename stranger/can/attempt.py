"""CAN 2.0 (classic, standard and extended data frames) sent by PEMU.

Firmware can_tx.pasm (engine 0) makes every bit on the wire: bit timing
(500 kbit/s, 100 clocks per bit), bit stuffing, the CRC-15 (computed by the
engine's CRC unit as the bits go out, then sent and stuffed), the delimiters,
EOF and intermission. The host only packs the frame's header and data fields
(SOF, identifier, RTR/SRR/IDE, reserved bits, DLC, data bytes; unstuffed, no
CRC) into words, preceded by their bit count - 1.

The other side: a receiving CAN node on the same wire (an open-collector
GPIO with a pull-up, so the bus is a wired AND), modelled by AckNode below.
It samples the bus, destuffs, follows the frame and pulls the line dominant
for the ACK slot, as every CAN receiver does.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET, A_PIN_OE  # noqa: E402

PIN = 0                       # uio[0]: the CAN bus line (wired AND)
DIV = 4                       # 5 clocks per tick, 20 ticks per bit
CLOCKS_PER_BIT = 20 * (DIV + 1)
DECODER = "can"
CHANNELS = {"can_rx": PIN}
OPTIONS = {"nominal_bitrate": 50_000_000 // CLOCKS_PER_BIT}   # 500 kbit/s
SAMPLERATE = 50e6
ANNOTATION = "data"
N_FRAMES = 12


def frame_bits(ident, ext, data):
    """Unstuffed bits from SOF through the last data bit (no CRC)."""
    def field(v, n):
        return [(v >> (n - 1 - i)) & 1 for i in range(n)]
    bits = [0]                                    # SOF
    if ext:
        bits += field(ident >> 18, 11)            # base identifier
        bits += [1, 1]                            # SRR, IDE (extended)
        bits += field(ident & 0x3FFFF, 18)        # identifier extension
        bits += [0, 0, 0]                         # RTR (data), r1, r0
    else:
        bits += field(ident, 11)
        bits += [0, 0, 0]                         # RTR (data), IDE, r0
    bits += field(len(data), 4)                   # DLC
    for b in data:
        bits += field(b, 8)
    return bits


def pack(bits):
    """[N-1, bits MSB-first in 16-bit words]."""
    words = [len(bits) - 1]
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16] + [0] * (16 - len(bits[i:i + 16]))
        words.append(int("".join(map(str, chunk)), 2))
    return words


class AckNode:
    """A CAN receiver on the bus: samples each bit at mid-cell, destuffs,
    and drives the ACK slot dominant after it has seen the CRC delimiter."""

    def __init__(self, pin, cpb):
        self.pin, self.cpb = pin, cpb
        self.t = 0
        self.state = "idle"
        self.high = 0                 # recessive clocks seen while idle
        self.acks = 0

    def _start(self):
        self.t0 = self.t
        self.raw, self.bits = [], []
        self.end = None               # destuffed index of the CRC delimiter
        self.ack_from = None

    def step(self, wires):
        v = (wires >> self.pin) & 1
        low = 0
        if self.state == "idle":
            if v == 0 and self.high >= 10 * self.cpb:
                self.state = "frame"
                self._start()
            self.high = self.high + 1 if v else 0
        elif self.state == "frame":
            c = self.t - self.t0
            if c % self.cpb == self.cpb // 2:
                self._bit(v, c // self.cpb)
        if self.state == "ack":
            # the device's output reaches the wire one clock after step()
            if self.ack_from <= self.t + 1 < self.ack_from + self.cpb:
                low = 1 << self.pin
            elif self.t + 1 >= self.ack_from + self.cpb:
                self.state, self.high, self.acks = "idle", 0, self.acks + 1
        self.t += 1
        return low

    def _bit(self, v, k):
        stuffing = self.end is None or len(self.bits) <= self.end
        if stuffing and len(self.raw) >= 5 and len(set(self.raw[-5:])) == 1:
            self.raw.append(v)        # a stuff bit
            return
        self.raw.append(v)
        self.bits.append(v)
        n = len(self.bits)
        if self.end is None:
            dlc_start = 35 if n > 13 and self.bits[13] else 15
            if n == dlc_start + 4:
                dlc = int("".join(map(str, self.bits[dlc_start:])), 2)
                self.end = dlc_start + 4 + 8 * min(dlc, 8) + 15
        elif n == self.end + 1:       # the CRC delimiter was just sampled
            self.state = "ack"
            self.ack_from = self.t0 + (k + 1) * self.cpb


def random_frame(rng):
    ext = rng.random() < 0.4
    while True:
        ident = rng.getrandbits(29 if ext else 11)
        base = ident >> 18 if ext else ident
        if (base & 0x7F0) != 0x7F0:   # CAN forbids ID[10:4] all recessive
            return ext, ident, [rng.randrange(256) for _ in range(rng.randint(0, 8))]


async def scenario(b, rng):
    frames = [random_frame(rng) for _ in range(N_FRAMES)]
    prog = assemble_file(os.path.join(HERE, "can_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       jmp_pin=PIN, autopull=True, pull_thresh=16,
                       crc_out=True, crc_poly=0x8B32, crc_init=0)
    node = b.gpio(AckNode(PIN, CLOCKS_PER_BIT))
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # recessive before the pin is driven
    await b.write(A_PIN_OE, 1 << PIN)
    await b.run(12 * CLOCKS_PER_BIT)        # bus idle
    await b.start(1)
    want = []
    for ext, ident, data in frames:
        await b.send(0, pack(frame_bits(ident, ext, data)))
        want += ["Data byte %d: 0x%02x" % (i, v) for i, v in enumerate(data)]
    await b.run(160 * CLOCKS_PER_BIT)       # the last frame and its trailer
    assert node.acks == len(frames), f"ACKed {node.acks} of {len(frames)} frames"
    return want
