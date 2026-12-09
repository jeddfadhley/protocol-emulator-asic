"""Pin-level models of the real devices in docs/real-devices.md, stepped once
per Chronium clock like the models in pemu.periph (each returns the GPIO
pins it pulls low). They let the real-device commands run end to end on the
Python model (sw/tests/test_real_devices.py) before anything is wired.

    Bme280Model   Bosch BME280/BMP280 on I2C: register map, chip ID, soft
                  reset, calibration, data registers made from a temperature,
                  pressure and humidity by inverting the datasheet's
                  compensation (so the host's compensation must give them back)
    W25qModel     Winbond W25Q SPI NOR flash: JEDEC ID, release from power-down,
                  unique ID, status (BUSY, WEL, block protect), write enable,
                  read, page program (wraps in the page, only clears bits),
                  4 KB sector erase, busy times in clocks
    PioUartRx     the XIAO's receiver: sw/xiao/uart_rx.py's own PIO program,
                  loaded through a stand-in for MicroPython's rp2 module and
                  run cycle by cycle at the RP2040's PIO clock
    Pl011Rx       the XIAO's hardware UART0 receiver (16x oversampling, FE/BE bits)
    Pl011Tx       the XIAO's hardware UART1 transmitter, bytes back to back

What the models leave out: analogue levels, rise times, the I2C and SPI
timing limits (the RP2040's input synchronisers, the flash's tV/tSU), and the
part-to-part spread of the BME280's calibration.
"""

import os
import sys
import types

from .bme280 import calib_bytes, compensate_h, compensate_p, compensate_t
from .periph import I2cTarget, bit

# BMP280 datasheet (section 3.12) worked example: these T/P trimming values
# with adc_T = 519888 and adc_P = 415148 give 25.08 degC and 100653 Pa.
# The humidity values are those of a typical BME280 (no datasheet example).
CALIB_EXAMPLE = {"T1": 27504, "T2": 26435, "T3": -1000,
                 "P1": 36477, "P2": -10685, "P3": 3024, "P4": 2855, "P5": 140, "P6": -7,
                 "P7": 15500, "P8": -14600, "P9": 6000,
                 "H1": 75, "H2": 362, "H3": 0, "H4": 313, "H5": 50, "H6": 30}


def _search(f, lo, hi, target, rising=True):
    """The integer x in [lo, hi] whose f(x) is closest to target (f monotonic)."""
    a, b = lo, hi
    while b - a > 1:
        m = (a + b) // 2
        if (f(m) < target) == rising:
            a = m
        else:
            b = m
    return min((a, b), key=lambda x: abs(f(x) - target))


def raw_for(t_c, p_pa, h_pct, c):
    """(adc_t, adc_p, adc_h) that the datasheet compensation turns back into
    t_c, p_pa and h_pct (to its own resolution)."""
    adc_t = _search(lambda x: compensate_t(x, c)[0], 0, (1 << 20) - 1, round(t_c * 100))
    t_fine = compensate_t(adc_t, c)[1]
    adc_p = _search(lambda x: compensate_p(x, c, t_fine), 0, (1 << 20) - 1, round(p_pa * 256),
                    rising=False)
    adc_h = (_search(lambda x: compensate_h(x, c, t_fine), 0, 65535, round(h_pct * 1024))
             if "H1" in c else 0x8000)
    return adc_t, adc_p, adc_h


class _Regs:
    """The register file as I2cTarget's `mem` (reads and writes go to the model)."""

    def __init__(self, dev):
        self.dev = dev

    def __len__(self):
        return 256

    def __getitem__(self, reg):
        return self.dev.read_reg(reg)

    def __setitem__(self, reg, value):
        self.dev.write_reg(reg, value)


