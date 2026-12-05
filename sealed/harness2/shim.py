"""The sealed-test bench, round 2 (v5): one small, stable interface
(kit2/API.md) over the Python model, the RTL under cocotb, and (later) the
FPGA. A superset of round 1/1b's harness/shim.py: every round-1/1b test runs
on it unchanged (same calls, same timeline, same aligned-access rules).

v5 additions (kit2/API.md section 4b): load() reaches engine 2 and
instruction-memory pages beyond 0 (IMEM_PAGE), start()/stop() handle engine
2 (CTRL2), and features()/require() read FEATURES (0x7D) so that a test of a
feature the chip does not have is reported as SKIP, not FAIL.

Outside tests are written against kit2/API.md only (round 1/1b: kit/, kit1b/). This file is NOT part of
the kit: it is the adapter that runs those tests on our benches. It changes
nothing in the chip, the model or the shared test infrastructure; it
subclasses ModelBench (sw/pemu/bench.py) and RtlBench (test/rtl_bench.py)
only to give both backends the identical per-clock pin timeline that
API.md specifies (sample pins, call the test's callbacks, apply the drive
for the next rising edge).
"""

from pemu.asm import assemble as _assemble
from pemu.periph import resolve

A_CTRL, A_IMEM_SEL, A_IMEM_PAGE = 0x60, 0x70, 0x71
A_BANK, A_CTRL2, A_FEATURES = 0x78, 0x79, 0x7D
STREAM_PORTS = {0x4F, 0x5F, 0x69}   # engine FIFO ports and RAM_DATA (isa.md 4)
SPI_PINS = 0x7000                   # pins 12-14 = ui_in[4..6] carry host SPI
DEFAULT_BUDGET = 200_000            # clocks per test (4 ms of chip time)

# Aligned host access (kit1b/API.md section 4a, unchanged in kit2). All three are API constants,
# identical on every backend that supports aligned access:
ALIGN_LEAD = 400     # write_at/read_at(t): t must be >= bench.now + ALIGN_LEAD
READ_COMMIT = 124    # a read loaded at edge t commits (pops / advances) at t + 124
READ_RELOAD = 128    # ... and the SPI slave loads again (data discarded) at t + 128
# _RTL_OFFSETS: on the RTL (SPI at clk/8), the clocks from the start of the
# SPI transaction (CS_N driven low) to the clock in which the first bus strobe
# is high (it acts at the rising edge that ends that clock): bus_we for a
# 3-byte write, bus_re for a 3-byte read (then bus_rc 124 clocks later, and
# bus_re again 128 clocks later on the trailing SCK fall, whose data is
# discarded). Measured with RtlBench.transfer, and re-checked on every aligned
# access by probing pe_spi's strobes: a mismatch raises a harness error.
# v5: pe_spi also strobes bus_pre (the packet RAM pre-read) in the clock
# before every bus_re; it is part of the probed sequence of a read.
_RTL_OFFSETS = {"we": 195, "re": 70}


class Unsupported(Exception):
    """The backend cannot do this (for example raw SPI on the model), or the
    chip lacks a feature the test requires (bench.require). Reported as SKIP."""


# FEATURES (0x7D) fields, kit2/API.md 4b and spec/v5.md
FEATURE_BITS = {"crc32": 0, "mac": 1, "line": 2}


def decode_features(word):
    return {"crc32": bool(word & 1), "mac": bool(word >> 1 & 1), "line": bool(word >> 2 & 1),
            "engines": (word >> 3) & 7, "ram_words": 1024 << ((word >> 6) & 3), "raw": word & 0xFFFF}


class BudgetExceeded(Exception):
    """The test ran more clocks than its budget."""


def _split_ext(ext):
    """API.md drive word -> (dev_low for pins 0-7, ui_in value)."""
    return (~ext) & 0xFF, (ext >> 8) & 0xFF


class Recorder:
    def __init__(self, half):
        self.half = half
        self.samples = []
        self.active = True

    def stop(self):
        self.active = False
        return self

    def edges(self, pin):
        """[(t, level)] for every clock where `pin` differs from the previous
        sample (half=True: from the previous half-clock sample; the edge is
        reported with t + 0.5 when it appears in the second half)."""
        out, prev = [], None
        for s in self.samples:
            halves = ((s[0], s[1]), (s[0] + 0.5, s[2])) if self.half else ((s[0], s[1]),)
            for t, v in halves:
                lv = (v >> pin) & 1
                if prev is not None and lv != prev:
                    out.append((t, lv))
                prev = lv
        return out


class _Handle:
    def __init__(self, lst, item):
        self._lst, self._item = lst, item

    def remove(self):
        if self._item in self._lst:
            self._lst.remove(self._item)


