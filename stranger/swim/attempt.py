"""SWIM (STM8 Single Wire Interface Module), host side, on PEMU.

Firmware (in this directory):
  swim_entry.pasm  engine 1: the entry sequence (4 pulses at ~1 kHz, then
                   4 at ~2 kHz), then raises flag 0.
  swim_tx.pasm     engine 0: waits for the target's synchronization frame,
                   then sends frames: start bit, 3 (command) or 8 (byte) data
                   bits MSB first, parity computed on chip (CRC unit as a
                   1-bit CRC), waits for the target's ACK, resends on NACK.

The host only feeds frames: one TX word per frame, [15:12] = data bits - 1,
then the data bits MSB first. It knows which frames are commands (3 bits)
and which are bytes (8 bits), as any SWIM host does.

The other side (the STM8 target) is a pin-level model below: it answers the
entry sequence with a synchronization frame (128 SWIM clocks low), samples
the host's bits, checks the parity and replies with an ACK ('1') or, for a
few frames picked by rng, a NACK ('0') to exercise the retransmission.

Messages: write-on-the-fly (WOTF: command 2, byte count N, 24-bit address,
N data bytes) and system reset (SRST: command 0), all made from rng.
Checked annotation: "byte-write", one per frame the host sends ('0x%02x').
A frame the target NACKs is shown twice: once as sent and once as resent.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 0                        # uio[0]: open drain with pull-up
SWIM_CLK = 6                   # clocks per SWIM clock (CLKDIV 5: 8.33 MHz)
BIT = 22 * SWIM_CLK            # low-speed bit: 22 SWIM clocks
DECODER = "swim"
CHANNELS = {"swim": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "byte-write"


class SwimTarget:
    """STM8 side of SWIM at pin level (a GPIO device: returns pins to pull low)."""

    def __init__(self, pin, nack=()):
        self.pin = pin
        self.nack = set(nack)      # indices of received frames to NACK
        self.t = 0
        self.prev = 1
        self.state = "entry"
        self.low_start = 0
        self.entry_lows = 0
        self.drive = []            # (start, end) clocks of our own lows
        self.busy_until = -1       # ignore edges we make ourselves
        self.sample_at = None
        self.bits = []
        self.frame_fall = 0
        self.frame_no = 0
        self.proto = "CMD"
        self.count = 0
        self.frames = []           # every frame received: (value, acked)
        self.errors = []

    def _pull(self, start, length):
        self.drive.append((start, start + length))
        self.busy_until = max(self.busy_until, start + length + 4)

    def _frame_len(self):
        return 5 if self.proto == "CMD" else 10   # start + data + parity

    def _accept(self, value):
        # Protocol state, as the target's SWIM state machine follows it.
        if self.proto == "CMD":
            if value in (1, 2):
                self.proto = "N"
            elif value != 0:
                self.errors.append(f"unknown command {value}")
        elif self.proto == "N":
            self.count, self.proto = value, "A1"
        elif self.proto == "A1":
            self.proto = "A2"
        elif self.proto == "A2":
            self.proto = "A3"
        elif self.proto == "A3":
            self.proto = "D"
        else:
            self.count -= 1
            if self.count == 0:
                self.proto = "CMD"

    def step(self, wires):
        t = self.t
        v = (wires >> self.pin) & 1
        fall = self.prev == 1 and v == 0
        rise = self.prev == 0 and v == 1
        mine = t <= self.busy_until and any(s <= t <= e + 4 for s, e in self.drive[-2:])
        if self.state == "entry":
            if fall:
                self.low_start = t
            elif rise and t - self.low_start >= 5000:      # entry pulses: > 100 us low
                self.entry_lows += 1
                if self.entry_lows == 9:
                    self._pull(t + 1000, 128 * SWIM_CLK)   # synchronization frame
                    self.state = "active"
        elif not mine:
            if fall and self.sample_at is None:
                self.sample_at = t + BIT // 2
                self.frame_fall = t
            if self.sample_at == t:
                self.sample_at = None
                self.bits.append(v)
                if len(self.bits) == self._frame_len():
                    self._end_frame()
        self.prev = v
        self.t += 1
        low = any(s <= t < e for s, e in self.drive[-2:])
        return (1 << self.pin) if low else 0

    def _end_frame(self):
        bits, self.bits = self.bits, []
        data, parity = bits[1:-1], bits[-1]
        value = 0
        for b in data:
            value = value << 1 | b
        ok = bits[0] == 0 and sum(data) % 2 == parity
        if bits[0] != 0:
            self.errors.append(f"frame {self.frame_no}: start bit {bits[0]}")
        if sum(data) % 2 != parity:
            self.errors.append(f"frame {self.frame_no}: parity")
        ack = ok and self.frame_no not in self.nack
        self.frames.append((value, ack))
        self.frame_no += 1
        # ACK/NACK bit: 2 SWIM clocks after the parity bit ends.
        start = self.frame_fall + BIT + 2 * SWIM_CLK
        self._pull(start, 2 * SWIM_CLK if ack else 20 * SWIM_CLK)
        if ack:
            self._accept(value)


def make_messages(rng):
    """Frames as (nbits, value) lists, one list per message."""
    msgs = []
    for _ in range(rng.randint(4, 7)):
        if rng.random() < 0.15:
            msgs.append([(3, 0)])                             # SRST
        else:
            n = rng.randint(1, 8)
            addr = rng.randrange(1 << 24)
            data = [rng.randrange(256) for _ in range(n)]
            msgs.append([(3, 2), (8, n), (8, addr >> 16), (8, (addr >> 8) & 0xFF),
                         (8, addr & 0xFF)] + [(8, d) for d in data])
    return msgs


def tx_word(nbits, value):
    return (nbits - 1) << 12 | value << (12 - nbits)


async def scenario(b, rng):
    msgs = make_messages(rng)
    frames = [f for m in msgs for f in m]
    # A couple of received frames get a NACK (the host must resend them).
    nack = set(rng.sample(range(len(frames)), 2))   # indices among received frames
    target = b.gpio(SwimTarget(PIN, nack))

    entry = assemble_file(os.path.join(HERE, "swim_entry.pasm"))
    tx = assemble_file(os.path.join(HERE, "swim_tx.pasm"))
    await b.setup(1, entry, 0, EngineConfig(clkdiv=249, set_base=PIN, set_count=1, x=3, y=3))
    await b.setup(0, tx, 0, EngineConfig(
        clkdiv=SWIM_CLK - 1, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
        in_base=PIN, jmp_pin=PIN, crc_out=True, crc_poly=0x8000))
    # PIN_OUT[0] stays 0 (reset value) and PIN_OE[0] = 0: the line idles high.
    await b.start(3)
    await b.send(0, [tx_word(n, v) for n, v in frames], polls=1_000_000)
    await b.run_until(lambda: sum(a for _, a in target.frames) == len(frames), limit=2_000_000)
    await b.run(4 * BIT)          # the last ACK bit

    # Every frame the host sends, as the decoder shows it: a frame the
    # target NACKs is on the wire twice (sent, then resent).
    sent, r = [], 0
    for _, v in frames:
        while r in nack:
            sent.append(v)
            r += 1
        sent.append(v)
        r += 1

    # Self-check against the target model: it received exactly that, with
    # good start and parity bits.
    if target.errors or [v for v, _ in target.frames] != sent:
        raise RuntimeError(f"target saw {target.errors} / {target.frames}")
    return [f"0x{v:02x}" for v in sent]
