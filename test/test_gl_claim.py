# SPDX-License-Identifier: Apache-2.0
"""Does the data move a pin edge? Edge times across data on the timed netlist.

    cd test && make FST=-none COCOTB_TEST_MODULES=test_gl_claim COCOTB_TEST_FILTER='test_glc_uart_tx$'   # RTL first
    cd test && make -f sdf.mk WIRES=yes COCOTB_TEST_MODULES=test_gl_claim COCOTB_TEST_FILTER=... NETLIST=... SDF=...
    python3 test/gl_claim.py OUT            # the checks and the table (C1, C1b, off-grid, C2)

The claim: for a program the timing tool does not flag, data cannot move a
pin change to another clock tick. Each job here runs one such program (or
the positive control, docs/site/scrolly_branchy.pasm, which branches on each
bit) with 8 data patterns of the same length: words all 0x0000, 0xFFFF,
0x5555, 0xAAAA, and 4 seeded random streams. Every pattern gets the same
host sequence on the same clocks (blind SPI writes, no polling): chip reset,
configuration, the pattern's data (packet RAM + TX DMA, FIFO words, input
pin bit streams, host-set registers the program uses as values), start, a
fixed number of clocks. The program itself is loaded once, before the first
pattern (the SRAM keeps it through reset).

Recorded for every pattern, in GLC_OUT/<job>.<level>.json (level = rtl, or
GLC_LEVEL at gate level, e.g. the corner): every change of uo_out[6:0],
uio_out and uio_oe with its time in ps after the rising edge that releases
reset (MISO, uo_out[7], is the host's read line: not recorded). On the RTL
also, every clock, the pin write strobes of pe_core (engine out/oe masks and
host pin writes): the instants at which the pins may change.

The checks are in test/gl_claim.py; this module only records.
"""

import json
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from cocotb.utils import get_sim_time

try:
    from cocotb.triggers import ValueChange
except ImportError:          # cocotb < 2
    from cocotb.triggers import Edge as ValueChange

from pemu.asm import assemble_file
from pemu.host import EngineConfig, config_writes, load_writes
from pemu.model import A_PIN_OE, A_PIN_SET, DMA_FOREVER
from pemu.scenarios import program
from rtl_bench import RtlBench, fill_srams

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PATTERNS = ["w0000", "wFFFF", "w5555", "wAAAA", "rand1", "rand2", "rand3", "rand4"]


