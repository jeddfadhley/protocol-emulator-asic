"""A board around the Python model: the core plus external device models.

The bench API is async so that the same test scenarios (scenarios.py) run
here and on the RTL under cocotb (test/rtl_bench.py), where every host access
goes over the SPI interface. docs/programming.md, "Test bench", lists the
calls a program's test may use.
"""

from .model import Core
from .periph import resolve
from .hostapi import HostApi


class ModelBench(HostApi):
    def __init__(self, core=None):
        self.core = core or Core()
        self.gpio_devs = []
        self.ui_devs = []  # (device, ui bit)
        self.monitors = []
        self.dev_low = 0
        self.dev_high = 0
        self.pulldown = 0
        self.ui_drive = 0
        self.cycles = 0
        self.wires = 0xFF

    # ----- wiring -----

    def gpio(self, dev):
        """A device on pins 0-7. step(wires) returns the pins it pulls low,
        or (low, high) for one that also drives high; `pulldown` (optional)
        is a mask of pins with a weak resistor to ground."""
        self.gpio_devs.append(dev)
        self.pulldown |= getattr(dev, "pulldown", 0)
        return dev

    def ui(self, dev, ui_bit):
        self.ui_devs.append((dev, ui_bit))
        self.ui_drive |= 1 << ui_bit  # idle high until the device speaks
        return dev

    def monitor(self, dev):
        self.monitors.append(dev)
        return dev

    # ----- reset -----

    async def reset(self, strap=0):
        """Reset the chip again, before clock 0, with ui_in[7] = `strap` while
        reset is held (docs/isa.md section 1, the reset strap): strap=1 starts
        pins 8-14 high. RtlBench.reset does the same on the RTL. The reset
        clocks are not recorded, so the first recorded clock already shows
        the strapped levels. Only allowed before the first clock."""
        if self.cycles:
            raise RuntimeError("bench.reset() must come before the first clock "
                               "(make it the first call in setup())")
        self.core.reset(strap=strap)

    # ----- clocking -----

    def _cycle(self, we=False, re=False, addr=0, wdata=0, rc=False, pre=False):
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
        if any(getattr(d, "half_clock", False) for d in self.monitors):
            early, _, _ = resolve(c.pad_early(), c.pin_oe, self.dev_low, self.ui_drive,
                                  self.dev_high, self.pulldown)
        for d in self.monitors:
            if getattr(d, "half_clock", False):
                d.step2(early, wires)
            else:
                d.step(wires)
        rdata = c.clock(ui, uio, we=we, re=re, addr=addr, wdata=wdata, rc=rc, pre=pre)
        self.dev_low, self.dev_high, self.ui_drive = low & 0xFF, high & 0xFF, drive & 0xFF
        self.cycles += 1
        return rdata

    async def run(self, n):
        for _ in range(n):
            self._cycle()

    async def run_until(self, cond, limit=1_000_000):
        for _ in range(limit):
            if cond():
                return
            self._cycle()
        raise TimeoutError("condition not met")

    async def write(self, addr, value):
        self._cycle(we=True, addr=addr, wdata=value)

    async def read(self, addr, pop=True):
        self._cycle(pre=True, addr=addr)  # v5: the SPI slave's pre-read
        rdata = self._cycle(re=True, addr=addr)
        self._cycle(rc=pop, addr=addr)
        return rdata
