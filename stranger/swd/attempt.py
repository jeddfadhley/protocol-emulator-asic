"""SWD (ARM Serial Wire Debug) controller on PEMU, judged by sigrok's "swd".

Engine 0 runs swd_host.pasm: it sends each request (start, APnDP, RnW, A2,
A3, parity, stop, park), turns the line round, reads the target's ACK,
retries on WAIT, and then either sends 32 data bits and their parity
(write) or reads 32 bits and the parity bit (read). The parities are
made on chip by the CRC unit. The host only gives the header bits and the
write data, and reads back the ACKs and read data.

The other side is SwdTarget below, a device on the bench: it watches
SWCLK, decodes requests, answers WAIT (a random number of times) or OK,
returns random read data with its parity and checks the written data.

The decoder's "data" annotations ("0x%08x") are the messages: one per
transaction, the written or the read word, in order.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

DIO = 0                        # uio[0]: open drain with pull-up, both sides drive it
CLK = 8                        # uo_out[0]
DIV = 3                        # 4 clocks per tick, 2 ticks per half SWCLK period
DECODER = "swd"
CHANNELS = {"swclk": CLK, "swdio": DIO}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "data"

ACK_OK, ACK_WAIT, ACK_FAULT = 1, 2, 4


def parity(v):
    return bin(v).count("1") & 1


class SwdTarget:
    """An SWD target (debug port) at pin level, stepped every clock.

    Samples SWDIO on SWCLK rises; drives it (by pulling low, the line has a
    pull-up) from just after a rise, so the level is steady on the fall
    where the controller samples. Framing as sigrok's decoder reads it:
    request on R1-R8, ACK on R9-R11 (read on F9-F11), read data on
    R12-R43 + parity R44 (released at R45); write data sampled on R14-R45,
    parity R46. After a WAIT the line is released at R12.
    `plan` is a list of (waits, read_value) per transaction."""

    def __init__(self, plan):
        self.plan = list(plan)
        self.prev_clk = 0
        self.low = 0
        self.state = "idle"
        self.bits = []
        self.n = 0
        self.writes = []          # (header, data, parity ok) received
        self.reads = []           # (header, data) sent
        self.errors = []

    def step(self, wires):
        clk, dio = (wires >> CLK) & 1, (wires >> DIO) & 1
        rise = clk and not self.prev_clk
        self.prev_clk = clk
        if rise:
            self.on_rise(dio)
        return self.low

    def drive(self, b):
        self.low = 0 if b else 1 << DIO

    def on_rise(self, dio):
        s = self.state
        if s == "idle":
            self.bits.append(dio)
            b = self.bits[-8:]
            if len(b) == 8 and b[0] == 1 and b[6] == 0 and b[7] == 1 \
                    and sum(b[1:5]) % 2 == b[5]:
                self.hdr = b[1] | b[2] << 1 | b[3] << 2 | b[4] << 3
                self.rnw = b[2]
                waits, value = self.plan[0]
                if waits:
                    self.plan[0] = (waits - 1, value)
                    self.ack = ACK_WAIT
                else:
                    self.plan.pop(0)
                    self.ack = ACK_OK
                    self.value = value
                self.state, self.n, self.bits = "ack", 0, []
        elif s == "ack":                          # R9, R10, R11
            self.drive((self.ack >> self.n) & 1)
            self.n += 1
            if self.n == 3:
                if self.ack != ACK_OK:
                    self.state = "release"
                elif self.rnw:
                    self.state, self.n = "rdata", 0
                    self.reads.append((self.hdr, self.value))
                else:
                    self.state, self.n, self.wbits = "wdata", 0, []
        elif s == "release":                      # R12 after WAIT
            self.drive(1)
            self.state = "idle"
        elif s == "rdata":                        # R12..R44, released at R45
            if self.n < 32:
                self.drive((self.value >> self.n) & 1)
            elif self.n == 32:
                self.drive(parity(self.value))
            else:
                self.drive(1)
                self.state = "idle"
            self.n += 1
        elif s == "wdata":                        # R12 release, R13 skip, R14..R46 sample
            if self.n == 0:
                self.drive(1)
            elif self.n >= 2:
                self.wbits.append(dio)
            self.n += 1
            if len(self.wbits) == 33:
                v = sum(bit << i for i, bit in enumerate(self.wbits[:32]))
                ok = parity(v) == self.wbits[32]
                if not ok:
                    self.errors.append(f"write parity error, header {self.hdr:x}")
                self.writes.append((self.hdr, v))
                self.state = "idle"


def random_transaction(rng):
    """(header, data). DP writes to the reserved address 0xC are not made,
    and a DP write to CTRL/STAT keeps ORUNDETECT (bit 0) clear: with it set,
    a WAIT/FAULT ACK is followed by a data phase, which this controller
    does not do (overrun detection mode)."""
    while True:
        apndp, rnw, a = rng.randrange(2), rng.randrange(2), rng.randrange(4)
        if not (apndp == 0 and rnw == 0 and a == 3):
            break
    data = rng.getrandbits(32)
    if apndp == 0 and rnw == 0 and a == 1:
        data &= ~1
    return apndp | rnw << 1 | (a & 1) << 2 | (a >> 1) << 3, data


async def scenario(b, rng):
    n = 24
    trans = [random_transaction(rng) for _ in range(n)]
    waits = [rng.choice((0, 0, 0, 1, 2)) for _ in range(n)]
    target = b.gpio(SwdTarget([(w, d) for w, (h, d) in zip(waits, trans)]))

    prog = assemble_file(os.path.join(os.path.dirname(__file__), "swd_host.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DIO, out_count=1, set_base=DIO, set_count=1,
                       side_base=CLK, in_base=DIO, out_right=True, in_right=True,
                       autopull=True, autopush=True, push_thresh=16, pull_thresh=16,
                       crc_out=True, crc_poly=0x8000)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)

    want = []
    for (hdr, data), nw in zip(trans, waits):
        rnw = (hdr >> 1) & 1
        await b.send(0, [hdr] + ([] if rnw else [data & 0xFFFF, data >> 16]))
        acks = []
        while True:
            w = (await b.drain(0, 1))[0]
            ack = (w >> 12) & 7
            assert (w >> 15) == rnw, hex(w)
            acks.append(ack)
            if ack != ACK_WAIT:
                break
        assert acks == [ACK_WAIT] * nw + [ACK_OK], acks
        if rnw:
            lo, hi, p = await b.drain(0, 3)
            got = lo | hi << 16
            assert got == data, (hex(got), hex(data))
            assert (p >> 15) == parity(data)
        want.append(f"0x{data:08x}")
    await b.run(2000)                       # the last write's data phase
    assert not target.errors, target.errors
    assert target.writes == [(h, d) for h, d in trans if not (h >> 1) & 1], "writes differ"
    assert target.reads == [(h, d) for h, d in trans if (h >> 1) & 1], "reads differ"
    assert not target.plan
    return want
