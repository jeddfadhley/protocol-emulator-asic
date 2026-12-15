"""JTAG (IEEE 1149.1): the chip as a debug/boundary-scan probe.

A JTAG probe drives three wires into a chip's Test Access Port (TAP): a
clock (TCK), a mode select (TMS) and data in (TDI), and reads data out
(TDO). Every TAP has the same 16-state controller, stepped by TMS on each
rising TCK edge. Through it the probe loads an instruction register (IR),
which picks one of several data registers (DR), and shifts bits through
that register: the bits it shifts in replace the ones that come out.

The firmware (sw/programs/jtag.pasm) only clocks TCK cycles with the TMS
and TDI bits the host gives it, and returns TDO. `JtagHost` below turns
"go to Shift-DR and shift these 32 bits" into those cycles.

`TapDevice` is a TAP written from the standard, independent of the
firmware: the full state machine, a 4-bit IR that captures 0b0101, IDCODE
(selected by Test-Logic-Reset), BYPASS (all ones, and every unused code), and
a 32-bit user data register. It samples TMS/TDI only on rising TCK, changes
TDO only on falling TCK (after a configurable output delay), drives TDO only
in Shift-IR/Shift-DR, and records any setup/hold or pulse-width violation.
"""

from ..host import EngineConfig
from ..periph import bit
from . import program

TCK = 8             # uo_out[0]
TMS = 9             # uo_out[1]
TDI = 10            # uo_out[2]
TDO_UI = 0          # ui_in[0], input pin 8
CLKDIV = 1          # TCK = 6.25 MHz at 50 MHz (4 ticks per TCK cycle)
MAX_CYCLES = 64     # per firmware command (RX FIFO depth)

# ----- the TAP controller (IEEE 1149.1 figure 6-1) -----

TLR, RTI = "Test-Logic-Reset", "Run-Test/Idle"
SEL_DR, CAP_DR, SH_DR, EX1_DR, PA_DR, EX2_DR, UPD_DR = (
    "Select-DR-Scan", "Capture-DR", "Shift-DR", "Exit1-DR", "Pause-DR", "Exit2-DR", "Update-DR")
SEL_IR, CAP_IR, SH_IR, EX1_IR, PA_IR, EX2_IR, UPD_IR = (
    "Select-IR-Scan", "Capture-IR", "Shift-IR", "Exit1-IR", "Pause-IR", "Exit2-IR", "Update-IR")

NEXT = {            # state: (next if TMS = 0, next if TMS = 1)
    TLR: (RTI, TLR),
    RTI: (RTI, SEL_DR),
    SEL_DR: (CAP_DR, SEL_IR),
    CAP_DR: (SH_DR, EX1_DR),
    SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PA_DR, UPD_DR),
    PA_DR: (PA_DR, EX2_DR),
    EX2_DR: (SH_DR, UPD_DR),
    UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR),
    CAP_IR: (SH_IR, EX1_IR),
    SH_IR: (SH_IR, EX1_IR),
    EX1_IR: (PA_IR, UPD_IR),
    PA_IR: (PA_IR, EX2_IR),
    EX2_IR: (SH_IR, UPD_IR),
    UPD_IR: (RTI, SEL_DR),
}

IR_LEN = 4
IR_CAPTURE = 0b0101          # the standard requires the two LSBs to be 01
IDCODE_INSTR = 0b0001
USER_INSTR = 0b1000
BYPASS_INSTR = 0b1111
IDCODE = 0x1CAFE0A5          # version 1, part 0xCAFE, JEDEC bank/id 0x052, LSB 1


