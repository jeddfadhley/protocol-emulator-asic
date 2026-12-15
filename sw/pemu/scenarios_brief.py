"""Scenarios for the programs added for the brief's SPI modes and I2C target.

The programs are in sw/programs/added/: spi_master_mode1, spi_master_mode2,
spi_master_mode3 (the controller in SPI modes 1 to 3; spi_master is mode 0),
spi_device_modes (the device in any mode) and i2c_target (the chip as an I2C
target). They were written after the counted runs, so they are not among the
72 shipped programs the headline numbers count (docs/new-protocols.md).

Each scenario runs on the Python model (sw/tests/test_scenarios_model.py)
and on the RTL (test/test.py), against a device or controller model written
here, and decodes the pins with sigrok's own decoder (pemu.sigrok).
"""

import os

from . import sigrok
from .asm import assemble_file
from .host import EngineConfig
from .model import A_CTRL, A_PIN_CLR, A_PIN_OE, A_PIN_SET
from .periph import bit

ADDED = os.path.join(os.path.dirname(__file__), "..", "programs", "added")


def program(name):
    return assemble_file(os.path.join(ADDED, name + ".pasm"))


# ----- device and controller models --------------------------------------------------

class SpiModeDevice:
    """SPI device in mode 0-3, MSB first, 8-bit words, on GPIO pins. It
    samples MOSI on the sampling edge, shifts MISO on the other, and with
    CPHA 0 puts its first bit out when selected. Answers with `responses`
    (0xFF when empty). MISO reaches the wire `tco` clocks after the edge
    (see scenarios.SlowSpiSlave for the bench's own latency)."""

    def __init__(self, sck, mosi, miso, cs, cpol, cpha, responses=(), tco=0):
        self.sck, self.mosi, self.miso, self.cs = sck, mosi, miso, cs
        self.cpol, self.cpha = cpol, cpha
        self.responses = list(responses)
        self.received = []
        self.prev_sck, self.prev_cs = cpol, 1
        self.n = self.rx = self.tx = 0
        self.out = 1
        self.line = [1] * tco

    def _next(self):
        return self.responses.pop(0) if self.responses else 0xFF

    def step(self, wires):
        sck, cs = bit(wires, self.sck), bit(wires, self.cs)
        if not cs and self.prev_cs:                     # selected
            self.n = self.rx = 0
            if self.cpha == 0:
                self.tx = self._next()
                self.out = self.tx >> 7 & 1
        if not cs and sck != self.prev_sck:
            leading = sck != self.cpol                  # the first edge of a bit
            if leading == (self.cpha == 0):             # the sampling edge
                self.rx = (self.rx << 1 | bit(wires, self.mosi)) & 0xFF
                self.n += 1
                if self.n % 8 == 0:
                    self.received.append(self.rx)
            else:                                       # the shifting edge
                k = self.n % 8
                if self.cpha == 0:
                    if k == 0:
                        self.tx = self._next()
                    self.out = self.tx >> (7 - k) & 1
                else:
                    if k == 0:
                        self.tx = self._next()
                    self.out = self.tx >> (7 - k) & 1
        self.prev_sck, self.prev_cs = sck, cs
        self.line.append(self.out)
        return (1 - self.line.pop(0)) << self.miso


