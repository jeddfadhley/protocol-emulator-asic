# SPDX-License-Identifier: Apache-2.0
"""cocotb bench for the full chip: host access over SPI, devices on the pins.

Implements the same bench API as sw/pemu/bench.py (ModelBench), so the
protocol scenarios in sw/pemu/scenarios.py run unchanged on the RTL and on
the gate-level netlist.
"""

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

from pemu.hostapi import HostApi
from pemu.periph import resolve

CS_BIT, SCK_BIT, MOSI_BIT, MISO_BIT = 4, 5, 6, 7
HOST_MASK = (1 << CS_BIT) | (1 << SCK_BIT) | (1 << MOSI_BIT)


# v5: the SRAM macros, by instance (the flattened names src/config.json
# places), and the words each holds.
SRAMS = (("u_core.u_imem0", "g512", 512), ("u_core.u_imem1", "g512", 512),
         ("u_core.u_imem2", "g512", 512), ("u_core.u_pram", "g1024", 1024))


def _sram_memory(top, inst, gen):
    """The word array of one SRAM: the RTL model's (pe_sram) `mem`, or at gate
    level the IHP model's `memory` inside the macro cell, whose flattened name
    is an escaped identifier."""
    try:
        h = top
        for part in inst.split("."):
            h = getattr(h, part)
        return h.mem
    except AttributeError:
        pass
    # cocotb's lookup by name takes these names for array patterns, so walk
    # the children instead
    def child(h, name):
        for c in h:
            if c._name.strip("\\ ") == name:
                return c
        raise RuntimeError(f"SRAM {inst}: no {name}")
    cell = child(top, f"{inst}.{gen}.sram")
    return child(child(cell, "i_SRAM_1P_behavioral_bm_bist"), "memory")


def clear_srams(dut):
    """v4's latch memories were cleared by reset; v5's SRAMs start undefined
    (the host writes before use, docs/isa.md). The tests were written for
    zeros, so the testbench clears every word, in the RTL's model (pe_sram)
    or in the macros' own model at gate level."""
    for inst, gen, words in SRAMS:
        mem = _sram_memory(dut.user_project, inst, gen)
        for k in range(words):
            mem[k].value = 0


class RtlBench(HostApi):
    def __init__(self, dut, half_period=4):
        self.dut = dut
        self.half = half_period  # SCK half period in clocks (4 = clk / 8)
        self.gpio_devs = []
        self.ui_devs = []
        self.monitors = []
        self.dev_low = 0
        self.ui_drive = 0
        self.spi_bits = 1 << CS_BIT
        self.cycles = 0
        self.wires = 0xFF

    async def start_clock(self, strap=0):
        # 20 ns (50 MHz) unless PEMU_CLK_NS says otherwise (sdf.mk uses it to
        # run the slow corner at a clock it meets).
        period = float(os.environ.get("PEMU_CLK_NS", "20"))
        cocotb.start_soon(Clock(self.dut.clk, period, unit="ns").start())
        d = self.dut
        d.ena.value = 1
        # ui_in[7] during reset is the v4 strap: 1 starts uo_out[6:0] high
        d.ui_in.value = self.spi_bits | strap << 7
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        clear_srams(d)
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

    # ----- wiring (same as ModelBench) -----

    def gpio(self, dev):
        self.gpio_devs.append(dev)
        return dev

    def ui(self, dev, ui_bit):
        self.ui_devs.append((dev, ui_bit))
        self.ui_drive |= 1 << ui_bit
        return dev

    def monitor(self, dev):
        self.monitors.append(dev)
        return dev

    def outputs(self):
        d = self.dut
        uo = int(d.uo_out.value)
        pin_out = int(d.uio_out.value) | (uo & 0x7F) << 8
        return pin_out, int(d.uio_oe.value), (uo >> MISO_BIT) & 1

    async def _pins(self):
        """Every clock: resolve wires, step device models, drive inputs."""
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            pin_out, pin_oe, _ = self.outputs()
            wires, uio, ui = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive)
            self.wires = wires
            low = 0
            for dev in self.gpio_devs:
                low |= dev.step(wires)
            drive = self.ui_drive
            for dev, b in self.ui_devs:
                drive = (drive & ~(1 << b)) | (dev.step(wires) << b)
            for dev in self.monitors:
                if not getattr(dev, "half_clock", False):
                    dev.step(wires)
            d.uio_in.value = uio
            d.ui_in.value = (ui & ~HOST_MASK) | self.spi_bits
            self.dev_low, self.ui_drive = low & 0xFF, drive & 0xFF
            self.cycles += 1

    async def _half_clock(self):
        """Devices with half_clock = True see the pins in both halves of
        every clock (late pin writes change at the falling edge). Samples are
        taken 5 ns into each half, which also works on gate-level netlists."""
        d = self.dut
        while True:
            await RisingEdge(d.clk)
            await Timer(5, unit="ns")
            pin_out, pin_oe, _ = self.outputs()
            first, _, _ = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive)
            await FallingEdge(d.clk)
            await Timer(5, unit="ns")
            pin_out, pin_oe, _ = self.outputs()
            second, _, _ = resolve(pin_out, pin_oe, self.dev_low, self.ui_drive)
            for dev in self.monitors:
                if getattr(dev, "half_clock", False):
                    dev.step2(first, second)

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