class SealedBench:
    """What a sealed test receives as `bench`. See kit2/API.md."""

    def __init__(self, backend, budget=DEFAULT_BUDGET):
        self._b = backend
        backend.sealed = self
        self._callbacks = []
        self._recorders = []
        self._static = 0xFFFF
        self._ext = 0xFFFF
        self._now = 0
        self._pins = 0xFFFF
        self.budget = budget

    # ----- called by the backend once per clock -----

    def _step(self, t, first, second):
        self._now = t
        self._pins = second
        if t >= self.budget:
            raise BudgetExceeded(f"test exceeded {self.budget} clocks")
        ext = self._static
        for fn in list(self._callbacks):
            r = fn(t, second)
            if r is not None:
                ext &= int(r) & 0xFFFF
        for rec in self._recorders:
            if rec.active:
                rec.samples.append((t, first, second) if rec.half else (t, second))
        self._ext = ext
        return ext

    def _check(self):
        if self._b.cycles >= self.budget:
            raise BudgetExceeded(f"test exceeded {self.budget} clocks")

    # ----- host registers -----

    async def write(self, addr, value):
        await self._b.write(addr & 0x7F, value & 0xFFFF)
        self._check()

    async def read(self, addr):
        v = await self._b.read(addr & 0x7F)
        self._check()
        return v & 0xFFFF

    async def write_burst(self, addr, values):
        values = [v & 0xFFFF for v in values]
        if hasattr(self._b, "write_burst"):
            await self._b.write_burst(addr & 0x7F, values)
        else:
            a = addr & 0x7F
            for v in values:
                await self._b.write(a, v)
                if a not in STREAM_PORTS:
                    a = (a + 1) & 0x7F
        self._check()

    async def read_burst(self, addr, n):
        if hasattr(self._b, "read_burst"):
            out = await self._b.read_burst(addr & 0x7F, n)
        else:
            out, a = [], addr & 0x7F
            for _ in range(n):
                out.append(await self._b.read(a))
                if a not in STREAM_PORTS:
                    a = (a + 1) & 0x7F
        self._check()
        return [v & 0xFFFF for v in out]

    # ----- aligned host access (kit1b/API.md 4a) -----

    def _aligned_check(self, t):
        if not hasattr(self._b, "write_at"):
            raise Unsupported("aligned host access is not available on this backend")
        t = int(t)
        if t < self._b.cycles + ALIGN_LEAD:
            raise ValueError(f"aligned access at clock {t} requested at bench.now = "
                             f"{self._b.cycles}: needs t >= now + {ALIGN_LEAD}")
        if t + READ_COMMIT + 50 > self.budget:
            raise BudgetExceeded(f"aligned access at clock {t} would exceed the "
                                 f"{self.budget}-clock budget")
        return t

    async def write_at(self, t, addr, value):
        t = self._aligned_check(t)
        await self._b.write_at(t, addr & 0x7F, value & 0xFFFF)
        self._check()

    async def read_at(self, t, addr):
        t = self._aligned_check(t)
        v = await self._b.read_at(t, addr & 0x7F)
        self._check()
        return v & 0xFFFF

    async def spi(self, tx, bits=None):
        if not hasattr(self._b, "raw_spi"):
            raise Unsupported("raw SPI transactions are not available on this backend")
        rx = await self._b.raw_spi(bytes(tx), bits)
        self._check()
        return rx

    # ----- programs and control -----

    def assemble(self, source):
        return _assemble(source)

    async def load(self, engine, words, origin=0):
        """kit2/API.md 4b: IMEM_SEL, then IMEM_PAGE before the first word and
        whenever the page changes, then one IMEM write per word."""
        words = list(words.code if hasattr(words, "code") else words)
        sel = {0: 1, 1: 2, 2: 4, "both": 3, "all": 7}
        if engine not in sel:
            raise ValueError("engine must be 0, 1, 2, 'both' or 'all'")
        origin = int(origin)
        if not 0 <= origin or origin + len(words) > 512:
            raise ValueError("origin + len(words) must be within 0..512")
        await self.write(A_IMEM_SEL, sel[engine])
        page = None
        for i, w in enumerate(words):
            a = origin + i
            if a >> 6 != page:
                page = a >> 6
                await self.write(A_IMEM_PAGE, page)
            await self.write(a & 0x3F, w)

    async def start(self, mask, loopback=False):
        """Engines 0/1: one CTRL write (EN + RESTART for each engine in mask,
        RESTART2 if engine 2 is in mask). Engine 2 (mask bit 2): then one
        CTRL2 write, EN2 + RESTART2."""
        m = mask & 3
        await self.write(A_CTRL, m | int(bool(loopback)) << 2 | m << 4 | ((mask >> 2) & 1) << 10)
        if mask & 4:
            await self.write(A_CTRL2, 1 | 1 << 4)

    async def stop(self, loopback=False):
        """CTRL (EN0/EN1 off), then CTRL2 = 0 (EN2 off)."""
        await self.write(A_CTRL, int(bool(loopback)) << 2)
        await self.write(A_CTRL2, 0)

    async def features(self):
        """One read of FEATURES (0x7D), decoded."""
        return decode_features(await self.read(A_FEATURES))

    async def require(self, *names):
        """One read of FEATURES; raise Unsupported (SKIP) unless every named
        feature is present: 'crc32', 'mac', 'line', 'engine2' (3+ engines),
        'ram2048'."""
        f = await self.features()
        missing = []
        for n in names:
            ok = {"crc32": f["crc32"], "mac": f["mac"], "line": f["line"],
                  "engine2": f["engines"] >= 3, "ram2048": f["ram_words"] >= 2048}.get(n)
            if ok is None:
                raise ValueError(f"unknown feature {n!r}")
            if not ok:
                missing.append(n)
        if missing:
            raise Unsupported(f"chip lacks {', '.join(missing)} (FEATURES = {f['raw']:#06x})")
        return f

    # ----- time and pins -----

    @property
    def now(self):
        return self._b.cycles

    @property
    def pins(self):
        return self._pins

    async def clocks(self, n):
        if self._b.cycles + n > self.budget:
            raise BudgetExceeded(f"clocks({n}) would exceed the {self.budget}-clock budget")
        if n > 0:
            await self._b.run(n)
        self._check()

    async def wait_until(self, cond, limit=100_000):
        for _ in range(limit):
            if cond():
                return
            await self._b.run(1)
            self._check()
        raise TimeoutError(f"condition not met within {limit} clocks")

    def set_inputs(self, ext):
        self._static = int(ext) & 0xFFFF

    def on_clock(self, fn):
        self._callbacks.append(fn)
        return _Handle(self._callbacks, fn)

    def record(self, half=False):
        rec = Recorder(half)
        self._recorders.append(rec)
        return rec


