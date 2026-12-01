"""MDIO (IEEE 802.3 clause 22): managing Ethernet PHYs.

Every Ethernet PHY chip has a two-wire management port: a clock, MDC, driven
by the "station manager" (here, the chip), and one data line, MDIO, shared
by up to 32 PHYs. A frame is 32 ones (preamble), start 01, an opcode (10
read, 01 write), the 5-bit PHY address, the 5-bit register address, a 2-bit
turnaround and 16 data bits, all MSB first. For a read, the manager lets go
of MDIO during the turnaround and the addressed PHY drives a 0 and then the
data. If no PHY has that address, nothing drives MDIO and the pull-up makes
everything read as ones (0xFFFF).

The firmware (sw/programs/mdio.pasm) builds the whole frame: preamble,
header, turnaround, data. `MdioHost` gives read/write register methods.

`Phy` is a PHY written from clause 22, independent of the firmware: it
watches MDC/MDIO, needs the full preamble, answers only its own address,
drives MDIO 300 ns after the rising edge (the slowest the standard allows),
implements registers 0-5 (control with self-clearing reset, read-only
status, PHY identifier, autonegotiation advertisement and link partner)
and records violations: MDC faster than 2.5 MHz or high/low under 160 ns,
MDIO changing within 10 ns of a rising edge while the manager drives it,
the manager driving during the read turnaround, a bad write turnaround.
"""

from ..host import EngineConfig
from ..periph import bit
from . import program

MDIO = 1            # uio[1], pulled up
MDC = 8             # uo_out[0]
CLKDIV = 4          # MDC = 2.5 MHz at 50 MHz: 4 ticks of 5 clocks
READ_LIMIT = 0x6000 # Y: header words at or above this are reads
CLOCK_NS = 20       # 50 MHz

OP_READ, OP_WRITE = 0b10, 0b01

DEFAULTS = {0: 0x3100,   # control: 100 Mbit/s, autonegotiation on, full duplex
            1: 0x782D,   # status: 100BASE-TX/10BASE-T capable, AN complete, link up
            4: 0x01E1,   # autonegotiation advertisement
            5: 0x45E1}   # link partner ability (read only)
WRITABLE = {0, 4}


def header(op, phy, reg):
    ta = 0b10 if op == OP_WRITE else 0
    return 0b01 << 14 | op << 12 | (phy & 31) << 7 | (reg & 31) << 2 | ta


