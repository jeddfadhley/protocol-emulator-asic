"""The whole chip in Python, pin for pin, clock for clock: the SPI host port
(a clock-level model of src/pe_spi.v) in front of the core model
(sw/pemu/model.py), with device models on the pins.

PinBench has the bench API of test/rtl_bench.py (RtlBench): every host access
goes over CS_N/SCK/MOSI/MISO bit by bit, SCK = clk / 8, so the same scenarios
and blind hand-ins run on it unchanged. Each clock it records the chip's
inputs (ui_in with the SPI pins, uio_in) and outputs (uo_out with MISO,
uio_out, uio_oe). That record is the reference for the board test
(sw/pemu/boardall.py): the inputs are what the board's player plays into the
chip, and the outputs are what the board's recorder must see.

Chip clock k (k = 0, 1, ...) is the k-th rising edge after reset is
released. in16[k] = ui_in << 8 | uio_in as the chip samples them at edge k;
out24[k] = uo_out << 16 | uio_out << 8 | uio_oe after edge k (after the
falling edge too: late pin writes have landed).
"""

from array import array

from .hostapi import HostApi
from .model import Core
from .periph import resolve

CS_BIT, SCK_BIT, MOSI_BIT, MISO_BIT = 4, 5, 6, 7
HOST_MASK = (1 << CS_BIT) | (1 << SCK_BIT) | (1 << MOSI_BIT)
RESET_IN16 = (1 << CS_BIT) << 8 | 0xFF   # inputs held during reset: CS_N high, uio pulled up


class SpiFront:
    """src/pe_spi.v, one call per rising clock edge. The falling-edge
    flop (sck_s) is updated at the start of each call, from the values the
    previous rising edge left."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.cs_s, self.sck_meta, self.sck_hist, self.sck_s, self.mosi_s = 3, 0, 0, 0, 0
        self.data_phase, self.rw, self.bitcnt = 0, 0, 0
        self.shift_in, self.shift_out = 0, 0
        self.bus_we, self.bus_addr, self.bus_wdata = 0, 0, 0

    @property
    def miso(self):
        return self.shift_out >> 15 & 1

    def edge(self, ui_in, core, uio_in):
        """One rising edge: the bus operation goes to the core (which is
        clocked here), then the SPI registers move. Returns nothing."""
        # falling edge before this rising edge: sck_s <= {sck_history, sck_meta}
        self.sck_s = (self.sck_hist & 3) << 1 | self.sck_meta
        s2, s1, s0 = self.sck_s >> 2 & 1, self.sck_s >> 1 & 1, self.sck_s & 1
        cs_n = self.cs_s >> 1 & 1
        mosi = self.mosi_s >> 1 & 1
        h0, h1 = self.sck_hist & 1, self.sck_hist >> 1 & 1
        rise = h0 and not h1
        fall = h1 and not h0
        dp, rw, bc, addr = self.data_phase, self.rw, self.bitcnt, self.bus_addr
        active = not cs_n
        load = active and dp and rw and s2 and not s1 and bc == 0
        pre = addr == 0x69 and active and dp and rw and s1 and not s0 and bc == 0
        rc = active and dp and rw and rise and bc == 15
        we_d = active and rise and dp and bc == 15 and not rw
        bank = core.bank & 3
        fifo_port = (bank == 1 and addr == 0x4F) or (bank == 0 and addr in (0x4F, 0x5F))
        is_port = fifo_port or addr == 0x69
        addr_d = addr
        if self.bus_we and not is_port:
            addr_d = (addr + 1) & 0x7F
        if active and rise:
            if not dp:
                if bc == 7:
                    addr_d = ((self.shift_in & 0x3F) << 1 | mosi) & 0x7F
            elif bc == 15 and rw and not is_port:
                addr_d = (addr + 1) & 0x7F

        rdata = core.clock(ui_in, uio_in, we=bool(self.bus_we), re=bool(load), addr=addr,
                           wdata=self.bus_wdata, rc=bool(rc), pre=bool(pre))

        self.bus_we, self.bus_addr = int(bool(we_d)), addr_d
        self.cs_s = (self.cs_s << 1 | (ui_in >> CS_BIT & 1)) & 3
        self.sck_meta = ui_in >> SCK_BIT & 1
        self.sck_hist = (h0 << 1 | s0) & 3
        self.mosi_s = (self.mosi_s << 1 | (ui_in >> MOSI_BIT & 1)) & 3
        if cs_n:
            self.data_phase, self.bitcnt, self.shift_out = 0, 0, 0
        else:
            if rise:
                old = self.shift_in
                self.shift_in = (old << 1 | mosi) & 0x7FFF
                self.bitcnt = (bc + 1) & 15
                if not dp:
                    if bc == 7:
                        self.data_phase, self.bitcnt, self.rw = 1, 0, old >> 6 & 1
                elif bc == 15 and not rw:
                    self.bus_wdata = (old << 1 | mosi) & 0xFFFF
            if load:
                self.shift_out = (rdata or 0) & 0xFFFF
            elif fall and dp and rw:
                self.shift_out = (self.shift_out << 1) & 0xFFFF


class Capped(Exception):
    """The run reached the bench's clock cap."""