class SpiModeController:
    """SPI controller in mode 0-3 (MSB first) driving the chip as a device
    on ui pins. `frames` are byte lists, one CS_N low period each. Received
    MISO bytes go to `received`, one list per frame. ports() gives (CS_N,
    SCK, MOSI) devices for bench.ui(). Waits for `go`."""

    def __init__(self, miso_pin, frames, cpol, cpha, half=16, gap=40):
        self.miso, self.cpol, self.cpha = miso_pin, cpol, cpha
        self.half, self.gap = half, gap
        self.frames = list(frames)
        self.received = []
        self.cs, self.sck, self.mosi = 1, cpol, 0
        self.t = 0
        self.done = self.go = False
        self._plan = self._run()

    def _wait(self, n):
        for _ in range(n):
            yield

    def _run(self):
        while not self.go:
            yield
        for frame in self.frames:
            yield from self._wait(self.gap)
            self.cs = 0
            got, cur = [], 0
            bits = [(b >> (7 - i)) & 1 for b in frame for i in range(8)]
            for k, b in enumerate(bits):
                if self.cpha == 0:
                    self.mosi = b
                    yield from self._wait(self.half)
                    self.sck = 1 - self.cpol            # leading edge: sample
                    wires = yield
                    cur = cur << 1 | (wires >> self.miso) & 1
                    yield from self._wait(self.half - 1)
                    self.sck = self.cpol
                else:
                    yield from self._wait(self.half)
                    self.sck = 1 - self.cpol            # leading edge: shift
                    self.mosi = b
                    yield from self._wait(self.half)
                    self.sck = self.cpol                # trailing edge: sample
                    wires = yield
                    cur = cur << 1 | (wires >> self.miso) & 1
                if k % 8 == 7:
                    got.append(cur)
                    cur = 0
            yield from self._wait(self.half)
            self.cs = 1
            self.received.append(got)
        yield from self._wait(self.gap)
        self.done = True
        while True:
            yield

    def step(self, wires):
        self._plan.send(wires) if self.t else next(self._plan)
        self.t += 1

    def ports(self):
        ctl = self

        class Port:
            def __init__(self, attr, lead):
                self.attr, self.lead = attr, lead

            def step(self, wires):
                if self.lead:
                    ctl.step(wires)
                return getattr(ctl, self.attr)

        return Port("cs", True), Port("sck", False), Port("mosi", False)


