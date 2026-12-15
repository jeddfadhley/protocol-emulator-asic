"""LPC host (controller) on PEMU: I/O read and memory read cycles.

Engine 0 runs lpc_host.pasm. It drives LCLK, LFRAME# and LAD[3:0] (START,
CT/DR, address MSN first, TAR), releases LAD for the target's SYNC, DATA and
TAR, samples the data byte and pushes it to the host. The target (the other
side of the bus) is modelled here as an open-drain device on the LAD wires
(the chip's released uio pins read as pulled up, as LPC's pull-ups do).

Pins: LAD0-3 = uio 0-3, LFRAME# = uio 4, LCLK = uio 5.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_OUT  # noqa: E402

LAD, LFRAME, LCLK = 0, 4, 5
DECODER = "lpc"
CHANNELS = {"lframe": LFRAME, "lclk": LCLK, "lad0": 0, "lad1": 1, "lad2": 2, "lad3": 3}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "addr"

CT_IO_READ, CT_MEM_READ = 0b0000, 0b0100


class LpcTarget:
    """An LPC target answering read cycles: SYNC = Ready (0000), then the
    next byte of `replies`, LSN first, then TAR (1111, released).
    It follows the cycle as the sigrok decoder frames it: START is the LAD
    value on the first rising LCLK edge with LFRAME# high again.
    Drives by pulling LAD lines low (open drain); changes only while LCLK
    is low (one clock after the falling edge)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []          # (ct, addr) of each cycle it answered
        self.errors = []
        self.state = "idle"
        self.prev_clk = 0
        self.low = 0
        self.plan = []          # LAD values to drive on the next falling edges

    def step(self, w):
        clk = (w >> LCLK) & 1
        lad = w & 0xF
        lframe = (w >> LFRAME) & 1
        if clk and not self.prev_clk:
            self.rise(lad, lframe)
        elif self.prev_clk and not clk:
            # falling edge: present the next planned nibble (None = release)
            if self.plan:
                v = self.plan.pop(0)
                self.low = 0 if v is None else (~v & 0xF)
        self.prev_clk = clk
        return self.low

    def rise(self, lad, lframe):
        s = self.state
        if s == "idle":
            if lframe == 0:
                self.state = "start"
        elif s == "start":
            if lframe == 1:
                if lad != 0:
                    self.errors.append(f"START {lad:04b}")
                self.state = "ct"
        elif s == "ct":
            self.ct = lad
            self.n = {CT_IO_READ: 4, CT_MEM_READ: 8}.get(lad)
            if self.n is None:
                self.errors.append(f"CT/DR {lad:04b}")
                self.state = "idle"
                return
            self.addr, self.k, self.state = 0, 0, "addr"
        elif s == "addr":
            self.addr = self.addr << 4 | lad
            self.k += 1
            if self.k == self.n:
                self.state, self.k = "tar", 0
        elif s == "tar":
            if lad != 0xF:
                self.errors.append(f"TAR {lad:04b}")
            self.k += 1
            if self.k == 2:
                d = self.replies.pop(0)
                self.seen.append((self.ct, self.addr))
                # SYNC ready, data LSN first, TAR 1111 driven, then released
                self.plan = [0x0, d & 0xF, d >> 4, 0xF, None]
                self.state = "idle"


async def scenario(b, rng):
    n = 16
    cycles = []
    for _ in range(n):
        if rng.random() < 0.5:
            cycles.append((CT_IO_READ, rng.randrange(1 << 16)))
        else:
            cycles.append((CT_MEM_READ, rng.randrange(1 << 32)))
    replies = [rng.randrange(256) for _ in range(n)]

    target = b.gpio(LpcTarget(replies))
    prog = assemble_file(os.path.join(HERE, "lpc_host.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=LAD, out_count=4, set_base=LAD, set_count=5,
                       side_base=LCLK, in_base=LAD, in_right=True,
                       autopull=True, pull_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_OUT, 0x1F)          # LFRAME# high, LAD 1111, LCLK low
    await b.write(A_PIN_OE, 0x3F)           # drive LAD, LFRAME#, LCLK
    await b.start(1)

    got = []
    for ct, addr in cycles:
        if ct == CT_IO_READ:
            words = [ct << 12 | 3, addr]
        else:
            words = [ct << 12 | 7, addr >> 16, addr & 0xFFFF]
        await b.send(0, words)
        got += await b.drain(0, 1)
    await b.run(64)

    assert target.errors == [], target.errors
    assert target.seen == cycles, (target.seen, cycles)
    assert [v & 0xFF for v in got] == replies, (got, replies)
    return [f"Address: 0x{a:04x}" if ct == CT_IO_READ else f"Address: 0x{a:08x}"
            for ct, a in cycles]