class TapDevice:
    """A JTAG TAP (drives TDO on a ui_in pin), written from IEEE 1149.1.

    tdo_delay: clocks from the falling TCK edge until TDO changes.
    setup/hold/min_pulse: timing limits in clocks, checked on every edge.
    """

    def __init__(self, tck=TCK, tms=TMS, tdi=TDI, tdo_delay=1, setup=2, hold=2, min_pulse=2):
        self.tck, self.tms, self.tdi = tck, tms, tdi
        self.tdo_delay, self.setup, self.hold, self.min_pulse = tdo_delay, setup, hold, min_pulse
        self.state = TLR
        self.ir = IDCODE_INSTR
        self.ir_sr = 0
        self.dr_sr, self.dr_len = 0, 1
        self.user = 0
        self.tdo = 1                 # 1 = not driven (pulled up)
        self.pending = []            # (time, TDO level)
        self.t = 0
        self.prev = None             # (tck, tms, tdi) last clock
        self.last_change = -1000     # last TMS/TDI change
        self.last_edge = (-1000, 0)  # (time, level) of the last TCK edge
        self.last_rise = -1000
        self.min_low = self.min_high = None
        self.max_low = 0
        self.rises = 0
        self.errors, self.log = [], []

    # which data register the current instruction selects
    def _dr(self):
        if self.ir == IDCODE_INSTR:
            return IDCODE, 32
        if self.ir == USER_INSTR:
            return self.user, 32
        return 0, 1                                  # BYPASS (and every unused code)

    def step(self, wires):
        self.t += 1
        now = (bit(wires, self.tck), bit(wires, self.tms), bit(wires, self.tdi))
        if self.prev is not None:
            clk0, tms0, tdi0 = self.prev
            if (tms0, tdi0) != now[1:]:
                if self.t - self.last_rise < self.hold:
                    self.errors.append(f"t={self.t}: TMS/TDI changed {self.t - self.last_rise} clocks after TCK rose")
                self.last_change = self.t
            if now[0] != clk0:
                width = self.t - self.last_edge[0]
                if width < self.min_pulse:
                    self.errors.append(f"t={self.t}: TCK {'low' if now[0] else 'high'} for {width} clocks")
                if now[0]:
                    self.min_low = width if self.min_low is None else min(self.min_low, width)
                    self.max_low = max(self.max_low, width)
                else:
                    self.min_high = width if self.min_high is None else min(self.min_high, width)
                self.last_edge = (self.t, now[0])
                if now[0]:
                    self._rise(now[1], now[2])
                else:
                    self._fall()
        self.prev = now
        while self.pending and self.pending[0][0] <= self.t:
            self.tdo = self.pending.pop(0)[1]
        return self.tdo

    def _rise(self, tms, tdi):
        if self.t - self.last_change < self.setup:
            self.errors.append(f"t={self.t}: TMS/TDI changed {self.t - self.last_change} clocks before TCK rose")
        self.last_rise = self.t
        self.rises += 1
        st = self.state
        if st == CAP_DR:
            self.dr_sr, self.dr_len = self._dr()
        elif st == SH_DR:
            self.dr_sr = (self.dr_sr >> 1) | (tdi << (self.dr_len - 1))
        elif st == CAP_IR:
            self.ir_sr = IR_CAPTURE
        elif st == SH_IR:
            self.ir_sr = (self.ir_sr >> 1) | (tdi << (IR_LEN - 1))
        self.state = NEXT[st][tms]

    def _fall(self):
        st = self.state
        if st == TLR:
            self.ir = IDCODE_INSTR
        elif st == UPD_IR:
            self.ir = self.ir_sr
            self.log.append(("IR", self.ir))
        elif st == UPD_DR and self.ir == USER_INSTR:
            self.user = self.dr_sr
            self.log.append(("USER", self.user))
        if st == SH_DR:
            level = self.dr_sr & 1
        elif st == SH_IR:
            level = self.ir_sr & 1
        else:
            level = 1                                # TDO is high impedance
        self.pending.append((self.t + self.tdo_delay, level))


# ----- host side -----

def config(clkdiv=CLKDIV):
    return EngineConfig(clkdiv=clkdiv, out_base=TMS, out_count=2, side_base=TCK, in_base=8 + TDO_UI,
                        out_right=True, in_right=True, autopull=True, autopush=True)


