"""At the edge of what fits: SPI at 25 MHz, a quad-SPI flash read, and
SMBus with Packet Error Checking.

These back the "What does not fit, and why" table in
docs/new-protocols.md: each is a protocol a reviewer might expect to be
out of reach, demonstrated at the chip's limit, with the limit itself
tested where it can be.

- `spi_fast` (2 instructions): an SPI controller with one SCK period per
  2 ticks, 25 MHz at 50 MHz, the fastest square wave an engine can make
  (one pin write per clock). Writes are exact. Reads lag the clock by
  2 SCK periods (the device's output delay plus the 2-flop input
  synchronizer); `qspi_read` shows how a read handles that.
- `qspi_read` (26 instructions): a quad-SPI flash read (0x6B, Fast Read
  Quad Output) at 25 MHz SCK, 4 bits per clock, 100 Mbit/s into the
  packet RAM by DMA, with the 2-period lag absorbed by two trailing
  samples.
- `smbus_pec` (32 instructions): an SMBus controller whose PEC (CRC-8) is
  computed on the chip from every data bit seen on SDA.

The device models are written from the parts' and standards' own rules
(SPI mode 0 timing, a Winbond-style W25Q flash's 0x6B command, the SMBus
3.x PEC), independently of the firmware.
"""

from ..host import EngineConfig
from ..model import A_CTRL, A_PIN_CLR, A_PIN_SET, R_CRC, engine_base
from ..periph import bit
from . import program


def i2c_word(*a, **k):
    """pemu.scenarios.i2c_word, imported late (scenarios imports this module)."""
    from ..scenarios import i2c_word as w
    return w(*a, **k)

# ----- SPI at 25 MHz -----------------------------------------------------

SCK = 8              # uo_out[0]
CS = 9               # uo_out[1], driven by the host
MOSI = 10            # uo_out[2]


class SpiTimingDevice:
    """SPI mode 0 device that only listens: samples MOSI on each rising SCK
    edge, and records SCK's shortest high and low times and MOSI's setup and
    hold around each rising edge (in clocks)."""

    def __init__(self, sck, mosi, cs):
        self.sck, self.mosi, self.cs = sck, mosi, cs
        self.t = 0
        self.prev = None
        self.bits = []
        self.rises = []
        self.last_mosi_change = -100
        self.last_rise = -100
        self.min_setup = self.min_hold = 100
        self.min_high = self.min_low = 100
        self.last_edge = None

    def step(self, wires):
        self.t += 1
        sck, mosi, cs = bit(wires, self.sck), bit(wires, self.mosi), bit(wires, self.cs)
        if self.prev is not None:
            psck, pmosi = self.prev
            if mosi != pmosi and not cs:
                self.min_hold = min(self.min_hold, self.t - self.last_rise)
                self.last_mosi_change = self.t
            if sck != psck and not cs:
                if self.last_edge is not None:
                    width = self.t - self.last_edge
                    if sck:
                        self.min_low = min(self.min_low, width)
                    else:
                        self.min_high = min(self.min_high, width)
                self.last_edge = self.t
                if sck:
                    self.min_setup = min(self.min_setup, self.t - self.last_mosi_change)
                    self.last_rise = self.t
                    self.rises.append(self.t)
                    self.bits.append(mosi)
        self.prev = (sck, mosi)
        return 0

    def data_bytes(self):
        b = self.bits
        return [sum(b[i + k] << (7 - k) for k in range(8)) for i in range(0, len(b) - 7, 8)]


def spi_fast_cfg():
    return EngineConfig(clkdiv=0, out_base=MOSI, side_base=SCK, autopull=True, pull_thresh=16)


