# SPDX-License-Identifier: Apache-2.0
"""cocotb bench for the full chip: host access over SPI, devices on the pins.

Implements the same bench API as sw/pemu/bench.py (ModelBench), so the
protocol scenarios in sw/pemu/scenarios.py run unchanged on the RTL and on
the gate-level netlist.
"""

import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.types import LogicArray

from pemu.hostapi import HostApi
from pemu.periph import resolve

CS_BIT, SCK_BIT, MOSI_BIT, MISO_BIT = 4, 5, 6, 7
HOST_MASK = (1 << CS_BIT) | (1 << SCK_BIT) | (1 << MOSI_BIT)


# v5: the SRAM macros, by instance (the flattened names src/config.json
# places), and the words each holds.
SRAMS = (("u_core.u_imem0", "g512", 512), ("u_core.u_imem1", "g512", 512),
         ("u_core.u_imem2", "g512", 512), ("u_core.u_pram", "g1024", 1024))


def _sram_memory(top, inst, gen):
    """The word array and output register of one SRAM: the RTL model's
    (pe_sram) `mem` and `q`, or at gate level the IHP model's `memory` and
    `dr_r` inside the macro cell, whose flattened name is an escaped
    identifier."""
    try:
        h = top
        for part in inst.split("."):
            h = getattr(h, part)
        return h.mem, h.q
    except AttributeError:
        pass
    # cocotb's lookup by name takes these names for array patterns, so walk
    # the children instead
    def child(h, name):
        for c in h:
            if c._name.strip("\\ ") == name:
                return c
        raise RuntimeError(f"SRAM {inst}: no {name}")
    beh = child(child(top, f"{inst}.{gen}.sram"), "i_SRAM_1P_behavioral_bm_bist")
    return child(beh, "memory"), child(beh, "dr_r")


# Power-up contents of the SRAMs in simulation, from PEMU_MEMINIT:
#   (unset) or "zero"  every word 0 (the default; all results until 2026-12-06)
#   "random:<seed>"    seeded random words, different at every reset, as real
#                      SRAM powers up (Icarus, Verilator and gate level)
#   "x"                every word X, so anything that reads a word nobody
#                      wrote shows X (Icarus and gate level; not Verilator)
#   "keep"             leave whatever the simulator started with
_resets = [0]


def meminit_mode():
    """(kind, seed) from PEMU_MEMINIT: kind is zero, random, x or keep."""
    v = os.environ.get("PEMU_MEMINIT", "zero").strip().lower() or "zero"
    if v.startswith("random"):
        return "random", int(v.partition(":")[2] or 1)
    if v not in ("zero", "x", "keep"):
        raise ValueError(f"PEMU_MEMINIT={v!r}: use zero, random:<seed>, x or keep")
    return v, 0


def meminit_words(inst, words, seed, reset_no):
    """The random power-up words (and output register value, last) of one
    SRAM for one reset: a function of the seed, the instance and the reset."""
    rng = random.Random(f"pemu-meminit:{seed}:{inst}:{reset_no}")
    return [rng.randrange(1 << 16) for _ in range(words + 1)]


def fill_srams(dut, top=None, srams=SRAMS):
    """Set every SRAM word as power-up would, per PEMU_MEMINIT (default
    zero). v4's latch memories were cleared by reset; v5's SRAMs start
    undefined (the host writes before use, docs/isa.md) and keep their
    contents through reset. Writes the RTL's model (pe_sram) or the macros'
    own model at gate level. Returns {instance: words} for the random and
    zero fills (the cosim gives the Python model the same contents), or None."""
    kind, seed = meminit_mode()
    if kind == "keep":
        return None
    top = dut.user_project if top is None else top
    _resets[0] += 1
    out = {}
    for inst, gen, words in srams:
        mem, q = _sram_memory(top, inst, gen)
        if kind == "x":
            xs = LogicArray("X" * 16)
            for k in range(words):
                mem[k].value = xs
            q.value = xs
            continue
        vals = (meminit_words(inst, words, seed, _resets[0]) if kind == "random"
                else [0] * (words + 1))
        for k in range(words):
            mem[k].value = vals[k]
        if kind == "random":  # the zero fill leaves it alone, as before
            q.value = vals[words]
        out[inst] = vals[:words]
    return None if kind == "x" else out


clear_srams = fill_srams  # the name it had while it only cleared


def step_gpio(devs, wires):
    """Step every GPIO device one clock; return (low, high), the pins pulled
    low and driven high. A device's step() returns either an int (pins it
    pulls low) or a (low, high) tuple, as sw/pemu/bench.py ModelBench._cycle."""
    low = high = 0
    for dev in devs:
        r = dev.step(wires)
        if isinstance(r, tuple):
            low, high = low | r[0], high | r[1]
        else:
            low |= r
    return low, high