class PinBench(HostApi):
    """Python chip (SpiFront + Core) with the RtlBench API. Records the
    pins every clock as change lists (time, value)."""

    def __init__(self, cap=0, half_period=4):
        self.core = Core()          # reset state, strap 0 (RESET_IN16 has ui_in[7] = 0)
        self.spi = SpiFront()
        self.half = half_period
        self.cap = cap
        self.gpio_devs, self.ui_devs, self.monitors = [], [], []
        self.dev_low = self.dev_high = self.pulldown = self.ui_drive = 0
        self.spi_bits = 1 << CS_BIT
        self.cycles = 0
        self.wires = 0xFF
        self.in_t, self.in_v = array("q"), array("l")      # change lists
        self.out_t, self.out_v = array("q"), array("l")
        self._last_in = self._last_out = None
        self.selftest = None        # (clock, xor mask): flip recorded output bits (controls)
        # Reset strap (ui_in[7] during reset): a scenario may reset the core with
        # the strap high before the first clock. The board holds the same level
        # on ui_in[7] during its reset (ref.json "reset_in"). A reset after the
        # first clock cannot be played from the pins and is flagged.
        self.reset_strap = 0
        self.late_reset = False
        core_reset = self.core.reset

        def reset(strap=0):
            if self.cycles:
                self.late_reset = True
            else:
                self.reset_strap = 1 if strap else 0
            return core_reset(strap)
        self.core.reset = reset

    # ----- wiring (as RtlBench) -----

    def gpio(self, dev):
        self.gpio_devs.append(dev)
        self.pulldown |= getattr(dev, "pulldown", 0)
        return dev

    def ui(self, dev, ui_bit):
        self.ui_devs.append((dev, ui_bit))
        self.ui_drive |= 1 << ui_bit
        return dev

    def monitor(self, dev):
        self.monitors.append(dev)
        return dev

    async def start_clock(self, strap=0):
        if strap:
            self.core.reset(strap)

    def outputs(self, miso=True):
        c = self.core
        return c.pin_out & 0x7FFF, c.pin_oe & 0xFF, self.spi.miso if miso else None

    def out24(self):
        c = self.core
        uo = self.spi.miso << 7 | (c.pin_out >> 8) & 0x7F
        return uo << 16 | (c.pin_out & 0xFF) << 8 | (c.pin_oe & 0xFF)

    # ----- one clock -----

    def _clock(self):
        if self.cap and self.cycles >= self.cap:
            raise Capped()
        c = self.core
        wires, uio, ui = resolve(c.pin_out, c.pin_oe, self.dev_low, self.ui_drive,
                                 self.dev_high, self.pulldown)
        self.wires = wires
        low = high = 0
        for d in self.gpio_devs:
            r = d.step(wires)
            if isinstance(r, tuple):
                low, high = low | r[0], high | r[1]
            else:
                low |= r
        drive = self.ui_drive
        for d, b in self.ui_devs:
            drive = (drive & ~(1 << b)) | (d.step(wires) << b)
        if self.monitors:
            early = None
            for d in self.monitors:
                if getattr(d, "half_clock", False):
                    if early is None:
                        early, _, _ = resolve(c.pad_early(), c.pin_oe, self.dev_low, self.ui_drive,
                                              self.dev_high, self.pulldown)
                    d.step2(early, wires)
                else:
                    d.step(wires)
        ui_val = (ui & ~HOST_MASK) | self.spi_bits
        v_in = ui_val << 8 | uio
        k = self.cycles
        if v_in != self._last_in:
            self.in_t.append(k)
            self.in_v.append(v_in)
            self._last_in = v_in
        self.spi.edge(ui_val, c, uio)
        v_out = self.out24()
        if self.selftest and self.selftest[0] == k:
            v_out ^= self.selftest[1]
        if v_out != self._last_out:
            self.out_t.append(k)
            self.out_v.append(v_out)
            self._last_out = v_out
        self.dev_low, self.dev_high, self.ui_drive = low & 0xFF, high & 0xFF, drive & 0xFF
        self.cycles += 1

    # ----- time -----

    async def run(self, n):
        for _ in range(n):
            self._clock()

    async def run_until(self, cond, limit=1_000_000):
        for _ in range(limit):
            if cond():
                return
            self._clock()
        raise TimeoutError("condition not met")

    # ----- SPI host (timing as RtlBench.transfer) -----

    def _set(self, bit, v):
        self.spi_bits = (self.spi_bits & ~(1 << bit)) | (int(v) << bit)

    def _wait(self, n):
        for _ in range(n):
            self._clock()

    async def transfer(self, tx):
        rx = []
        self._set(CS_BIT, 0)
        self._wait(self.half)
        for byte in tx:
            r = 0
            for i in range(7, -1, -1):
                self._set(MOSI_BIT, (byte >> i) & 1)
                self._set(SCK_BIT, 0)
                self._wait(self.half)
                self._set(SCK_BIT, 1)
                self._wait(1)
                r = (r << 1) | self.spi.miso
                self._wait(self.half - 1)
            rx.append(r)
        self._set(SCK_BIT, 0)
        self._wait(self.half)
        self._set(CS_BIT, 1)
        self._wait(self.half)
        return rx

    async def write(self, addr, value):
        await self.transfer([addr & 0x7F, (value >> 8) & 0xFF, value & 0xFF])

    async def write_burst(self, addr, values):
        tx = [addr & 0x7F]
        for v in values:
            tx += [(v >> 8) & 0xFF, v & 0xFF]
        await self.transfer(tx)

    async def read(self, addr, pop=True):
        rx = await self.transfer([0x80 | (addr & 0x7F), 0, 0])
        return rx[1] << 8 | rx[2]

    async def read_burst(self, addr, n):
        rx = await self.transfer([0x80 | (addr & 0x7F)] + [0, 0] * n)
        return [rx[1 + 2 * i] << 8 | rx[2 + 2 * i] for i in range(n)]