# ---------------------------------------------------------------- model

def model_bench(strap=0, budget=DEFAULT_BUDGET):
    from pemu.bench import ModelBench
    from pemu.model import Core

    class _ModelBackend(ModelBench):
        def _cycle(self, we=False, re=False, addr=0, wdata=0, rc=False, pre=False):
            c = self.core
            low, ui = _split_ext(self.sealed._ext)
            second, _, _ = resolve(c.pin_out, c.pin_oe, low, ui)
            first, _, _ = resolve(c.pad_early(), c.pin_oe, low, ui)
            ext = self.sealed._step(self.cycles, first, second)
            low, ui = _split_ext(ext)
            _, uio, ui = resolve(c.pin_out, c.pin_oe, low, ui)
            ui = (ui & 0x8F) | 0x10   # host SPI idle: CS_N=1, SCK=0, MOSI=0
            rdata = c.clock(ui, uio, we=we, re=re, addr=addr, wdata=wdata, rc=rc, pre=pre)
            self.cycles += 1
            return rdata

        # On the model a host access is one or two clocks; over SPI it is
        # hundreds. API.md promises only that an access's effects (including
        # CTRL pulses, "acting on the clock after the write") are complete
        # before the next access, so pad the model's accesses with idle clocks.
        async def write(self, addr, value):
            await super().write(addr, value)
            self._cycle()
            self._cycle()

        async def read(self, addr, pop=True):
            v = await super().read(addr, pop)
            self._cycle()
            return v

        # Aligned access. A bus cycle issued while self.cycles == k acts at
        # rising edge k + 1 (the pins of clock k are sampled before it), so a
        # write or read load "at edge t" is issued at k = t - 1, and the read
        # commit READ_COMMIT clocks after the load, as the SPI slave does it.
        def _idle_until(self, k):
            while self.cycles < k:
                self._cycle()

        async def write_at(self, t, addr, value):
            self._idle_until(t - 1)
            self._cycle(we=True, addr=addr, wdata=value)
            self._cycle()
            self._cycle()

        # v5: the SPI slave pre-reads (bus_pre) in the clock before each
        # load, so the packet RAM can return the word: k = t - 2 for the
        # load at edge t, and again before the trailing load.
        async def read_at(self, t, addr):
            self._idle_until(t - 2)
            self._cycle(pre=True, addr=addr)
            v = self._cycle(re=True, addr=addr)
            self._idle_until(t - 1 + READ_COMMIT)
            self._cycle(rc=True, addr=addr)
            self._idle_until(t - 2 + READ_RELOAD)
            self._cycle(pre=True, addr=addr)
            self._cycle(re=True, addr=addr)   # the SPI slave's trailing load
            self._cycle()
            return v

    backend = _ModelBackend(Core(strap=strap))
    return SealedBench(backend, budget)