class Bme280Model(I2cTarget):
    """A BME280 (chip_id 0x60) or BMP280 (0x58) at `address`.

    `env(n)` gives (degC, Pa, %RH) for the n-th measurement; the data
    registers are refreshed when a read starts at 0xF7 (the datasheet's
    burst read, which is shadowed), in normal or forced mode only, for the
    channels whose oversampling is not 'skipped' (those read 0x80000 / 0x8000)."""

    def __init__(self, sda, scl, address=0x76, chip_id=0x60, calib=None, env=None):
        super().__init__(sda, scl, address=address)
        self.chip_id = chip_id
        self.calib = dict(calib or CALIB_EXAMPLE)
        if chip_id != 0x60:
            self.calib = {k: v for k, v in self.calib.items() if not k.startswith("H")}
        self.c0, self.c1 = calib_bytes(self.calib)
        self.env = env or (lambda n: (22.5, 101325.0, 45.0))
        self.samples = []            # (n, env values, raw values) of each refresh
        self.resets = 0
        self._reset()
        self.mem = _Regs(self)

    def _reset(self):
        self.ctrl_hum = self.ctrl_meas = self.config = 0
        self.osrs_h = 0              # ctrl_hum applies at the next ctrl_meas write
        self.data = bytes([0x80, 0, 0, 0x80, 0, 0, 0x80, 0])

    def _measure(self):
        n = len(self.samples)
        t, p, h = self.env(n)
        adc_t, adc_p, adc_h = raw_for(t, p, h, self.calib)
        osrs_t, osrs_p, mode = self.ctrl_meas >> 5, (self.ctrl_meas >> 2) & 7, self.ctrl_meas & 3
        if mode == 0:
            return
        if not osrs_t:
            adc_t = 0x80000
        if not osrs_p:
            adc_p = 0x80000
        if not self.osrs_h or self.chip_id != 0x60:
            adc_h = 0x8000
        self.samples.append((n, (t, p, h), (adc_t, adc_p, adc_h)))
        self.data = bytes([adc_p >> 12, (adc_p >> 4) & 0xFF, (adc_p & 15) << 4,
                           adc_t >> 12, (adc_t >> 4) & 0xFF, (adc_t & 15) << 4,
                           adc_h >> 8, adc_h & 0xFF])

    def read_reg(self, reg):
        reg &= 0xFF
        if reg == 0xD0:
            return self.chip_id
        if 0x88 <= reg <= 0xA1:
            return self.c0[reg - 0x88]
        if 0xE1 <= reg <= 0xE7 and self.chip_id == 0x60:
            return self.c1[reg - 0xE1]
        if reg == 0xF2:
            return self.ctrl_hum
        if reg == 0xF3:
            return 0                 # not measuring, NVM copied
        if reg == 0xF4:
            return self.ctrl_meas
        if reg == 0xF5:
            return self.config
        if 0xF7 <= reg <= 0xFE:
            if reg == 0xF7:
                self._measure()
            return self.data[reg - 0xF7]
        return 0

    def write_reg(self, reg, value):
        reg &= 0xFF
        if reg == 0xE0 and value == 0xB6:
            self.resets += 1
            self._reset()
        elif reg == 0xF2:
            self.ctrl_hum = value & 7
        elif reg == 0xF4:
            self.ctrl_meas = value
            self.osrs_h = self.ctrl_hum
        elif reg == 0xF5:
            self.config = value