class Pattern:
    def __init__(self, name):
        self.name = name

    def words(self, n, salt="w"):
        if self.name.startswith("w"):
            return [int(self.name[1:], 16)] * n
        rng = random.Random(f"gl-claim:{self.name}:{salt}")
        return [rng.randrange(1 << 16) for _ in range(n)]

    def val(self, i):
        return self.words(i + 1, "reg")[i]

    def bits(self, n):
        out = []
        for w in self.words((n + 15) // 16, "bits"):
            out += [(w >> (15 - k)) & 1 for k in range(16)]
        return out[:n]


class Bits:
    """A ui_in device: one bit of a fixed stream per clock."""

    def __init__(self, bits):
        self.bits, self.k = bits, 0

    def step(self, wires):
        v = self.bits[self.k % len(self.bits)]
        self.k += 1
        return v


class Toggle:
    """A ui_in device: a level that flips at seeded clocks 4-40 apart (the
    environment: the same stream in every pattern)."""

    def __init__(self, seed):
        self.rng, self.v, self.left = random.Random(seed), 1, 20

    def step(self, wires):
        self.left -= 1
        if self.left <= 0:
            self.v ^= 1
            self.left = self.rng.randint(4, 40)
        return self.v


def prog(name):
    if name == "uart_tx_branchy":
        return assemble_file(os.path.join(ROOT, "docs", "site", "scrolly_branchy.pasm"))
    return program(name)


async def cfg(b, e, name, **kw):
    await b.apply(config_writes(e, prog(name), 0, EngineConfig(**kw)))


async def tx_ram(b, e, addr, words):
    """Words into the packet RAM, then engine e's TX DMA over them (a
    one-shot count, or a ring when count is DMA_FOREVER)."""
    await b.ram_write(addr, words)
    await b.dma_wide(e, addr, len(words))


# ----- the jobs: (engines and programs to load, per-pattern setup, clocks to run) -----

UART = dict(out_base=8, set_base=8, set_count=1, out_right=True)


def uart_like(name, n, run, **kw):
    async def setup(b, p):
        await cfg(b, 0, name, **UART, **kw)
        await b.write(A_PIN_SET, 1 << 8)                # TX idles high
        await tx_ram(b, 0, 0, p.words(n))
        return 1
    return {"load": [(0, name)], "setup": setup, "run": run}


async def s_dshot(b, p):
    await cfg(b, 0, "dshot", out_base=8, set_base=8, set_count=1, y=1)
    await tx_ram(b, 0, 0, p.words(2))
    return 1


async def s_ws2812(b, p):
    await cfg(b, 0, "ws2812", out_base=8, autopull=True, pull_thresh=8)
    await tx_ram(b, 0, 0, p.words(10))
    return 1


async def s_i2s(b, p):
    await cfg(b, 0, "i2s", out_base=8, set_base=8, set_count=1, side_base=9, autopull=True)
    await tx_ram(b, 0, 0, p.words(24))
    return 1


async def s_sd_cmd(b, p):
    await cfg(b, 0, "sd_cmd", out_base=8, set_base=8, set_count=1, side_base=9,
              crc_out=True, crc_poly=0x1200)
    await tx_ram(b, 0, 0, p.words(10))
    return 1


async def s_spi_fast(b, p):
    b.ui(Bits(p.bits(4096)), 2)                          # MISO: pin 10 = ui_in[2]
    await cfg(b, 0, "spi_fast", out_base=8, in_base=10, side_base=9, autopull=True)
    await tx_ram(b, 0, 0, p.words(32))
    return 1


async def s_spi_master(b, p):
    b.ui(Bits(p.bits(4096)), 2)
    await cfg(b, 0, "spi_master", out_base=8, in_base=10, side_base=9, autopull=True,
              autopush=True, pull_thresh=8, push_thresh=8)
    await tx_ram(b, 0, 0, p.words(16))
    return 1


async def s_pdm_mic(b, p):
    b.ui(Bits(p.bits(4096)), 1)                          # DATA: pin 9 = ui_in[1]
    await cfg(b, 0, "pdm_mic", side_base=8, in_base=9, autopush=True)
    await b.dma_wide(0, 512, DMA_FOREVER, rx=True)       # RX words to the RAM, never full
    return 1


async def s_prbs_tx(b, p):
    seed = (p.val(0) & 0x7F) or 1
    await cfg(b, 0, "prbs_tx", out_base=8, crc_in=True, crc_poly=0x0600, crc_init=seed << 9)
    return 1


async def s_dac(b, p):
    await cfg(b, 0, "dac", out_base=8, autopull=True)
    await tx_ram(b, 0, 0, p.words(40))
    return 1


async def s_reflex(b, p):
    b.ui(Toggle(11), 3)                                  # IN: pin 11 = ui_in[3], environment
    await cfg(b, 0, "reflex", set_base=8, set_count=1, in_base=11, x=p.val(0), y=p.val(1))
    for w in p.words(4):                                 # unused TX words: data the program ignores
        await b.push(0, w)
    return 1


def sync_cfg(p, clkdiv):
    return dict(clkdiv=clkdiv, out_base=0, out_count=8, set_base=3, set_count=5, autopull=True,
                x=14, crc_init=478, y=p.val(0) & 0xFF)


async def vga_sync_on0(b, p, clkdiv):
    await b.write(A_PIN_OE, 0xFF)                        # the 8 VGA wires on uio
    await cfg(b, 0, "vga_sync", **sync_cfg(p, clkdiv))
    await b.ram_write(0, p.words(64, "table"))
    await b.dma_wide(0, 0, DMA_FOREVER)                  # the line table ring (rest of the RAM: zeros/old data)


async def s_vga_sync(b, p):
    await vga_sync_on0(b, p, 0)
    await b.flag_set(1 << 1)
    return 1


async def s_vga_pixels(b, p):
    await vga_sync_on0(b, p, 7)                          # 8:1, the shipped CLKDIV 15 : 1 ratio
    await cfg(b, 1, "vga_pixels", out_base=8, set_base=8, set_count=1, pull_thresh=15)
    await b.ram_write(512, p.words(16, "picture"))
    await b.dma_wide(1, 512, DMA_FOREVER)
    await b.flag_set(1 << 1)                             # ROW: load the first row
    return 3


async def s_vga_plasma(b, p):
    await vga_sync_on0(b, p, 15)                         # the shipped CLKDIV 15 : 0
    await cfg(b, 1, "vga_plasma", out_base=8, set_base=8, out_count=3, set_count=3,
              x=p.val(1), y=0, crc_init=p.val(2))
    await b.flag_set(1 << 1)
    return 3


JOBS = {
    "dac": {"load": [(0, "dac")], "setup": s_dac, "run": 700},
    "dshot": {"load": [(0, "dshot")], "setup": s_dshot, "run": 3000},
    "i2s": {"load": [(0, "i2s")], "setup": s_i2s, "run": 900},
    "irda_tx": uart_like("irda_tx", 6, 1100, y=0),
    "irda_tx_min": uart_like("irda_tx_min", 6, 1100, pull_thresh=9),
    "pdm_mic": {"load": [(0, "pdm_mic")], "setup": s_pdm_mic, "run": 1200},
    "prbs_tx": {"load": [(0, "prbs_tx")], "setup": s_prbs_tx, "run": 900},
    "reflex": {"load": [(0, "reflex")], "setup": s_reflex, "run": 1000},
    "sd_cmd": {"load": [(0, "sd_cmd")], "setup": s_sd_cmd, "run": 600},
    "spi_fast": {"load": [(0, "spi_fast")], "setup": s_spi_fast, "run": 1100},
    "spi_master": {"load": [(0, "spi_master")], "setup": s_spi_master, "run": 600},
    "uart_tx": uart_like("uart_tx", 8, 800, x=7),
    "uart_tx_min": uart_like("uart_tx_min", 8, 800, pull_thresh=8),
    "vga_pixels": {"load": [(0, "vga_sync"), (1, "vga_pixels")], "setup": s_vga_pixels, "run": 6000},
    "vga_plasma": {"load": [(0, "vga_sync"), (1, "vga_plasma")], "setup": s_vga_plasma, "run": 4000},
    "vga_sync": {"load": [(0, "vga_sync")], "setup": s_vga_sync, "run": 3000},
    "ws2812": {"load": [(0, "ws2812")], "setup": s_ws2812, "run": 1000},
    # the positive control: NOT a qualifying program (the timing tool flags it)
    "uart_tx_branchy": uart_like("uart_tx_branchy", 8, 900, x=7),
}
CONTROL = "uart_tx_branchy"


# ----- recording -----

class Recorder:
    """Every change of the pins (MISO left out), with its sim time in ps."""

    def __init__(self, dut):
        self.log = []
        for name in ("uo_out", "uio_out", "uio_oe"):
            cocotb.start_soon(self._watch(getattr(dut, name), name))

    async def _watch(self, sig, name):
        prev = None
        while True:
            await ValueChange(sig)
            v = str(sig.value)
            if name == "uo_out":
                v = v[1:]                      # drop bit 7 (MISO): uo_out[6:0]
            if v != prev:
                self.log.append((round(get_sim_time("ps")), name, v))
                prev = v


class Strobes:
    """RTL only: every clock, the pins pe_core writes at the next rising edge
    (engine out and oe masks, host PIN_OUT/SET/CLR and PIN_OE writes)."""

    def __init__(self, dut):
        c = dut.user_project.u_core
        self.om = [c.om0, c.om1, c.om2]
        self.em = [c.em0, c.em1, c.em2]
        self.host_keep, self.w_pin_oe = c.host_keep, c.w_pin_oe
        self.dut, self.log = dut, []
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await FallingEdge(self.dut.clk)
            await Timer(1, "ps")               # as LockstepBench: let the falling edge settle
            vals = [s.value for s in self.om + self.em + [self.host_keep, self.w_pin_oe]]
            if not all(v.is_resolvable for v in vals):
                continue                       # before the first reset (X)
            vals = [int(v) for v in vals]
            om = vals[0] | vals[1] | vals[2] | (~vals[6] & 0xFFFF)
            em = vals[3] | vals[4] | vals[5] | (0xFFFF if vals[7] else 0)
            if om or em:
                self.log.append((round(get_sim_time("ps")), om, em))


class ClaimBench(RtlBench):
    """RtlBench without its own clock: the job resets the chip for every
    pattern on the one free-running clock."""

    async def reset(self):
        d = self.dut
        d.ena.value = 1
        d.ui_in.value = self.spi_bits
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        self.t0 = round(get_sim_time("ps"))    # a rising edge
        self.task = cocotb.start_soon(self._pins())


async def run_job(dut, name):
    job = JOBS[name]
    gates = os.environ.get("GATES") == "yes"
    level = os.environ.get("GLC_LEVEL") or ("gl" if gates else "rtl")
    outdir = os.environ.get("GLC_OUT") or os.path.join(HERE, "gl_claim_out")
    os.makedirs(outdir, exist_ok=True)
    patterns = (os.environ.get("GLC_PATTERNS") or ",".join(PATTERNS)).split(",")

    period = float(os.environ.get("PEMU_CLK_NS", "20"))
    ps = round(period * 1000)
    cocotb.start_soon(Clock(dut.clk, ps, unit="ps", period_high=ps // 2).start())
    rec = Recorder(dut)
    strobes = None if gates else Strobes(dut)

    fill_srams(dut)                            # power-up: every SRAM word 0 (PEMU_MEMINIT default)
    b = ClaimBench(dut)
    await b.reset()
    for e, pname in job["load"]:
        await b.apply(load_writes(e, prog(pname), 0))
    await b.run(4)
    b.task.cancel()

    runs = []
    for pat in patterns:
        p = Pattern(pat)
        b = ClaimBench(dut)
        await b.reset()
        t0 = b.t0
        init = {"uo_out": str(dut.uo_out.value)[1:], "uio_out": str(dut.uio_out.value),
                "uio_oe": str(dut.uio_oe.value)}
        mask = await job["setup"](b, p)
        await b.start(mask)
        t_start = round(get_sim_time("ps"))
        await b.run(job["run"])
        t_end = round(get_sim_time("ps"))
        b.task.cancel()
        edges = [(t - t0, n, v) for t, n, v in rec.log if t0 < t <= t_end]
        run = {"pattern": pat, "t0": t0, "start_rel": t_start - t0, "end_rel": t_end - t0,
               "init": init, "edges": edges}
        if strobes is not None:
            run["strobes"] = [(t - t0, om, em) for t, om, em in strobes.log if t0 < t <= t_end]
        runs.append(run)
        dut._log.info("glclaim %s %s %s: %d pin changes", name, level, pat, len(edges))

    out = {"job": name, "level": level, "control": name == CONTROL, "clk_ps": ps,
           "high_ps": ps // 2, "sdf": os.path.basename(os.environ.get("GLC_SDF", "")) or None,
           "runs": runs}
    with open(os.path.join(outdir, f"{name}.{level}.json"), "w") as f:
        json.dump(out, f)


def _job_test(name):
    async def run(dut):
        await run_job(dut, name)

    run.__name__ = run.__qualname__ = f"test_glc_{name}"
    return cocotb.test()(run)


for _j in JOBS:
    globals()[f"test_glc_{_j}"] = _job_test(_j)