# ---------------------------------------------------------------- RTL (cocotb)

async def rtl_bench(dut, strap=0, budget=DEFAULT_BUDGET):
    from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
    from rtl_bench import CS_BIT, HOST_MASK, MOSI_BIT, SCK_BIT, RtlBench

    class _RtlBackend(RtlBench):
        async def _pins(self):
            """Per clock: sample pads 5 ns into each half, call the test's
            callbacks, then drive the inputs (sampled at the next rising
            edge). Same timeline as the model backend above."""
            d = self.dut
            while True:
                await RisingEdge(d.clk)
                await Timer(5, unit="ns")
                o1 = self.outputs()
                await FallingEdge(d.clk)
                await Timer(5, unit="ns")
                o2 = self.outputs()
                low, ui = _split_ext(self.sealed._ext)
                first, _, _ = resolve(o1[0], o1[1], low, ui)
                second, _, _ = resolve(o2[0], o2[1], low, ui)
                try:
                    ext = self.sealed._step(self.cycles, first, second)
                except BudgetExceeded:
                    self.cycles += 1
                    continue          # SealedBench._check raises it in the test
                low, ui = _split_ext(ext)
                _, uio, ui = resolve(o2[0], o2[1], low, ui)
                d.uio_in.value = uio
                d.ui_in.value = (ui & ~HOST_MASK) | self.spi_bits
                if self.probe is not None:
                    spi = d.user_project.u_spi
                    for name in ("bus_we", "bus_pre", "bus_re", "bus_rc"):
                        if int(getattr(spi, name).value):
                            self.probe.append((name, self.cycles))
                self.cycles += 1

        async def _half_clock(self):
            return

        probe = None

        async def _aligned(self, t, offset, tx):
            """Start the SPI transaction so that its first bus strobe is high
            during clock t - 1 (it acts at rising edge t). The pin loop
            counts clock c at the falling edge of c + 5 ns, so after a
            falling edge self.cycles is the index of the current clock."""
            start = t - 1 - offset
            await FallingEdge(self.dut.clk)
            if self.cycles > start:
                raise RuntimeError(f"harness: aligned access to clock {t} started too late")
            while self.cycles < start:
                await FallingEdge(self.dut.clk)
            self.probe = []
            try:
                rx = await self.transfer(tx)
            finally:
                probe, self.probe = self.probe, None
            return rx, probe

        async def write_at(self, t, addr, value):
            _, probe = await self._aligned(t, _RTL_OFFSETS["we"],
                                           [addr & 0x7F, (value >> 8) & 0xFF, value & 0xFF])
            if probe != [("bus_we", t - 1)]:
                raise RuntimeError(f"harness: aligned write to clock {t} strobed at {probe}")

        async def read_at(self, t, addr):
            rx, probe = await self._aligned(t, _RTL_OFFSETS["re"], [0x80 | (addr & 0x7F), 0, 0])
            want = [("bus_pre", t - 2), ("bus_re", t - 1), ("bus_rc", t - 1 + READ_COMMIT),
                    ("bus_pre", t - 2 + READ_RELOAD), ("bus_re", t - 1 + READ_RELOAD)]
            if probe != want:
                raise RuntimeError(f"harness: aligned read at clock {t} strobed at {probe}, "
                                   f"expected {want}")
            return rx[1] << 8 | rx[2]

        async def raw_spi(self, tx, bits=None):
            """One SPI transaction, optionally cut short after `bits` bits."""
            total = 8 * len(tx) if bits is None else min(bits, 8 * len(tx))
            rx = bytearray(len(tx))
            self._set(CS_BIT, 0)
            await self._wait(self.half)
            for k in range(total):
                byte, i = divmod(k, 8)
                self._set(MOSI_BIT, (tx[byte] >> (7 - i)) & 1)
                self._set(SCK_BIT, 0)
                await self._wait(self.half)
                self._set(SCK_BIT, 1)
                await self._wait(1)
                rx[byte] |= self.outputs()[2] << (7 - i)
                await self._wait(self.half - 1)
            self._set(SCK_BIT, 0)
            await self._wait(self.half)
            self._set(CS_BIT, 1)
            await self._wait(self.half)
            return bytes(rx)

    backend = _RtlBackend(dut)
    bench = SealedBench(backend, budget)
    await backend.start_clock(strap=strap)
    # start_clock counts nothing before the pin loop starts; t = 0 is the
    # first clock the test can see.
    await ClockCycles(dut.clk, 2)
    return bench