class Phy:
    """A clause 22 PHY on the MDIO wire (a GPIO device: it can only pull low).

    delay_ns: MDC rising edge to MDIO valid when the PHY drives (max 300)."""

    def __init__(self, addr, phy_id, mdc=MDC, mdio=MDIO, delay_ns=300):
        self.addr, self.mdc, self.mdio = addr, mdc, mdio
        self.id = phy_id
        self.delay = delay_ns // CLOCK_NS
        self.regs = dict(DEFAULTS)
        self.regs[2], self.regs[3] = phy_id >> 16, phy_id & 0xFFFF
        self.state, self.ones, self.bits = "idle", 0, []
        self.drive = None            # bits to drive (read), one per rising edge
        self.out = 1                 # level the PHY puts on MDIO (1 = released)
        self.pending = []            # (time, level)
        self.driving = False
        self.t, self.prev_clk, self.prev_dio = 0, 0, 1
        self.last_edge, self.last_rise, self.last_change = -1000, -1000, -1000
        self.min_high = self.min_low = self.min_period = 10**9
        self.errors, self.log = [], []

    def step(self, wires):
        self.t += 1
        clk, dio = bit(wires, self.mdc), bit(wires, self.mdio)
        if dio != self.prev_dio and not self.driving:
            self.last_change = self.t           # the manager changed MDIO
        if clk != self.prev_clk:
            width = self.t - self.last_edge
            if clk:
                self.min_low = min(self.min_low, width)
                if self.last_rise > 0:
                    self.min_period = min(self.min_period, self.t - self.last_rise)
                self._rise(dio)
                self.last_rise = self.t
            else:
                self.min_high = min(self.min_high, width)
            self.last_edge = self.t
        self.prev_clk, self.prev_dio = clk, dio
        while self.pending and self.pending[0][0] <= self.t:
            _, self.out, self.driving = self.pending.pop(0)
        return int(self.out == 0) << self.mdio

    def _later(self, level, driving=True):
        self.pending.append((self.t + self.delay, level, driving))

    def _rise(self, dio):
        # 10 ns setup and hold: at 20 ns resolution, the manager's MDIO must not
        # change in the clock of the rising edge
        if not self.driving and self.t - self.last_change < 1:
            self.errors.append(f"t={self.t}: MDIO changed less than 10 ns before MDC rose")
        st = self.state
        if st == "drive":                       # the PHY's own bits: launch the next
            if self.drive:
                self._later(self.drive.pop(0))
            else:
                self._later(1, False)           # release after the last data bit
                self.state, self.ones = "idle", 0
            return
        if st == "idle":
            if dio:
                self.ones += 1
            elif self.ones >= 32:
                self.state, self.bits = "frame", [0]  # start bit 0 of "01"
            else:
                self.ones = 0
            return
        if st == "frame":
            self.bits.append(dio)
            if len(self.bits) == 14:
                self._header()
            return
        if st == "ta_read":                     # first turnaround bit: nobody drives
            if dio == 0:
                self.errors.append(f"t={self.t}: MDIO low in the read turnaround (manager still driving)")
            v = self.regs.get(self.reg, 0)
            self.drive = [(v >> (15 - i)) & 1 for i in range(16)]
            self.state = "drive"
            self.driving = True                 # from now on MDIO changes are ours
            self._later(0)                      # second turnaround bit: 0
            return
        if st == "ta_write":
            self.bits.append(dio)
            if len(self.bits) == 2:
                if self.bits != [1, 0]:
                    self.errors.append(f"t={self.t}: write turnaround {self.bits}, not 10")
                self.state, self.bits = "wdata", []
            return
        if st == "wdata":
            self.bits.append(dio)
            if len(self.bits) == 16:
                self._write(sum(b << (15 - i) for i, b in enumerate(self.bits)))
                self.state, self.ones = "idle", 0
            return
        if st == "skip":                        # another PHY's frame: wait it out
            self.n -= 1
            if self.n == 0:
                self.state, self.ones = "idle", 0

    def _header(self):
        b = self.bits
        st, op = b[0] << 1 | b[1], b[2] << 1 | b[3]
        phy = sum(x << (4 - i) for i, x in enumerate(b[4:9]))
        reg = sum(x << (4 - i) for i, x in enumerate(b[9:14]))
        self.reg = reg
        if st != 0b01 or op not in (OP_READ, OP_WRITE):
            self.log.append(("bad frame", st, op))
            self.state, self.ones = "idle", 0
            return
        if phy != self.addr:
            self.state, self.n = "skip", 18     # turnaround + data
            return
        self.log.append(("read" if op == OP_READ else "write", reg))
        if op == OP_READ:
            self.state = "ta_read"
        else:
            self.state, self.bits = "ta_write", []

    def _write(self, value):
        self.log.append(("wrote", self.reg, value))
        if self.reg not in WRITABLE:
            return                              # read-only: ignored
        if self.reg == 0 and value & 0x8000:    # software reset: defaults, bit 15 self-clears
            self.regs.update(DEFAULTS)
            return
        if self.reg == 0:
            value &= ~0x0200                    # restart autonegotiation self-clears
        self.regs[self.reg] = value


# ----- host side -----

def config(clkdiv=CLKDIV):
    return EngineConfig(clkdiv=clkdiv, out_base=MDIO, set_base=MDIO, in_base=MDIO, set_count=1,
                        side_base=MDC, autopull=True, pull_thresh=16, y=READ_LIMIT)


class MdioError(Exception):
    pass