class W25qModel:
    """A W25Q SPI NOR flash in SPI mode 0. Sparse memory (erased = 0xFF).

    Program and erase run when CS rises after a whole number of bytes, if
    WEL is set and the area is not protected (block-protect bits BP0-2 in
    status register 1 set = the whole array protected, a simplification).
    They keep BUSY for `t_pp` / `t_se` clocks, then clear WEL. While BUSY
    only Read Status (0x05) is accepted. `power_down` starts the part in deep
    power-down (only 0xAB wakes it)."""

    PAGE, SECTOR = 256, 4096

    def __init__(self, sck, mosi, miso, cs, jedec=(0xEF, 0x40, 0x17), unique=None,
                 t_pp=2_000, t_se=20_000, power_down=False, status=0):
        self.sck, self.mosi, self.miso, self.cs = sck, mosi, miso, cs
        self.jedec = bytes(jedec)
        self.size = 1 << jedec[2]
        self.unique = bytes(unique or bytes.fromhex("d1d2d3d4c5c6c7c8"))
        self.t_pp, self.t_se = t_pp, t_se
        self.mem = {}
        self.powered_down = power_down
        self.sr1 = status & 0x7C     # BP0-2, TB, SEC
        self.wel = self.busy = 0
        self.prev_sck = 0
        self.prev_cs = 1
        self.log = []                # (command, address or None) of each transaction
        self.ignored = 0             # commands dropped (busy, power-down, no WEL, protected)
        self._begin()
        self.out = 1

    # ----- memory

    def read_byte(self, a):
        return self.mem.get(a % self.size, 0xFF)

    def power_cycle(self):
        self.wel = self.busy = 0
        self.powered_down = False

    # ----- the SPI state machine

    def _begin(self):
        self.cmd = None
        self.nbytes = 0
        self.nbit = 0
        self.shift = 0
        self.addr = 0
        self.page_buf = {}
        self.cur = 0xFF              # the byte being shifted out

    def status(self):
        return self.sr1 | self.wel << 1 | int(self.busy > 0)

    def _next_out(self):
        """The byte to shift out next (after self.nbytes bytes have come in)."""
        c, k = self.cmd, self.nbytes
        if c == 0x9F:
            return self.jedec[k - 1] if 1 <= k <= 3 else 0xFF
        if c == 0xAB:
            return self.jedec[2] - 1 if k >= 4 else 0xFF      # device ID: 0x16 for a W25Q64
        if c == 0x4B:
            return self.unique[k - 5] if 5 <= k <= 12 else 0xFF
        if c == 0x05:
            return self.status()
        if c == 0x03 and k >= 4:
            return self.read_byte(self.addr + k - 4)
        return 0xFF

    def _byte_in(self, b):
        self.nbytes += 1
        if self.nbytes == 1:
            ok = (b == 0xAB) if self.powered_down else (b == 0x05 if self.busy else True)
            if not ok:
                self.ignored += 1
                self.cmd = "ignored"
                return
            self.cmd = b
            self.log.append([b, None])
            if b == 0xAB:
                self.powered_down = False
            return
        if self.cmd in (0x03, 0x02, 0x20) and 2 <= self.nbytes <= 4:
            self.addr = (self.addr << 8 | b) & 0xFFFFFF
            if self.nbytes == 4:
                self.log[-1][1] = self.addr
        elif self.cmd == 0x02 and self.nbytes > 4:
            page = self.addr & ~(self.PAGE - 1)
            off = (self.addr + self.nbytes - 5) % self.PAGE
            self.page_buf[page + off] = b

    def _cs_rise(self):
        c, whole = self.cmd, self.nbit == 0
        if c == 0x06 and whole and self.nbytes == 1:
            self.wel = 1
        elif c == 0x04 and whole and self.nbytes == 1:
            self.wel = 0
        elif c == 0xB9 and whole and self.nbytes == 1:
            self.powered_down = True
        elif c in (0x02, 0x20) and whole and self.nbytes >= (5 if c == 0x02 else 4):
            if not self.wel or self.sr1 & 0x1C:
                self.ignored += 1
                self.wel = 0
            elif c == 0x02:
                for a, v in self.page_buf.items():
                    self.mem[a % self.size] = self.read_byte(a) & v
                self.busy = self.t_pp
            else:
                base = self.addr & ~(self.SECTOR - 1)
                for a in range(base, base + self.SECTOR):
                    self.mem.pop(a % self.size, None)
                self.busy = self.t_se
        self._begin()

    def step(self, wires):
        if self.busy:
            self.busy -= 1
            if not self.busy:
                self.wel = 0
        sck, cs = bit(wires, self.sck), bit(wires, self.cs)
        if cs and not self.prev_cs:
            self._cs_rise()
        elif not cs and self.prev_cs:
            self._begin()
            self.out = 1
        elif not cs:
            if sck and not self.prev_sck:                 # sample MOSI
                self.shift = (self.shift << 1 | bit(wires, self.mosi)) & 0xFF
                self.nbit = (self.nbit + 1) % 8
                if self.nbit == 0:
                    self._byte_in(self.shift)
            elif not sck and self.prev_sck:               # shift MISO
                if self.nbit == 0:
                    self.cur = self._next_out() if self.cmd != "ignored" else 0xFF
                self.out = (self.cur >> (7 - self.nbit)) & 1
        self.prev_sck, self.prev_cs = sck, cs
        drive_low = not cs and self.cmd != "ignored" and self.out == 0
        return int(drive_low) << self.miso


