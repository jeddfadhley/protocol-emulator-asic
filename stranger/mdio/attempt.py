"""MDIO (IEEE 802.3 management interface) controller on PEMU.

Engine 0 runs mdio_master.pasm: it clocks MDC and drives MDIO (open drain),
sending a 32-bit preamble and the 32-bit frame for every two words the host
pushes, and samples MDIO on every MDC rising edge. The other side, a PHY
(clause 22 registers and clause 45 MMDs), is modelled below as a GPIO device
that answers read frames by pulling MDIO low after MDC rising edges.

The scenario sends random transactions made from rng: clause 22 writes and
reads, and clause 45 address frames followed by writes, reads and
post-read-increment reads. It returns the texts of sigrok's "decode"
annotation class, one per data-carrying frame (clause 45 address frames
have none)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_OE, A_PIN_OUT  # noqa: E402

MDC, MDIO = 0, 1               # uio[0], uio[1] (MDIO open drain, pulled up)
DIV = 3                        # 4 clocks per tick, 6 ticks per bit: 2.08 MHz MDC
DECODER = "mdio"
CHANNELS = {"mdc": MDC, "mdio": MDIO}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "decode"

HERE = os.path.dirname(os.path.abspath(__file__))


class Phy:
    """A PHY's management interface (the MDIO target), stepped every clock.

    It samples MDIO on MDC rising edges. After a preamble of at least 32 1s
    and the 14 bits ST OP PHYAD REGAD, a read (clause 22 OP 10, clause 45
    OP 11 or 10) is answered: after the rising edge of the first TA bit it
    drives 0 (the second TA bit), then the 16 data bits, each changed just
    after an MDC rising edge, and releases MDIO after the last one. Writes
    and clause 45 address frames update its registers."""

    def __init__(self, mdc, mdio):
        self.mdc, self.mdio = mdc, mdio
        self.prev_mdc = 0
        self.ones = 0
        self.bits = None        # frame bits after the preamble, or None
        self.out = []           # levels to drive after the next rising edges
        self.drive = 1
        self.c22 = {}           # (phyad, regad) -> value
        self.c45 = {}           # (prtad, devad, addr) -> value
        self.c45_addr = {}      # (prtad, devad) -> address register
        self.frames = []        # (st, op, pa, ra, ta, data) as seen

    def step(self, wires):
        mdc = (wires >> self.mdc) & 1
        if mdc and not self.prev_mdc:
            self.rise((wires >> self.mdio) & 1)
        self.prev_mdc = mdc
        return 0 if self.drive else 1 << self.mdio

    def rise(self, v):
        self.drive = self.out.pop(0) if self.out else 1
        if self.bits is None:
            if v:
                self.ones += 1
            elif self.ones >= 32:
                self.bits = [0]
            else:
                self.ones = 0
            return
        self.bits.append(v)
        n = len(self.bits)
        if n == 14:
            st, op, pa, ra = self.fields()
            if self.is_read(st, op):
                val = self.read(st, op, pa, ra)
                # TA1 is high impedance; drive TA2 = 0 after TA1's rising
                # edge, then data bits, then release after the last one.
                self.pending_read = [0] + [(val >> (15 - i)) & 1 for i in range(16)] + [1]
        elif n == 15 and getattr(self, "pending_read", None):
            self.out, self.pending_read = self.pending_read, None
            self.drive = self.out.pop(0)
        elif n == 32:
            st, op, pa, ra = self.fields()
            data = int("".join(map(str, self.bits[16:])), 2)
            self.frames.append((st, op, pa, ra, self.bits[14:16], data))
            self.write(st, op, pa, ra, data)
            self.bits, self.ones = None, 0

    def fields(self):
        b = self.bits
        num = lambda s: int("".join(map(str, s)), 2)  # noqa: E731
        return num(b[0:2]), num(b[2:4]), num(b[4:9]), num(b[9:14])

    @staticmethod
    def is_read(st, op):
        return (st == 1 and op == 2) or (st == 0 and op in (2, 3))

    def read(self, st, op, pa, ra):
        if st == 1:
            return self.c22.get((pa, ra), 0xFFFF)
        a = self.c45_addr.get((pa, ra), 0)
        v = self.c45.get((pa, ra, a), 0xFFFF)
        if op == 2:             # post-read increment
            self.c45_addr[(pa, ra)] = (a + 1) & 0xFFFF
        return v

    def write(self, st, op, pa, ra, data):
        if st == 1 and op == 1:
            self.c22[(pa, ra)] = data
        elif st == 0 and op == 0:
            self.c45_addr[(pa, ra)] = data
        elif st == 0 and op == 1:
            self.c45[(pa, ra, self.c45_addr.get((pa, ra), 0))] = data


def header(st, op, pa, ra, read):
    """Word 1 of a frame: ST OP PHYAD REGAD TA (TA released for reads)."""
    ta = 0b11 if read else 0b10
    return st << 14 | op << 12 | pa << 7 | ra << 2 | ta


def transactions(rng, phy):
    """Random frames: (word1, word2, expected decode text or None, read value or None).
    Register contents the PHY holds before the test (its "reset values") are
    drawn from rng too and preloaded into the PHY model."""
    out = []
    c22, mem = {}, {}
    for _ in range(rng.randrange(14, 20)):
        kind = rng.choice(["c22w", "c22r", "c22r", "c45"])
        pa, ra = rng.randrange(32), rng.randrange(32)
        if kind == "c22w":
            v = rng.randrange(1 << 16)
            c22[(pa, ra)] = v
            out.append((header(1, 1, pa, ra, False), v,
                        f"WRITE: {v:04X} PHYAD: {pa:02d} REGAD: {ra:02d}", None))
        elif kind == "c22r":
            if c22 and rng.random() < 0.4:      # read back an earlier write
                pa, ra = rng.choice(sorted(c22))
            if (pa, ra) not in c22:
                c22[(pa, ra)] = phy.c22[(pa, ra)] = rng.randrange(1 << 16)
            v = c22[(pa, ra)]
            out.append((header(1, 2, pa, ra, True), 0xFFFF,
                        f"READ:  {v:04X} PHYAD: {pa:02d} REGAD: {ra:02d}", v))
        else:
            # Clause 45: an address frame, then a few operations on it.
            addr = rng.randrange(1 << 16)
            out.append((header(0, 0, pa, ra, False), addr, None, None))
            for _ in range(rng.randrange(1, 4)):
                op = rng.choice([1, 2, 3])      # write, read with increment, read
                k = (pa, ra, addr)
                if op == 1:
                    v = mem[k] = rng.randrange(1 << 16)
                    out.append((header(0, 1, pa, ra, False), v,
                                f"ADDR: {addr:04X} WRITE: {v:04X} PRTAD: {pa:02d} DEVAD: {ra:02d}",
                                None))
                else:
                    if k not in mem:
                        mem[k] = phy.c45[k] = rng.randrange(1 << 16)
                    v = mem[k]
                    out.append((header(0, op, pa, ra, True), 0xFFFF,
                                f"ADDR: {addr:04X} READ:  {v:04X} PRTAD: {pa:02d} DEVAD: {ra:02d}",
                                v))
                    if op == 2:
                        addr = (addr + 1) & 0xFFFF
    return out


async def scenario(b, rng):
    phy = b.gpio(Phy(MDC, MDIO))
    frames = transactions(rng, phy)
    prog = assemble_file(os.path.join(HERE, "mdio_master.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=MDIO, out_count=1, set_base=MDIO, set_count=1,
                       side_base=MDC, in_base=MDIO, autopush=True, push_thresh=16)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_OUT, 0)               # MDC low, MDIO's output value 0
    await b.write(A_PIN_OE, 1 << MDC)         # drive MDC; MDIO released (pulled up)
    await b.run(4)
    await b.start(1)
    want = []
    for w1, w2, text, rv in frames:
        await b.send(0, [w1, w2])
        got = await b.drain(0, 2)             # the 32 frame bits as sampled
        # On a read the PHY drives the second TA bit low.
        if got[0] != (w1 & ~1 if rv is not None else w1) or (got[1] != (rv if rv is not None else w2)):
            raise AssertionError(f"frame {w1:04X} {w2:04X}: read back {got[0]:04X} {got[1]:04X}"
                                 f", expected data {rv}")
        if text is not None:
            want.append(text)
    await b.run(200)
    return want
