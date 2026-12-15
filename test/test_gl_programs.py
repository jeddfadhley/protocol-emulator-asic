# SPDX-License-Identifier: Apache-2.0
"""Shipped firmware on the signed-off netlist, compared with the model.

    cd test && make COCOTB_TEST_MODULES=test_gl_programs COCOTB_TEST_FILTER=test_glp_<job>   # RTL first
    cd test && make -f sdf.mk COCOTB_TEST_MODULES=test_gl_programs COCOTB_TEST_FILTER=... NETLIST=...  # gates
    python3 test/gl_programs.py ...       # the driver: plan, decode, table

A job (test/gl_programs.py, jobs()) is one protocol scenario from
sw/pemu/scenarios.py, or the exact scenario call of one sigrok decoder check
in sw/pemu/independent.py (some run a scenario with other arguments, or keep
the chip running for `after` clocks). It runs unchanged on the full chip
(tb.v): every host access goes over the SPI port, bit by bit.

  RTL (GATES unset): the Python model (sw/pemu/model.py) is clocked
    alongside the RTL, fed every clock with the same input pins and the host
    bus operation the RTL's SPI slave hands its core (read from the RTL), as
    in test_stranger_rtl.py. Every clock the RTL's output pins and enables
    (uo_out[6:0], uio_out, uio_oe) must equal the model's, and every host
    read's data must equal the model's. The bus operations are written to
    GLP_OUT/<job>.bus.json.gz (one entry per clock at which they change).
  Gate level (GATES=yes): the netlist has no bus nets to read, so the model
    is fed the RTL run's recorded bus operations, clock by clock, and the
    gate-level chip's own input pins. Every clock the netlist's output pins
    and enables must equal the model's (for pins written late, the value of
    the clock's first half: the falling edge is sampled before they switch).
    If the netlist's SPI slave handed
    an operation to its core on a different clock, the model would act on a
    different clock from the chip and the pins would differ. The gate-level
    trace is also compared clock for clock with the RTL trace.

Both write the pin trace (sigrok.Trace: wires and ui_in, every clock) to
GLP_OUT/<job>.<rtl|gl>.trace.gz for the decoders, and a result to
GLP_OUT/<job>.<rtl|gl>.json with the clocks and pin edges compared and the
first mismatch. MISO (uo_out[7]) is the host's read line: it is not in the
compared pins; the reads are checked by the RTL lockstep and by each
scenario's own assertions on the gate level.

GLP_SELFTEST=<clock> flips one model pin at that clock (the run must fail).
"""

import gzip
import json
import os
import sys
import time

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer

from pemu import sigrok
from pemu.model import Core
from pemu.periph import resolve
import gl_programs
from rtl_bench import HOST_MASK, RtlBench, fill_srams

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_MASK = 0x7FFF


def write_rle(path, samples):
    """One 'value count' line (hex value) per run of equal samples."""
    with gzip.open(path, "wt") as f:
        prev, n = None, 0
        for v in samples:
            if v == prev:
                n += 1
                continue
            if prev is not None:
                f.write(f"{prev:x} {n}\n")
            prev, n = v, 1
        if prev is not None:
            f.write(f"{prev:x} {n}\n")


def read_rle(path):
    out = []
    with gzip.open(path, "rt") as f:
        for ln in f:
            v, n = ln.split()
            out.extend([int(v, 16)] * int(n))
    return out