class MdioHost:
    def __init__(self, bench, engine=0):
        self.b, self.e = bench, engine

    async def read_raw(self, phy, reg):
        """(turnaround bit, data): turnaround 0 means a PHY answered."""
        await self.b.send(self.e, [header(OP_READ, phy, reg)])
        ta, data = await self.b.drain(self.e, 2)
        return ta, data

    async def read(self, phy, reg):
        ta, data = await self.read_raw(phy, reg)
        if ta:
            raise MdioError(f"no PHY at address {phy}")
        return data

    async def write(self, phy, reg, value):
        await self.b.send(self.e, [header(OP_WRITE, phy, reg), value & 0xFFFF])

    async def phy_id(self, phy):
        return (await self.read(phy, 2)) << 16 | await self.read(phy, 3)


async def mdio_setup(b, phys):
    await b.setup(0, program("mdio"), 0, config())
    for p in phys:
        b.gpio(p)
    await b.start(1)
    return MdioHost(b)


def check_timing(phy):
    assert not phy.errors, phy.errors[:5]
    tick = CLKDIV + 1
    assert phy.min_high >= 160 // CLOCK_NS and phy.min_low >= 160 // CLOCK_NS, (phy.min_high, phy.min_low)
    assert phy.min_period >= 400 // CLOCK_NS, phy.min_period
    assert phy.min_period == 4 * tick                   # exactly 2.5 MHz


# ----- scenarios -----

PHY_A = 0x0007C0F1          # two PHYs with different identifiers
PHY_B = 0x00221556


async def mdio(b):
    """Two PHYs on one bus (addresses 1 and 3): read both identifiers and the
    status register, write a register and read it back, reset by software."""
    a, c = Phy(1, PHY_A), Phy(3, PHY_B)
    host = await mdio_setup(b, [a, c])
    assert await host.phy_id(1) == PHY_A
    assert await host.phy_id(3) == PHY_B
    assert await host.read(1, 1) == DEFAULTS[1]
    await host.write(1, 4, 0x0061)                      # advertise 10BASE-T only
    assert await host.read(1, 4) == 0x0061
    assert a.regs[4] == 0x0061 and c.regs[4] == DEFAULTS[4]   # only PHY 1 took it
    assert await host.read(3, 4) == DEFAULTS[4]
    await host.write(1, 0, 0x1200)                      # restart autonegotiation
    assert await host.read(1, 0) == 0x1000              # ... bit 9 self-clears
    await host.write(1, 0, 0x8000)                      # software reset
    assert await host.read(1, 0) == DEFAULTS[0]
    assert await host.read(1, 4) == DEFAULTS[4]
    check_timing(a)
    check_timing(c)
    assert ("read", 2) in a.log and ("read", 2) in c.log


async def mdio_absent(b):
    """Nobody at address 7: the turnaround and the data read as ones (0xFFFF),
    and a write there changes nothing. A write to the read-only status
    register is ignored. The host's data word for a write arrives late: MDC
    waits low and the frame is still correct."""
    a = Phy(1, PHY_A)
    host = await mdio_setup(b, [a])
    assert await host.read_raw(7, 2) == (1, 0xFFFF)
    try:
        await host.read(7, 3)
        raise AssertionError("expected no PHY")
    except MdioError:
        pass
    await host.write(7, 4, 0x0000)
    assert a.regs[4] == DEFAULTS[4]
    await host.write(1, 1, 0x0000)                      # status is read only
    assert await host.read(1, 1) == DEFAULTS[1]
    # a write whose data word comes 5000 clocks after its header
    await b.push(0, header(OP_WRITE, 1, 4))
    await b.run(5000)
    assert a.state == "wdata" and a.bits == [], a.state  # header and turnaround sent, data not yet
    assert bit(b.wires, MDC) == 0
    await b.push(0, 0x0021)
    assert await host.read(1, 4) == 0x0021
    assert await host.phy_id(1) == PHY_A               # the bus still works
    assert not a.errors, a.errors[:5]


SCENARIOS = [mdio, mdio_absent]