class I2cController:
    """I2C controller on GPIO pins, open drain, with clock stretching.

    `txns` is a list of dicts: addr (7 bit), write (bytes, optional), read
    (count, optional). With both, the write is followed by a repeated
    START and the read. Times are in clocks: `low` and `high` per SCL
    half, `hold` from SCL falling to the controller's own SDA change.
    Results per transaction go to `results`: {"acks": [bool...], "read":
    [bytes]}. Waits for `go`."""

    def __init__(self, sda, scl, txns, low, high, hold=15):
        self.sda, self.scl = sda, scl
        self.txns = list(txns)
        self.low, self.high, self.hold = low, high, hold
        self.sda_lo = self.scl_lo = 0
        self.wires = 0xFF
        self.results = []
        self.done = self.go = False
        self._plan = self._run()

    def _wait(self, n):
        for _ in range(n):
            yield

    def _rise(self):
        self.scl_lo = 0
        yield
        while not bit(self.wires, self.scl):            # stretched
            yield

    def _bit(self, b):
        """SCL low on entry and exit. Sends b, returns SDA at mid-high."""
        yield from self._wait(self.hold)
        self.sda_lo = 1 - b
        yield from self._wait(self.low - self.hold)
        yield from self._rise()
        yield from self._wait(self.high // 2)
        got = bit(self.wires, self.sda)
        yield from self._wait(self.high - self.high // 2)
        self.scl_lo = 1
        return got

    def _byte(self, v, res):
        for i in range(7, -1, -1):
            yield from self._bit(v >> i & 1)
        ack = yield from self._bit(1)
        res["acks"].append(ack == 0)
        return ack == 0

    def _read(self, last):
        v = 0
        for _ in range(8):
            v = v << 1 | (yield from self._bit(1))
        yield from self._bit(1 if last else 0)
        return v

    def _start(self, repeated):
        if repeated:                                    # SCL low: release SDA, then SCL
            yield from self._wait(self.hold)
            self.sda_lo = 0
            yield from self._wait(self.low - self.hold)
            yield from self._rise()
            yield from self._wait(self.high)
        self.sda_lo = 1
        yield from self._wait(self.high)
        self.scl_lo = 1

    def _stop(self):
        yield from self._wait(self.hold)
        self.sda_lo = 1
        yield from self._wait(self.low - self.hold)
        yield from self._rise()
        yield from self._wait(self.high)
        self.sda_lo = 0
        yield from self._wait(self.low)

    def _run(self):
        while not self.go:
            yield
        yield from self._wait(self.low)
        for t in self.txns:
            res = {"acks": [], "read": []}
            self.results.append(res)
            yield from self._start(False)
            ok = True
            if t.get("write") is not None:
                ok = yield from self._byte(t["addr"] << 1, res)
                for v in t["write"] if ok else ():
                    if not (yield from self._byte(v, res)):
                        break
            if ok and t.get("read"):
                yield from self._start(t.get("write") is not None)
                if (yield from self._byte(t["addr"] << 1 | 1, res)):
                    for i in range(t["read"]):
                        res["read"].append((yield from self._read(i == t["read"] - 1)))
            yield from self._stop()
        self.done = True
        while True:
            yield

    def step(self, wires):
        self.wires = wires
        next(self._plan)
        return self.sda_lo << self.sda | self.scl_lo << self.scl


# ----- helpers --------------------------------------------------------------------------

async def drain_ready(b, engine):
    """Pop whatever the RX FIFO holds now."""
    level = ((await b.status(engine)) >> 8) & 7
    return [await b.pop(engine) for _ in range(level)]


def runs_of(samples, b, lo, hi):
    """Lengths of the inner runs of trace bit b between sample lo and hi."""
    out, start, prev = [], None, None
    for i in range(lo, hi):
        v = samples[i] >> b & 1
        if prev is not None and v != prev:
            if start is not None:
                out.append(i - start)
            start = i
        prev = v
    return out


def edges(samples, b):
    return [i for i in range(1, len(samples)) if (samples[i] ^ samples[i - 1]) >> b & 1]


def anns(r, name):
    """Values of the annotations `name`: their shortest text, in hex ("42"
    of "Address write: 42"). The I2C decoder also gives the R/W bit an
    address annotation ("W", "R"), which has no value and is left out."""
    out = []
    for ss, es, dec, kind, d in r:
        if kind == "ann" and d[0] == name:
            try:
                out.append(int(d[1][-1], 16))
            except ValueError:
                pass
    return out


# ----- SPI controller, modes 1 to 3 ---------------------------------------------------

SCK, MOSI, MISO, CS = 0, 1, 2, 3
SENT = [0x9F, 0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE]
REPLY = [0xA5, 0x3C, 0x81, 0x7E, 0x00, 0xFF, 0x96, 0x01]
MODE_PROGRAM = {1: "spi_master_mode1", 2: "spi_master_mode2", 3: "spi_master_mode3"}


async def spi_mode_run(b, mode, clkdiv, tco=0, sent=SENT, reply=REPLY):
    """Exchange bytes in `mode` at CLKDIV `clkdiv` with a device model that
    answers `tco` clocks late. The host drains the RX FIFO late, so the
    engine waits for it mid-transfer. Returns (bytes read, device, trace)."""
    cpol, cpha = mode >> 1, mode & 1
    tick = clkdiv + 1
    dev = b.gpio(SpiModeDevice(SCK, MOSI, MISO, CS, cpol, cpha, reply, tco))
    tr = b.monitor(sigrok.Trace(b))
    cfg = EngineConfig(clkdiv=clkdiv, out_base=MOSI, in_base=MISO, side_base=SCK,
                       autopull=cpha == 0, autopush=True, push_thresh=8, pull_thresh=8)
    await b.setup(0, program(MODE_PROGRAM[mode]), 0, cfg)
    await b.write(A_PIN_SET, 1 << CS | cpol << SCK)
    await b.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
    await b.start(1)
    await b.run(8 * tick)
    await b.write(A_PIN_CLR, 1 << CS)
    await b.send(0, [x << 8 for x in sent])
    await b.run(64 * tick)                  # let the RX FIFO fill: the engine waits
    got = await b.drain(0, len(sent))
    await b.run(8 * tick)
    await b.write(A_PIN_SET, 1 << CS)
    await b.run(8 * tick)
    await b.write(A_CTRL, 0)                # stop, so the next call can load
    b.gpio_devs.remove(dev)
    b.monitors.remove(tr)
    return got, dev, tr.samples


def spi_mode_check(mode, clkdiv, got, dev, s, sent=SENT, reply=REPLY, sigrok_miso=True):
    cpol, cpha = mode >> 1, mode & 1
    tick = clkdiv + 1
    assert dev.received == sent, (mode, clkdiv, dev.received)
    assert got == reply, (mode, clkdiv, bytes(got).hex(" "))
    r = sigrok.decode("spi", s, {"clk": SCK, "mosi": MOSI, "miso": MISO, "cs": CS}, 50e6,
                      {"cpol": cpol, "cpha": cpha})
    assert not sigrok.texts(r, "warning"), sigrok.texts(r, "warning")
    assert anns(r, "mosi-data") == sent, anns(r, "mosi-data")
    if sigrok_miso:
        assert anns(r, "miso-data") == reply, anns(r, "miso-data")
    cs = edges(s, CS)
    assert len(cs) == 2, cs
    assert all(s[i] >> SCK & 1 == cpol for i in cs), "SCK not at its idle level at CS edges"
    assert s[cs[0] - 1] >> SCK & 1 == cpol
    # (enabling SCK's output with CPOL 0 can make one edge before CS falls:
    # the released pin reads as pulled up)
    sck = [i for i in edges(s, SCK) if cs[0] < i < cs[1]]
    assert len(sck) == 16 * len(sent), (len(sck), cs)
    # Every SCK half period is at least 2 ticks (a high or low run, wherever it is)
    halves = runs_of(s, SCK, cs[0], cs[1])
    assert min(halves) == 2 * tick, (min(halves), tick)
    assert s[sck[0]] >> SCK & 1 != cpol   # the first edge leaves the idle level


async def spi_mode_one(b, mode):
    # sigrok reads MISO at the edge opposite the shifting one, half a period
    # later; it checks MISO only where the device model answers within that
    # (2 clocks on the model bench: CLKDIV 1 and up, tco 0). The chip samples
    # later, so it reads the slower cases too.
    for clkdiv, tco in ((0, 0), (1, 0), (3, 0), (3, 12)):
        got, dev, s = await spi_mode_run(b, mode, clkdiv, tco)
        spi_mode_check(mode, clkdiv, got, dev, s, sigrok_miso=clkdiv >= 1 and tco == 0)


async def spi_master_mode1(b):
    """SPI mode 1 (CPOL 0, CPHA 1) controller at CLKDIV 0, 1 and 3 (12.5,
    6.25 and 3.125 MHz at 50 MHz), with a device answering at once and, at
    CLKDIV 3, 12 clocks late. The device model gets every byte sent, the
    chip reads every byte answered, and sigrok's decoder agrees."""
    await spi_mode_one(b, 1)


async def spi_master_mode2(b):
    """SPI mode 2 (CPOL 1, CPHA 0), as spi_master_mode1."""
    await spi_mode_one(b, 2)


async def spi_master_mode3(b):
    """SPI mode 3 (CPOL 1, CPHA 1), as spi_master_mode1."""
    await spi_mode_one(b, 3)


async def spi_master_mode_limit(b):
    """The read limit, tested for modes 1 and 3 as scenarios.spi_master_read_limit
    does for mode 0: a device slower than 4 * (CLKDIV + 1) - 2 clocks is read
    one bit late (at CLKDIV 1: within 2 clocks right, 7-8 clocks late wrong)."""
    from .scenarios import one_bit_late
    for mode in (1, 3):
        got, _, _ = await spi_mode_run(b, mode, 1, 2)
        assert got == REPLY, (mode, bytes(got).hex(" "))
        got, _, _ = await spi_mode_run(b, mode, 1, 7)
        late = one_bit_late(REPLY)
        assert got != REPLY and [g & 0x7E for g in got] == [w & 0x7E for w in late], \
            (mode, bytes(got).hex(" "))


# ----- SPI device, modes 0 to 3 -------------------------------------------------------

SPID_MISO, SPID_MOSI = 0, 8   # MISO on uio[0]; MOSI, SCK, CS_N on ui_in[0], [1], [2]


async def spi_device_mode_run(b, mode, half, frames, replies):
    cpol, cpha = mode >> 1, mode & 1
    cfg = EngineConfig(clkdiv=0, out_base=SPID_MISO, set_base=SPID_MISO, set_count=1,
                       in_base=SPID_MOSI, jmp_pin=SPID_MOSI + 2, autopush=True,
                       push_thresh=8, pull_thresh=8, x=0xFF00, y=cpha)
    await b.setup(0, program("spi_device_modes"), 0, cfg)
    ctl = SpiModeController(SPID_MISO, frames, cpol, cpha, half=half)
    ports = []
    for k, port in enumerate(ctl.ports()):              # CS_N, SCK, MOSI
        ports.append(b.ui(port, (SPID_MOSI - 8) + (2, 1, 0)[k]))
    tr = b.monitor(sigrok.Trace(b))
    for r in replies:
        await b.push(0, r << 8)
    await b.start(1)
    ctl.go = True
    await b.run_until(lambda: ctl.done, limit=400_000)
    got = await b.drain(0, sum(len(f) for f in frames))
    await b.write(A_CTRL, 0)
    b.ui_devs[:] = [(d, k) for d, k in b.ui_devs if d not in ports]
    b.monitors.remove(tr)
    return ctl, got, tr.samples


async def spi_device_modes(b):
    """The chip as an SPI device in all four modes, at SCK = clk / 32 and
    clk / 16 (1.56 and 3.125 MHz at 50 MHz): it receives what the
    controller sends, answers from the TX FIFO, then with X (0xFF), and
    sigrok decodes the same bytes. With CPHA 0 the third reply byte goes
    out as the first frame ends and is dropped (the program header)."""
    U = sigrok.Trace.ui
    frames = [[0x9F, 0x11], [0x22, 0x33]]
    for mode in range(4):
        for half in (16, 8):
            ctl, got, s = await spi_device_mode_run(b, mode, half, frames, [0xA5, 0x3C, 0x0F])
            assert got == [0x9F, 0x11, 0x22, 0x33], (mode, half, got)
            miso = [0xA5, 0x3C, 0x0F, 0xFF] if mode & 1 else [0xA5, 0x3C, 0xFF, 0xFF]
            assert ctl.received == [miso[:2], miso[2:]], (mode, half, ctl.received)
            r = sigrok.decode("spi", s, {"clk": U(1), "mosi": U(0), "miso": SPID_MISO, "cs": U(2)},
                              50e6, {"cpol": mode >> 1, "cpha": mode & 1})
            assert not sigrok.texts(r, "warning"), sigrok.texts(r, "warning")
            assert anns(r, "mosi-data") == [0x9F, 0x11, 0x22, 0x33], (mode, anns(r, "mosi-data"))
            assert anns(r, "miso-data") == miso, (mode, anns(r, "miso-data"))


# ----- I2C target ---------------------------------------------------------------------

SDA, SCL = 4, 5
ADDR = 0x42
I2C_RATES = {100: (250, 250), 400: (70, 55)}   # SCL low, high in clocks at 50 MHz


def i2c_target_cfg():
    return EngineConfig(clkdiv=0, in_base=SDA, out_base=SDA, set_base=SDA, set_count=1,
                        jmp_pin=SCL, pull_thresh=8, y=0x80 | ADDR)


I2C_TXNS = [dict(addr=ADDR, write=[0x10, 0x00, 0xFF, 0x55]),     # three bytes at register 0x10
            dict(addr=ADDR, write=[0x10], read=3),                # pointer, repeated START, read 3
            dict(addr=0x50, write=[0xAA]),                        # another device: no ACK
            dict(addr=ADDR, read=2)]                              # read, the TX FIFO runs dry


async def i2c_target_run(b, khz, txns=I2C_TXNS, replies=(0xDE, 0xAD, 0xBE), drain=True):
    low, high = I2C_RATES[khz]
    ctl = b.gpio(I2cController(SDA, SCL, txns, low, high))
    tr = b.monitor(sigrok.Trace(b))
    await b.setup(0, program("i2c_target"), 0, i2c_target_cfg())
    for r in replies:
        await b.push(0, r << 8)
    await b.start(1)
    ctl.go = True
    got = []
    for _ in range(200):
        await b.run(2000)
        if drain:
            got += await drain_ready(b, 0)
        if ctl.done:
            break
    assert ctl.done
    await b.write(A_CTRL, 0)
    b.gpio_devs.remove(ctl)
    b.monitors.remove(tr)
    return ctl, got, tr.samples


async def i2c_target(b, khz):
    ctl, got, s = await i2c_target_run(b, khz)
    aw, ar = 0x100 | ADDR << 1, 0x100 | ADDR << 1 | 1
    assert got == [aw, 0x10, 0x00, 0xFF, 0x55, aw, 0x10, ar, ar], [hex(g) for g in got]
    res = ctl.results
    assert res[0]["acks"] == [True] * 5, res[0]
    assert res[1]["acks"] == [True, True, True] and res[1]["read"] == [0xDE, 0xAD, 0xBE], res[1]
    assert res[2]["acks"] == [False], res[2]
    assert res[3]["acks"] == [True] and res[3]["read"] == [0xFF, 0xFF], res[3]
    r = sigrok.decode("i2c", s, {"scl": SCL, "sda": SDA}, 50e6)
    assert not sigrok.texts(r, "warning"), sigrok.texts(r, "warning")
    kinds = [d[0] for ss, es, name, kind, d in r if kind == "ann" and d[0] != "bit"]
    assert kinds.count("start") == 4 and kinds.count("repeat-start") == 1 \
        and kinds.count("stop") == 4, kinds
    assert anns(r, "address-write") == [ADDR, ADDR, 0x50], anns(r, "address-write")
    assert anns(r, "address-read") == [ADDR, ADDR], anns(r, "address-read")
    assert anns(r, "data-write") == [0x10, 0x00, 0xFF, 0x55, 0x10], anns(r, "data-write")
    assert anns(r, "data-read") == [0xDE, 0xAD, 0xBE, 0xFF, 0xFF], anns(r, "data-read")
    assert kinds.count("nack") == 3, kinds     # 0x50's address; the last byte of each read
    return r


async def i2c_target_100k(b):
    """The chip as an I2C target at 100 kHz: address match, ACK, writes to
    the host, reads from the TX FIFO (0xFF once it is empty), another
    address ignored; the controller model and sigrok's decoder agree."""
    await i2c_target(b, 100)


async def i2c_target_400k(b):
    """As i2c_target_100k at 400 kHz (Fast-mode)."""
    await i2c_target(b, 400)


async def i2c_target_host(b):
    """What the host reads: the address word (0x100 + address byte) at each
    match, then each written byte; and a full RX FIFO NACKs the next byte."""
    txns = [dict(addr=ADDR, write=[0x01, 0x02]), dict(addr=ADDR, write=[0x03, 0x04, 0x05])]
    ctl, _, _ = await i2c_target_run(b, 400, txns, (), drain=False)
    assert ctl.results[0]["acks"] == [True, True, True]
    # The second address word is the 4th: the FIFO is full and 0x03 is NACKed
    assert ctl.results[1]["acks"] == [True, False], ctl.results[1]
    got = await b.drain(0, 4)
    assert got == [0x100 | ADDR << 1, 0x01, 0x02, 0x100 | ADDR << 1], [hex(g) for g in got]


BRIEF_SCENARIOS = [spi_master_mode1, spi_master_mode2, spi_master_mode3, spi_master_mode_limit,
                   spi_device_modes, i2c_target_100k, i2c_target_400k, i2c_target_host]