class LockstepBench(RtlBench):
    """RtlBench whose every clock also clocks the reference model and
    compares the chip's pins with it. bus=None: read the bus from the RTL
    (and record it); bus=[(clock, op), ...]: replay it (gate level)."""

    def __init__(self, dut, bus=None):
        super().__init__(dut)
        self.model = Core()
        self.replay = bus
        self.record = [] if bus is None else None
        self.mismatch = None       # (clock, text) of the first difference
        self.compared = 0          # clocks compared
        self.edges = 0             # pin/enable transitions on the compared clocks
        self.reads = 0             # host reads compared (RTL)
        self.pins = []             # pin_out | pin_oe << 15, every clock
        self.selftest = int(os.environ.get("GLP_SELFTEST", "-1") or -1)
        if bus is None:
            u = dut.user_project
            self.sig = (u.bus_we, u.bus_re, u.bus_pre, u.bus_rc, u.bus_addr, u.bus_wdata)
            self.rdata = u.bus_rdata
        self._bus_i = 0
        self._op = (0, 0, 0, 0, 0, 0)

    async def start_clock(self, strap=0):
        period = float(os.environ.get("PEMU_CLK_NS", "20"))
        d = self.dut
        ps = round(period * 1000)
        cocotb.start_soon(Clock(d.clk, ps, unit="ps", period_high=ps // 2).start())
        d.ena.value = 1
        d.ui_in.value = self.spi_bits
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        words = fill_srams(d)
        if words is None:
            raise ValueError("the lockstep needs PEMU_MEMINIT zero or random:<seed>")
        self.model.imem = [list(words[f"u_core.u_imem{e}"]) for e in range(len(self.model.imem))]
        self.model.ram = list(words["u_core.u_pram"])
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        d.ui_in.value = self.spi_bits
        cocotb.start_soon(self._pins())
        cocotb.start_soon(self._half_clock())

    def _bus(self):
        if self.replay is None:
            op = tuple(int(s.value) for s in self.sig)
            if op != self._op or not self.record:
                self.record.append((self.cycles, op))
            self._op = op
            return op
        while self._bus_i < len(self.replay) and self.replay[self._bus_i][0] <= self.cycles:
            self._op = tuple(self.replay[self._bus_i][1])
            self._bus_i += 1
        return self._op

    async def _pins(self):
        """RtlBench._pins plus the model: at each falling edge compare the
        chip's pins with the model's (both after the same number of clocks),
        then give the model the inputs and bus operation the next rising
        edge acts on."""
        d = self.dut
        m = self.model
        released = 0
        prev = None
        while True:
            await FallingEdge(d.clk)
            pin_out, pin_oe, _ = self.outputs(miso=False)
            now = (pin_out & PIN_MASK) | (pin_oe & 0xFF) << 15
            self.pins.append(now)
            if prev is not None:
                self.edges += bin(now ^ prev).count("1")
            prev = now
            if self.cycles == self.selftest:
                m.pin_out ^= 1 << 12        # GLP_SELFTEST: the check must catch this
            if self.mismatch is None:
                # The falling edge is sampled as it happens, before pins
                # written late (they change at the falling edge) switch: the
                # model's value for the first half of the clock (pad_early).
                # Only the raw pad data on a release edge may differ.
                want = m.pad_early()
                if ((pin_out ^ want) & PIN_MASK & ~released) or ((pin_oe ^ m.pin_oe) & 0xFF):
                    self.mismatch = (self.cycles,
                                     f"pins: chip out {pin_out:#06x} oe {pin_oe:#04x}, "
                                     f"model out {want & PIN_MASK:#06x} oe {m.pin_oe & 0xFF:#04x}")
            # The SPI slave's SCK samples (pe_spi.v sck_s) are falling-edge
            # flops, and bus_pre/bus_re decode them: read at the falling edge
            # itself, they still show the previous clock's strobe, which the
            # rising edge just gone has already acted on. Let the falling
            # edge settle first, so the bus operation read (and recorded) is
            # the one the next rising edge acts on, and bus_rdata is the
            # word the SPI slave loads at that edge. Pins are sampled above,
            # before the settle (late pins switch at the falling edge).
            await Timer(1, "ps")
            we, re, pre, rc, addr, wdata = self._bus()
            wires, uio, ui = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive,
                                     self.dev_high, self.pulldown)
            self.wires = wires
            low = high = 0
            for dev in self.gpio_devs:
                r = dev.step(wires)
                if isinstance(r, tuple):
                    low, high = low | r[0], high | r[1]
                else:
                    low |= r
            drive = self.ui_drive
            for dev, b in self.ui_devs:
                drive = (drive & ~(1 << b)) | (dev.step(wires) << b)
            for dev in self.monitors:
                if not getattr(dev, "half_clock", False):
                    dev.step(wires)
            ui_val = (ui & ~HOST_MASK) | self.spi_bits
            d.uio_in.value = uio
            d.ui_in.value = ui_val
            if self.mismatch is None:
                previous_oe = m.pin_oe
                got = m.clock(ui_val, uio, we=we, re=re, addr=addr, wdata=wdata, rc=rc, pre=pre)
                released = previous_oe & ~m.pin_oe & 0xFF
                self.compared += 1
                if self.replay is None and re and not (addr == 0x69 and got is None):
                    self.reads += 1
                    rdata = int(self.rdata.value)
                    if got != rdata:
                        self.mismatch = (self.cycles, f"read {addr:#04x}: chip {rdata:#06x}, "
                                                      f"model {got:#06x}")
            self.dev_low, self.dev_high, self.ui_drive = low & 0xFF, high & 0xFF, drive & 0xFF
            self.cycles += 1


_opened = set()


def _audit(event, args):
    """Which program files a job opens (sw/programs/*.pasm)."""
    if event == "open" and isinstance(args[0], str) and args[0].endswith(".pasm"):
        _opened.add(os.path.basename(args[0])[:-5])


sys.addaudithook(_audit)


async def run_job(dut, name):
    outdir = os.environ.get("GLP_OUT") or os.path.join(HERE, "gl_programs_out")
    os.makedirs(outdir, exist_ok=True)
    gates = os.environ.get("GATES") == "yes"
    level = "gl" if gates else "rtl"
    job = gl_programs.jobs()[name]
    _opened.clear()

    bus = None
    if gates:
        with gzip.open(os.path.join(outdir, f"{name}.bus.json.gz"), "rt") as f:
            bus = json.load(f)
    b = LockstepBench(dut, bus)
    tr = b.monitor(sigrok.Trace(b))
    await b.start_clock()
    t0 = time.time()
    crashed = None
    try:
        await job["call"](b)
        if job["after"]:
            await b.run(job["after"])
        await b.run(2)              # the last clock's pins reach the compare
    except Exception as e:          # noqa: BLE001 - recorded as a FAIL
        crashed = repr(e)[:500]
    wall = time.time() - t0

    write_rle(os.path.join(outdir, f"{name}.{level}.trace.gz"), tr.samples)
    write_rle(os.path.join(outdir, f"{name}.{level}.pins.gz"), b.pins)
    vs_rtl = None
    if gates:
        ref = os.path.join(outdir, f"{name}.rtl.pins.gz")
        rt = read_rle(ref)
        n = min(len(rt), len(b.pins))
        diff = next((i for i in range(n) if rt[i] != b.pins[i]), None)
        vs_rtl = {"clocks_compared": n, "rtl_clocks": len(rt), "first_difference": diff,
                  "match": diff is None and len(rt) == len(b.pins)}
    else:
        with gzip.open(os.path.join(outdir, f"{name}.bus.json.gz"), "wt") as f:
            json.dump(b.record, f)
    out = {
        "job": name, "level": level, "programs": sorted(_opened), "check": job["check"],
        "clk_ns": float(os.environ.get("PEMU_CLK_NS", "20")),
        "sdf": os.path.basename(os.environ.get("GLP_SDF", "")) or None,
        "clocks": b.cycles, "clocks_compared": b.compared, "edges_compared": b.edges,
        "reads_compared": None if gates else b.reads,
        "bus_changes": len(bus if gates else b.record),
        "match": b.mismatch is None,
        "first_mismatch": b.mismatch and {"clock": b.mismatch[0], "what": b.mismatch[1]},
        "vs_rtl": vs_rtl, "crashed": crashed, "wall_s": round(wall, 1),
    }
    if hasattr(b, "usb_host"):          # for the USB device decoder check
        out["usb_host_log"] = [list(x) for x in b.usb_host.log]
    with open(os.path.join(outdir, f"{name}.{level}.json"), "w") as f:
        json.dump(out, f, indent=1)
    dut._log.info("glprog %s", json.dumps(out))
    assert crashed is None, f"{name}: scenario raised {crashed}"
    assert b.mismatch is None, f"{name}: {level} differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    assert vs_rtl is None or vs_rtl["match"], f"{name}: gate level differs from the RTL: {vs_rtl}"


def _job_test(name):
    async def run(dut):
        await run_job(dut, name)

    run.__name__ = run.__qualname__ = f"test_glp_{name}"
    return cocotb.test()(run)


for _j in gl_programs.jobs():
    globals()[f"test_glp_{_j}"] = _job_test(_j)