async def spi_25mhz(b):
    """A 256-byte write at 25 MHz SCK, fed from the packet RAM by DMA: every
    SCK period is exactly 2 clocks (no gaps while the DMA refills the FIFO),
    MOSI has a full clock (20 ns) of setup and of hold, and every byte
    arrives."""
    data = [(i * 37 + 11) & 0xFF for i in range(256)]
    words = [data[i] << 8 | data[i + 1] for i in range(0, 256, 2)]
    await b.setup(0, program("spi_fast"), 0, spi_fast_cfg())
    await b.write(A_PIN_SET, 1 << CS)                 # deselected
    dev = b.gpio(SpiTimingDevice(SCK, MOSI, CS))
    await b.ram_write(0, words)
    await b.write(A_PIN_CLR, 1 << CS)
    await b.dma(0, 0, 128)                           # 128 words to the TX FIFO
    await b.start(1)
    await b.run_until(lambda: len(dev.bits) >= 2048, 200_000)
    await b.write(A_PIN_SET, 1 << CS)
    assert dev.data_bytes() == data
    span = dev.rises[2047] - dev.rises[0]
    assert span == 2 * 2047, f"SCK stalled: {span} clocks for 2047 periods"
    assert dev.min_high == dev.min_low == 1, (dev.min_high, dev.min_low)
    assert dev.min_setup >= 1 and dev.min_hold >= 1, (dev.min_setup, dev.min_hold)


# ----- quad-SPI flash read ----------------------------------------------

IO = (0, 1, 2, 3)    # uio 0-3: IO0 (DI), IO1 (DO), IO2 (WP#), IO3 (HOLD#)
FAST_READ_QUAD_OUT = 0x6B
DUMMY = 8