# ---------------------------------------------------------------- the XIAO's PIO receiver

XIAO_UART_RX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiao", "uart_rx.py")


class _Ins:
    def __init__(self, op, *args):
        self.op, self.args, self.delay = op, args, 0

    def __getitem__(self, delay):
        self.delay = delay
        return self


def load_pio_program(path=XIAO_UART_RX, name="uart_rx"):
    """Run the MicroPython script with a stand-in rp2 module that records the
    @asm_pio program as a list of instructions (+ labels, + decorator options)."""
    progs = {}

    def asm_pio(**opts):
        def deco(fn):
            code, labels = [], {}
            names = {
                "label": lambda n: labels.__setitem__(n, len(code)),
                "x": "x", "y": "y", "pin": "pin", "pins": "pins", "x_dec": "x_dec",
                "block": "block", "noblock": "noblock", "null": "null", "isr": "isr",
            }
            for op in ("wait", "set", "in_", "jmp", "irq", "push", "pull", "mov", "out", "nop"):
                names[op] = (lambda o: lambda *a: code.append(_Ins(o, *a)) or code[-1])(op)
            g = fn.__globals__
            saved = {k: g[k] for k in names if k in g}
            g.update(names)
            try:
                fn()
            finally:
                for k in names:
                    g.pop(k, None)
                g.update(saved)
            progs[fn.__name__] = (code, labels, opts)
            return fn
        return deco

    PIO = types.SimpleNamespace(SHIFT_LEFT=0, SHIFT_RIGHT=1, JOIN_NONE=0, JOIN_TX=1, JOIN_RX=2)
    rp2 = types.ModuleType("rp2")
    rp2.asm_pio, rp2.PIO = asm_pio, PIO
    with open(path) as f:
        src = f.read()
    saved = sys.modules.get("rp2")
    sys.modules["rp2"] = rp2
    try:
        exec(compile(src, path, "exec"), {"__name__": "xiao_script", "CFG": {"_model": True}})
    finally:
        if saved is None:
            sys.modules.pop("rp2", None)
        else:
            sys.modules["rp2"] = saved
    return progs[name]