class JtagHost:
    """Moves the TAP and scans IR/DR through the `jtag` firmware.

    Tracks the TAP state itself (as every probe does), starting from
    "unknown" until reset() is called."""

    def __init__(self, bench, engine=0, max_cycles=MAX_CYCLES):
        """max_cycles: TCK cycles per firmware command (1..64). A command
        longer than the FIFOs hold makes the engine wait for the host in the
        middle of it (14 Dec, real ESP32: BYPASS bits wrong exactly at those
        points); 8 keeps every command to one count word plus one data word
        and one TDO word, so any wait falls between commands."""
        assert 1 <= max_cycles <= MAX_CYCLES
        self.b, self.e, self.max_cycles = bench, engine, max_cycles
        self.state = None

    async def cycles(self, tms, tdi):
        """Clock len(tms) TCK cycles; return the TDO bits sampled."""
        tdo = []
        k = self.max_cycles
        for i in range(0, len(tms), k):
            tdo += await self._command(tms[i:i + k], tdi[i:i + k])
        for t in tms:
            if self.state is not None:
                self.state = NEXT[self.state][t]
        return tdo

    async def _command(self, tms, tdi):
        n = len(tms)
        words = [0] * ((n + 7) // 8)
        for k, (m, d) in enumerate(zip(tms, tdi)):
            words[k // 8] |= (m | d << 1) << (2 * (k % 8))
        await self.b.send(self.e, [n - 1] + words)
        rx = await self.b.drain(self.e, n // 16 + 1)
        bits = [(w >> i) & 1 for w in rx[:-1] for i in range(16)]
        rest = n % 16
        bits += [(rx[-1] >> (16 - rest + i)) & 1 for i in range(rest)]
        return bits

    async def reset(self):
        """Five TMS ones reach Test-Logic-Reset from any state; then Run-Test/Idle."""
        await self.cycles([1] * 5 + [0], [0] * 6)
        self.state = RTI

    async def _scan(self, to_shift, value, n):
        assert self.state in (RTI, UPD_DR, UPD_IR), self.state
        tms = to_shift + [0] * (n - 1) + [1, 1, 0]       # shift, Exit1, Update, Idle
        tdi = [0] * len(to_shift) + [(value >> i) & 1 for i in range(n)] + [0, 0]
        tdo = await self.cycles(tms, tdi)
        out = tdo[len(to_shift):len(to_shift) + n]
        return sum(b << i for i, b in enumerate(out))

    async def shift_ir(self, value, n=IR_LEN):
        return await self._scan([1, 1, 0, 0], value, n)  # Select-DR, Select-IR, Capture-IR, Shift-IR

    async def shift_dr(self, value, n):
        return await self._scan([1, 0, 0], value, n)     # Select-DR, Capture-DR, Shift-DR


async def jtag_setup(b, clkdiv=CLKDIV, tdo_delay=1):
    tap = TapDevice(tdo_delay=tdo_delay)
    await b.setup(0, program("jtag"), 0, config(clkdiv))
    b.ui(tap, TDO_UI)            # attach after setup: TCK has not moved yet anyway
    await b.start(1)
    return tap, JtagHost(b)


# ----- scenarios -----

async def jtag(b):
    """Reset by TMS, read IDCODE, check BYPASS's 1-bit delay, write and read
    back the user data register."""
    tap, host = await jtag_setup(b)
    await host.reset()
    assert tap.state == RTI and tap.ir == IDCODE_INSTR
    idcode = await host.shift_dr(0, 32)                 # IDCODE is selected after reset
    assert idcode == IDCODE and idcode & 1, hex(idcode)
    # IR scan: the IR captures 0b0101, so TDO shows ...01 (chain integrity check)
    assert await host.shift_ir(BYPASS_INSTR) == IR_CAPTURE
    assert tap.ir == BYPASS_INSTR
    # BYPASS: one flip-flop that captures 0, so TDO is TDI delayed by one cycle
    pattern = 0b1011_0011_1000_1101
    out = await host.shift_dr(pattern, 17)
    assert out == pattern << 1, (bin(out), bin(pattern << 1))
    # user data register: write, then read back while writing a second value
    assert await host.shift_ir(USER_INSTR) == IR_CAPTURE
    await host.shift_dr(0xDEADBEEF, 32)
    assert tap.user == 0xDEADBEEF
    assert await host.shift_dr(0x12345678, 32) == 0xDEADBEEF
    assert await host.shift_dr(0, 32) == 0x12345678
    assert tap.state == host.state == RTI
    assert not tap.errors, tap.errors[:5]
    # timing seen by the TAP: TCK 4 ticks per cycle, at least 1 tick (2 clocks) each phase
    assert tap.min_high >= 2 * (CLKDIV + 1) and tap.min_low >= 2 * (CLKDIV + 1), (tap.min_high, tap.min_low)


async def jtag_edge(b):
    """Edge cases: an unused instruction selects BYPASS; five TMS ones leave
    the middle of a DR scan for Test-Logic-Reset (passing through Update-DR,
    which the standard says loads the half-shifted value; IDCODE is selected
    again); the
    host stalls mid-scan and TCK simply stops low; the slowest TAP output
    this timing allows (TDO 2 clocks, 40 ns, after TCK falls) still reads
    correctly. (At 3 clocks the reads fail: use CLKDIV = 2 for such parts.)"""
    tap, host = await jtag_setup(b, tdo_delay=2)
    await host.reset()
    assert await host.shift_ir(0b0110) == IR_CAPTURE      # not implemented by this TAP
    assert await host.shift_dr(0b1, 4) == 0b10            # ... so it acts as BYPASS
    # load the user register, then abandon a scan halfway with TMS = 1 x 5
    await host.shift_ir(USER_INSTR)
    await host.shift_dr(0xA5A5F00F, 32)
    tms = [1, 0, 0] + [0] * 10 + [1] * 5 + [0]            # into Shift-DR, 10 bits, then reset
    await host.cycles(tms, [1] * len(tms))
    host.state = RTI
    assert tap.state == RTI and tap.ir == IDCODE_INSTR
    shifted = (0xA5A5F00F >> 11) | (0x7FF << 21)          # 11 shifts of TDI = 1 ...
    assert tap.user == shifted, hex(tap.user)              # ... then Update-DR on the way out
    assert await host.shift_dr(0, 32) == IDCODE
    # a 32-cycle command whose data arrives slowly: TCK stops low and waits
    await host.shift_ir(USER_INSTR)
    value = 0x0F1E2D3C
    tms = [1, 0, 0] + [0] * 31 + [1, 1, 0]
    tdi = [0, 0, 0] + [(value >> i) & 1 for i in range(32)] + [0, 0]
    words = [0] * 5
    for k, (m, d) in enumerate(zip(tms, tdi)):
        words[k // 8] |= (m | d << 1) << (2 * (k % 8))
    rises = tap.rises
    await b.push(0, len(tms) - 1)
    await b.push(0, words[0])
    await b.run(3000)                                     # the host is busy elsewhere
    assert tap.rises == rises + 8 and tap.prev[0] == 0, "TCK should wait low after 8 cycles"
    await b.send(0, words[1:])
    rx = await b.drain(0, 3)
    tdo = [(w >> i) & 1 for w in rx[:2] for i in range(16)] + [(rx[2] >> (16 - 5 + i)) & 1 for i in range(5)]
    assert sum(b_ << i for i, b_ in enumerate(tdo[3:35])) == shifted
    assert tap.user == value and tap.state == RTI
    assert tap.max_low > 2000, tap.max_low
    assert not tap.errors, tap.errors[:5]


SCENARIOS = [jtag, jtag_edge]