class QuadFlash:
    """A quad-SPI NOR flash (W25Q-style) answering 0x6B, Fast Read Quad
    Output: command and 24-bit address on IO0, sampled on rising SCK;
    8 dummy clocks; from the falling edge that ends the last dummy clock,
    one nibble per falling edge on IO3..IO0 (high nibble first), valid
    `tco` clocks after the edge. Deselecting (CS high) ends the command.

    `chip_oe()`, when given, returns the chip's PIN_OE so the model can
    report bus contention: the chip driving an IO line while the flash
    does."""

    def __init__(self, sck, cs, mem, tco=0, chip_oe=None):
        self.sck, self.cs, self.mem, self.tco, self.chip_oe = sck, cs, mem, tco, chip_oe
        self.t = 0
        self.prev_sck = 0
        self.errors = []
        self.reads = []
        self.clocks = []
        self._deselect()

    def _deselect(self):
        self.rises = 0
        self.rise_times = []
        self.shift = 0
        self.driving = False
        self.nibble = 0xF
        self.pending = []
        self.addr = 0
        self.nib_index = 0

    def step(self, wires):
        self.t += 1
        sck, cs = bit(wires, self.sck), bit(wires, self.cs)
        if cs:
            if self.rises:
                self.clocks.append(self.rise_times)
                self._deselect()
            self.prev_sck = sck
            return 0
        if sck and not self.prev_sck:
            self.rise_times.append(self.t)
            if self.rises < 32:
                self.shift = (self.shift << 1) | bit(wires, IO[0])
            self.rises += 1
            if self.rises == 8 and self.shift != FAST_READ_QUAD_OUT:
                self.errors.append(f"t={self.t}: command {self.shift:#04x}")
            if self.rises == 32:
                self.addr = self.shift & 0xFFFFFF
                self.reads.append(self.addr)
        elif not sck and self.prev_sck and self.rises >= 32 + DUMMY:
            byte = self.mem[(self.addr + self.nib_index // 2) % len(self.mem)]
            nib = byte >> 4 if self.nib_index % 2 == 0 else byte & 0xF
            self.nib_index += 1
            self.driving = True
            self.pending.append((self.t + self.tco, nib))
        self.prev_sck = sck
        while self.pending and self.pending[0][0] <= self.t:
            self.nibble = self.pending.pop(0)[1]
        if self.driving and self.chip_oe is not None:
            clash = self.chip_oe() & sum(1 << p for p in IO)
            if clash:
                self.errors.append(f"t={self.t}: contention on {clash:#x}")
        if not self.driving:
            return 0
        return sum((1 - ((self.nibble >> k) & 1)) << IO[k] for k in range(4))


def qspi_cfg():
    return EngineConfig(clkdiv=0, out_base=IO[0], out_count=1, set_base=IO[0], set_count=4,
                        in_base=IO[0], side_base=SCK, autopull=True, autopush=True)


async def qspi_setup(b, mem, tco):
    await b.setup(0, program("qspi_read"), 0, qspi_cfg())
    await b.write(A_PIN_SET, 1 << CS)
    core = getattr(b, "core", None)
    flash = b.gpio(QuadFlash(SCK, CS, mem, tco=tco,
                             chip_oe=(lambda: core.pin_oe) if core else None))
    await b.start(1)
    return flash


async def qspi_read(b, flash, addr, nbytes, ram=0):
    """Read nbytes (odd) from addr into the packet RAM at `ram`; return them.
    nq = 2 * nbytes quad clocks; with the 2 trailing samples that is
    nbytes + 1 bytes, (nbytes + 1) / 2 words, and the first byte is junk."""
    assert nbytes % 2 == 1
    nq = 2 * nbytes
    words = (nbytes + 1) // 2
    await b.dma(0, ram, words, rx=True)
    # A slow SPI host can fill the FIFO before SCK starts. The fifth word
    # is consumed while SCK is low between the address and dummy phases.
    controls = await b.read(A_CTRL)
    await b.write(A_CTRL, controls & ~1)
    cmd = FAST_READ_QUAD_OUT << 24 | addr
    await b.send(0, [31, cmd >> 16, cmd & 0xFFFF, DUMMY - 1])
    await b.write(A_PIN_CLR, 1 << CS)
    await b.write(A_CTRL, controls | 1)
    await b.send(0, [nq - 1])
    for _ in range(1000):
        if (await b.dma_state(0))[1] == 0:
            break
        await b.run(50)
    else:
        raise TimeoutError("quad read did not finish")
    await b.write(A_PIN_SET, 1 << CS)
    got = await b.ram_read(ram, words)
    stream = [w >> s & 0xFF for w in got for s in (8, 0)]
    return stream[1:]                         # the first byte is the 2-sample lag


async def qspi(b):
    """Two quad reads at 25 MHz SCK (100 Mbit/s): 255 bytes and 7 bytes, from
    a flash whose output is valid 0 and then 1 clock (up to 40 ns) after
    SCK falls. Every byte matches; the chip and the flash never drive an IO
    line at the same time."""
    mem = [(i * 73 + 5) & 0xFF for i in range(4096)]
    flash = await qspi_setup(b, mem, tco=0)
    assert await qspi_read(b, flash, 0x000123, 255) == mem[0x123:0x123 + 255]
    flash.tco = 1
    assert await qspi_read(b, flash, 0x000F00, 7) == mem[0xF00:0xF07]
    assert flash.reads == [0x123, 0xF00]
    assert len(flash.clocks) == 2
    for edges, nbytes in zip(flash.clocks, (255, 7)):
        assert len(edges) == 32 + DUMMY + 2 * nbytes
        # Setup holds SCK low between address and dummy. All active cells
        # in the command, eight standard dummy pulses and data span two clocks.
        for phase in (edges[:32], edges[32:]):
            assert all(b - a == 2 for a, b in zip(phase, phase[1:]))
    assert not flash.errors, flash.errors[:3]


async def qspi_too_slow(b):
    """The limit, tested: a flash whose output takes 2 clocks (40-60 ns) after
    SCK falls is past the fixed 2-period lag, and the bytes come back
    shifted by half a byte. (Such a part needs a slower clock, or a third
    trailing sample.)"""
    mem = [(i * 73 + 5) & 0xFF for i in range(256)]
    flash = await qspi_setup(b, mem, tco=2)
    got = await qspi_read(b, flash, 0x40, 7)
    assert got != mem[0x40:0x47]
    want = [((mem[0x40 + i - 1] if i else 0xF0) << 4 | mem[0x40 + i] >> 4) & 0xFF for i in range(7)]
    assert got[1:] == want[1:], ([hex(g) for g in got], [hex(w) for w in want])


# ----- SMBus with PEC ---------------------------------------------------

SDA, SCL = 4, 5
SMB_ADDR = 0x0B      # the Smart Battery address


def crc8(data):
    """SMBus PEC: CRC-8, polynomial x^8 + x^2 + x + 1, initial 0, MSB first."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


class SmbusTarget:
    """An SMBus target that requires PEC, with 16-bit registers (Write Word
    and Read Word, SMBus 3.x section 6.5.4-6.5.5).

    Write Word: S addr+W, cmd, lo, hi, PEC, P. The target checks the PEC
    over the four bytes before it; a wrong one is NACKed and the write is
    discarded. Read Word: S addr+W, cmd, Sr, addr+R, then the target sends
    lo, hi and the PEC over all five bytes. `flip` XORs the next read's high
    byte on the wire after the PEC is computed (a bit hit by noise)."""

    def __init__(self, sda, scl, address=SMB_ADDR, regs=None):
        self.sda, self.scl, self.address = sda, scl, address
        self.regs = dict(regs or {})
        self.flip = 0
        self.prev_sda = self.prev_scl = 1
        self.mode = "idle"
        self.drive = 0
        self.log = []

    def step(self, wires):
        sda, scl = bit(wires, self.sda), bit(wires, self.scl)
        if scl and self.prev_scl and self.prev_sda and not sda:
            self._start()
        elif scl and self.prev_scl and not self.prev_sda and sda:
            self.mode, self.drive = "idle", 0
        elif scl and not self.prev_scl:
            self._rise(sda)
        elif not scl and self.prev_scl:
            self._fall()
        self.prev_sda, self.prev_scl = sda, scl
        return self.drive << self.sda

    def _start(self):
        if self.mode == "idle":
            self.bytes = []                 # a new transaction
        self.mode, self.nbit, self.shift, self.drive = "addr", 0, 0, 0

    def _rise(self, sda):
        if self.mode not in ("addr", "write", "read"):
            return
        if self.nbit < 8:
            self.shift = (self.shift << 1) | sda
        self.nbit += 1
        if self.nbit == 9 and self.mode == "read" and sda:
            self.mode = "done"              # the controller NACKed: stop sending

    def _fall(self):
        if self.mode not in ("addr", "write", "read"):
            self.drive = 0
            return
        if self.nbit == 8:
            if self.mode == "read":
                self.drive = 0              # the controller's ACK
                return
            byte = self.shift & 0xFF
            self.bytes.append(byte)
            if self.mode == "addr":
                self.ack = (byte >> 1) == self.address
                self.rw = byte & 1
            else:
                self.ack = self._written()
            self.drive = int(self.ack)
        elif self.nbit == 9:
            self.nbit, self.shift = 0, 0
            if self.mode == "addr":
                self.mode = ("read" if self.rw else "write") if self.ack else "done"
                self.nread = 0
            elif self.mode == "write" and not self.ack:
                self.mode = "done"
            if self.mode == "read":
                self.out = self._next_read()
                self.drive = 1 - (self.out >> 7 & 1)
            else:
                self.drive = 0
        elif self.mode == "read":
            self.drive = 1 - (self.out >> (7 - self.nbit) & 1)
        else:
            self.drive = 0

    def _written(self):
        n = len(self.bytes) - 1             # bytes after the address
        if n < 4:
            return True
        if n == 4:
            addr_w, cmd, lo, hi, pec = self.bytes
            ok = crc8(self.bytes[:4]) == pec
            self.log.append(("write", cmd, lo | hi << 8, ok))
            if ok:
                self.regs[cmd] = lo | hi << 8
            return ok
        return False

    def _next_read(self):
        cmd = self.bytes[1]
        value = self.regs.get(cmd, 0xFFFF)
        seq = [value & 0xFF, value >> 8]
        seq.append(crc8(self.bytes + seq))  # addr+W, cmd, addr+R, lo, hi
        k = self.nread
        self.nread += 1
        if k == 0:
            self.log.append(("read", cmd, value))
        byte = seq[k] if k < 3 else 0xFF
        if k == 1:
            byte ^= self.flip
            self.flip = 0
        return byte


def smbus_cfg():
    return EngineConfig(clkdiv=1, out_base=SDA, set_base=SDA, set_count=1, side_base=SCL,
                        in_base=SDA, timeout=400, crc_in=True, crc_poly=0x07 << 8)


async def smbus_setup(b, regs):
    dev = b.gpio(SmbusTarget(SDA, SCL, regs=regs))
    await b.setup(0, program("smbus_pec"), 0, smbus_cfg())
    await b.start(1)
    return dev


async def write_word(b, cmd, value, pec_error=0):
    """Write Word with PEC. The chip computes the PEC; the host reads it from
    the CRC register and sends it. Returns True if the target ACKed it."""
    a = SMB_ADDR << 1
    await b.send(0, [i2c_word(a, start=True), i2c_word(cmd),
                     i2c_word(value & 0xFF), i2c_word(value >> 8)])
    res = await b.drain(0, 4)
    assert [r & 1 for r in res] == [0] * 4, [hex(r) for r in res]
    pec = await b.read(engine_base(0) + R_CRC, pop=False) >> 8
    assert pec == crc8([a, cmd, value & 0xFF, value >> 8]), hex(pec)
    await b.send(0, [i2c_word(pec ^ pec_error, stop=True)])
    return (await b.drain(0, 1))[0] & 1 == 0


async def read_word(b, cmd):
    """Read Word with PEC. Returns (value, intact): intact when the chip's CRC
    register is 0 after the target's PEC byte."""
    a = SMB_ADDR << 1
    await b.send(0, [i2c_word(a, start=True), i2c_word(cmd), i2c_word(a | 1, start=True),
                     i2c_word(ack=True), i2c_word(ack=True), i2c_word(ack=False, stop=True)])
    res = await b.drain(0, 6)
    data = [r >> 2 & 0xFF for r in res]
    assert [r & 1 for r in res] == [0, 0, 0, 0, 0, 1], [hex(r) for r in res]
    crc = await b.read(engine_base(0) + R_CRC, pop=False)
    return data[3] | data[4] << 8, crc == 0


async def smbus_pec(b):
    """Write Word and Read Word with PEC to a target that requires it: the
    PEC the chip computes is accepted, and the chip's check of the target's
    PEC passes. The PEC covers both directions and the repeated START's
    address byte, never the ACK bits."""
    dev = await smbus_setup(b, {0x09: 0x2EE0})      # Voltage(): 12.000 V
    assert await read_word(b, 0x09) == (0x2EE0, True)
    assert await write_word(b, 0x01, 0x01F4)        # RemainingCapacityAlarm(): 500 mAh
    assert dev.regs[0x01] == 0x01F4
    assert await read_word(b, 0x01) == (0x01F4, True)
    assert dev.log == [("read", 0x09, 0x2EE0), ("write", 0x01, 0x01F4, True),
                       ("read", 0x01, 0x01F4)]


async def smbus_pec_errors(b):
    """A wrong PEC sent to the target is NACKed and the write discarded; a
    bit flipped on the wire during a read leaves the chip's CRC non-zero;
    the next transfers are clean."""
    dev = await smbus_setup(b, {0x02: 0x1234})
    assert not await write_word(b, 0x02, 0xBEEF, pec_error=0x01)
    assert dev.regs[0x02] == 0x1234
    dev.flip = 0x08
    value, intact = await read_word(b, 0x02)
    assert value == 0x1234 ^ 0x0800 and not intact
    assert await read_word(b, 0x02) == (0x1234, True)
    assert await write_word(b, 0x02, 0xBEEF)
    assert dev.regs[0x02] == 0xBEEF


SCENARIOS = [spi_25mhz, qspi, qspi_too_slow, smbus_pec, smbus_pec_errors]