class PioUartRx:
    """sw/xiao/uart_rx.py's PIO program on the pin `pin`, at the PIO clock the
    XIAO would set (sys_hz / an 8.8 fixed-point divider for 8 x baud).

    `ppm`: the XIAO's crystal against Chronium's clock (positive: the XIAO
    runs fast). The DMA that empties the RX FIFO is taken to be instant
    (it moves a byte in a few system clocks; a byte lasts 80 PIO clocks)."""

    def __init__(self, pin, baud, chip_hz=50e6, sys_hz=125e6, ppm=0.0, path=XIAO_UART_RX):
        self.pin = pin
        self.code, self.labels, self.opts = load_pio_program(path)
        self.div = int(sys_hz * 256 // (8 * baud)) / 256
        self.t_pio = self.div / sys_hz / (1 + ppm * 1e-6)    # seconds per PIO clock
        self.t_chip = 1 / chip_hz
        self.t = 0.0                  # chip time at the start of this clock
        self.next = 0.0               # time of the next PIO clock
        self.pc = self.x = self.isr = self.delay = 0
        self.irq_wait = False
        self.rx = []                  # bytes pushed (the DMA's buffer)
        self.framing = 0

    def _cycle(self, level):
        if self.delay:
            self.delay -= 1
            return
        if self.irq_wait:             # irq(block): MicroPython's handler clears the flag
            self.irq_wait = False
            self.pc += 1
            return
        ins = self.code[self.pc]
        op, a = ins.op, ins.args
        nxt = self.pc + 1
        if op == "wait":
            if level != a[0]:
                return                # stalled: no delay while waiting
        elif op == "set":
            if a[0] == "x":
                self.x = a[1]
            else:
                raise NotImplementedError(f"set {a[0]}")
        elif op == "in_":
            self.isr = (self.isr >> a[1]) | (level << (32 - a[1]))
        elif op == "jmp":
            if len(a) == 1:
                nxt = self.labels[a[0]]
            elif a[0] == "x_dec":
                if self.x:
                    nxt = self.labels[a[1]]
                self.x = (self.x - 1) & 0xFFFFFFFF
            elif a[0] == "pin":
                if level:
                    nxt = self.labels[a[1]]
            else:
                raise NotImplementedError(f"jmp {a[0]}")
        elif op == "irq":
            self.framing += 1
            if a and a[0] == "block":
                self.irq_wait = True
                self.delay = ins.delay
                return
        elif op == "push":
            self.rx.append(self.isr >> 24)
            self.isr = 0
        else:
            raise NotImplementedError(op)
        self.pc = nxt % len(self.code)
        self.delay = ins.delay

    def step(self, wires):
        level = bit(wires, self.pin)
        end = self.t + self.t_chip
        while self.next < end:
            self._cycle(level)
            self.next += self.t_pio
        self.t = end
        return 0


def _pl011_bit_time(baud, clk=125e6, ppm=0.0):
    """Seconds per 1/16 bit of an RP2040 PL011 set to `baud` (pico-sdk's
    divider: 16x oversampling, 1/64 fractional), its crystal `ppm` fast."""
    div = int(8 * clk) // int(baud) + 1
    ib, fb = div >> 7, (div & 0x7F) >> 1
    return (ib + fb / 64) / clk / (1 + ppm * 1e-6)


class Pl011Rx:
    """The XIAO's hardware UART0 receiver (sw/xiao/uart_hw.py, forward) on
    Chronium pin `pin` (0-14): 16x oversampling, start bit confirmed at its
    middle, data and stop sampled at bit middles. Each byte is kept with the
    UARTDR error bits the DMA would read: FE (bit 8), BE (bit 10)."""

    def __init__(self, pin, baud, chip_hz=50e6, ppm=0.0):
        self.pin = pin
        self.t_tick = _pl011_bit_time(baud, ppm=ppm)
        self.t_chip = 1 / chip_hz
        self.t = self.next = 0.0
        self.state, self.cnt, self.bits, self.n = "idle", 0, 0, 0
        self.words = []

    @property
    def rx(self):
        return [w & 0xFF for w in self.words]

    def _tick(self, level):
        if self.state == "idle":
            if not level:
                self.state, self.cnt = "start", 0
            return
        self.cnt += 1
        if self.state == "start":
            if self.cnt == 8:
                if level:
                    self.state = "idle"            # a glitch, not a start bit
                else:
                    self.state, self.cnt, self.bits, self.n = "data", -8, 0, 0
            return
        if self.cnt == 8:                          # middle of a data or stop bit
            self.cnt = -8
            if self.state == "data":
                self.bits |= level << self.n
                self.n += 1
                if self.n == 8:
                    self.state = "stop"
            else:
                err = 0 if level else (1 << 8) | ((self.bits == 0) << 10)
                self.words.append(self.bits | err)
                self.state = "idle" if level else "wait_high"
        elif self.state == "wait_high" and level:
            self.state = "idle"

    def step(self, wires):
        level = bit(wires, self.pin)
        end = self.t + self.t_chip
        while self.next < end:
            self._tick(level)
            self.next += self.t_tick
        self.t = end
        return 0


class Pl011Tx:
    """The XIAO's hardware UART1 transmitter (sw/xiao/uart_hw.py, reverse):
    8N1 from a queue, back to back as DMA feeds it. A ui_in device:
    step(wires) -> the line level."""

    def __init__(self, baud, chip_hz=50e6, ppm=0.0):
        self.t_bit = 16 * _pl011_bit_time(baud, ppm=ppm)
        self.t_chip = 1 / chip_hz
        self.t = 0.0
        self.queue = []
        self.frame_t0 = None
        self.frame = None
        self.sent = 0

    def step(self, wires):
        self.t += self.t_chip
        if self.frame is None:
            if not self.queue:
                return 1
            b = self.queue.pop(0)
            self.frame = [0] + [(b >> i) & 1 for i in range(8)] + [1]
            self.frame_t0 = self.t
        k = int((self.t - self.frame_t0) / self.t_bit)
        if k >= 10:
            self.sent += 1
            self.frame = None
            return self.step_idle()
        return self.frame[k]

    def step_idle(self):
        return 1

    def busy(self):
        return bool(self.queue or self.frame)