class RtlBench(HostApi):
    def __init__(self, dut, half_period=4):
        self.dut = dut
        self.half = half_period  # SCK half period in clocks (4 = clk / 8)
        self.gpio_devs = []
        self.ui_devs = []
        self.monitors = []
        self.dev_low = 0
        self.dev_high = 0
        self.pulldown = 0
        self.ui_drive = 0
        self.spi_bits = 1 << CS_BIT
        self.cycles = 0
        self.wires = 0xFF
        self.held = False   # in a bench.reset(): the pin tasks neither step nor count

    async def start_clock(self, strap=0):
        # 20 ns (50 MHz) unless PEMU_CLK_NS says otherwise (sdf.mk uses it to
        # run the slow corner at a clock it meets).
        period = float(os.environ.get("PEMU_CLK_NS", "20"))
        ps = round(period * 1000)
        # odd ps periods (16.667 ns at 60 MHz) cannot split evenly: high gets the floor
        cocotb.start_soon(Clock(self.dut.clk, ps, unit="ps", period_high=ps // 2).start())
        d = self.dut
        d.ena.value = 1
        # ui_in[7] during reset is the v4 strap: 1 starts uo_out[6:0] high
        d.ui_in.value = self.spi_bits | strap << 7
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        fill_srams(d)
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        if strap:
            # The strap is read on the last clock of reset, and reset takes
            # longer to reach every flip-flop than ui_in[7] does (the timed
            # gate-level run showed it). Like any strap pin, hold it for a
            # couple of clocks after releasing reset.
            await ClockCycles(d.clk, 2)
        d.ui_in.value = self.spi_bits
        cocotb.start_soon(self._pins())
        cocotb.start_soon(self._half_clock())

    async def reset(self, strap=0):
        """Reset the chip again, before clock 0, with ui_in[7] = `strap` while
        reset is held and for 2 clocks after, as start_clock(strap) does:
        strap=1 starts pins 8-14 high (docs/isa.md section 1). The same call
        as ModelBench.reset, so a program's test asks for the strap the same
        way on both benches. The reset clocks are not stepped or counted:
        devices and monitors see clock 0 after it, with the strapped levels.
        The SRAMs keep their contents. Only allowed before the first clock."""
        if self.cycles:
            raise RuntimeError("bench.reset() must come before the first clock "
                               "(make it the first call in setup())")
        d = self.dut
        self.held = True
        d.ui_in.value = self.spi_bits | (1 << 7 if strap else 0)
        d.rst_n.value = 0
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        await ClockCycles(d.clk, 2)   # hold the strap past reset (start_clock)
        d.ui_in.value = self.spi_bits
        self.held = False

    # ----- wiring (same as ModelBench) -----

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

    def outputs(self, miso=True):
        """(pin outputs, output enables, MISO). The pins must be 0 or 1 at
        every look. MISO only counts when the host samples it (`miso`): with
        memories started X (PEMU_MEMINIT=x), the SPI slave's read-ahead of a
        word nobody wrote puts X on MISO after the host's last bit, where
        silicon shows a bit of that word and the host has stopped listening."""
        d = self.dut
        uo = d.uo_out.value
        pin_out = int(d.uio_out.value) | int(uo[6:0]) << 8
        return pin_out, int(d.uio_oe.value), int(uo[MISO_BIT]) if miso else None

    async def _pins(self):
        """Every clock: resolve wires, step device models, drive inputs."""
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            if self.held:
                continue
            pin_out, pin_oe, _ = self.outputs(miso=False)
            wires, uio, ui = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive,
                                     self.dev_high, self.pulldown)
            self.wires = wires
            low, high = step_gpio(self.gpio_devs, wires)
            drive = self.ui_drive
            for dev, b in self.ui_devs:
                drive = (drive & ~(1 << b)) | (dev.step(wires) << b)
            for dev in self.monitors:
                if not getattr(dev, "half_clock", False):
                    dev.step(wires)
            d.uio_in.value = uio
            d.ui_in.value = (ui & ~HOST_MASK) | self.spi_bits
            self.dev_low, self.dev_high, self.ui_drive = low & 0xFF, high & 0xFF, drive & 0xFF
            self.cycles += 1

    async def _half_clock(self):
        """Devices with half_clock = True see the pins in both halves of
        every clock (late pin writes change at the falling edge). Samples are
        taken 5 ns into each half, which also works on gate-level netlists."""
        d = self.dut
        # start_clock starts both pin tasks on a rising edge. Sample this
        # cycle too: _pins counts its falling edge as the first device step.
        while True:
            await Timer(5, unit="ns")
            pin_out, pin_oe, _ = self.outputs(miso=False)
            first, _, _ = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive,
                                  self.dev_high, self.pulldown)
            await FallingEdge(d.clk)
            await Timer(5, unit="ns")
            pin_out, pin_oe, _ = self.outputs(miso=False)
            second, _, _ = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive,
                                   self.dev_high, self.pulldown)
            if self.held:   # in a bench.reset(): not a clock of the run
                await RisingEdge(d.clk)
                continue
            for dev in self.monitors:
                if getattr(dev, "half_clock", False):
                    dev.step2(first, second)
            await RisingEdge(d.clk)

    # ----- time -----

    async def run(self, n):
        await ClockCycles(self.dut.clk, n, rising=False)

    async def run_until(self, cond, limit=1_000_000):
        for _ in range(limit):
            if cond():
                return
            await FallingEdge(self.dut.clk)
        raise TimeoutError("condition not met")

    # ----- SPI host -----

    def _set(self, bit, v):
        self.spi_bits = (self.spi_bits & ~(1 << bit)) | (int(v) << bit)

    async def _wait(self, n):
        await ClockCycles(self.dut.clk, n, rising=False)

    async def transfer(self, tx):
        """One SPI transaction (mode 0). Returns the bytes read on MISO."""
        rx = []
        self._set(CS_BIT, 0)
        await self._wait(self.half)
        for byte in tx:
            r = 0
            for i in range(7, -1, -1):
                self._set(MOSI_BIT, (byte >> i) & 1)
                self._set(SCK_BIT, 0)
                await self._wait(self.half)
                self._set(SCK_BIT, 1)
                await self._wait(1)  # the new SCK level reaches the pin
                r = (r << 1) | self.outputs()[2]
                await self._wait(self.half - 1)
            rx.append(r)
        self._set(SCK_BIT, 0)
        await self._wait(self.half)
        self._set(CS_BIT, 1)
        await self._wait(self.half)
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
