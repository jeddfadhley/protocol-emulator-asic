# SPDX-License-Identifier: Apache-2.0
"""swap3 on the RTL: three protocols at once, engine 2 swapped live.

The host program of sw/pemu/swap3.py runs on the reference model
(pemu.swap3_sim, with the I2C target), every clock's bus inputs and pins
recorded. Here the RTL core gets the same inputs clock for clock and must
show the same pins (pin_out, pin_oe) and read data every clock. Then on the
RTL itself:
  - the swap run's pins 8, 9, 10, 12 (engines 0 and 1) equal those of the
    run with no swaps, every clock;
  - the negative controls (IMEM_SEL = 7; one 1-clock freeze of engine 0)
    differ from it, at the same clock as on the model.

    make TB=core COCOTB_TEST_MODULES=test_swap3_rtl   (SWAP3_SWAPS, default 4)
"""

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer

from pemu import swap3 as S
from pemu import swap3_sim
from pemu.model import Core
from test_cosim import CORE_SRAMS
from rtl_bench import fill_srams

SWAPS = int(os.environ.get("SWAP3_SWAPS", "4"))
SEED = int(os.environ.get("SWAP3_SEED", "1"))


async def replay(dut, io, name):
    """Drive the recorded run into the RTL; return the RTL's pin_out per clock."""
    ops, trace, oe = io.core.ops, io.core.trace, io.core.oe
    dut.rst_n.value = 0
    fill_srams(dut, top=dut.dut, srams=CORE_SRAMS)   # zero (PEMU_MEMINIT), as the model
    for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata"):
        getattr(dut, s).value = 0
    dut.pins_ext.value = 1 << 15                     # the strap, tied high
    await ClockCycles(dut.clk, 2)
    await Timer(9, unit="ns")
    dut.rst_n.value = 1
    ref = Core(strap=1)
    prev_out, prev_oe = ref.pin_out, ref.pin_oe
    rtl = []
    for cyc, (ui, uio, we, re, rc, pre, addr, wdata, rdata) in enumerate(ops):
        dut.pins_ext.value = ui << 8 | uio
        dut.bus_we.value = we
        dut.bus_re.value = re
        dut.bus_rc.value = rc
        dut.bus_pre.value = pre
        dut.bus_addr.value = addr
        dut.bus_wdata.value = wdata
        await FallingEdge(dut.clk)
        await ReadOnly()
        po = int(dut.pin_out.value)
        assert po == prev_out, f"{name} cycle {cyc}: pin_out {po:#06x} != model {prev_out:#06x}"
        assert int(dut.pin_oe.value) == prev_oe, f"{name} cycle {cyc}: pin_oe"
        if re:
            got = int(dut.bus_rdata.value)
            assert got == rdata, f"{name} cycle {cyc}: read {addr:#x} {got:#06x} != {rdata:#06x}"
        rtl.append(po)
        prev_out, prev_oe = trace[cyc], oe[cyc]
        await RisingEdge(dut.clk)
        await Timer(9, unit="ns")
    return rtl


def first_diff(a, b, mask=S.E01_MASK):
    return next((i for i in range(min(len(a), len(b))) if (a[i] ^ b[i]) & mask), None)


@cocotb.test()
async def test_swap3_rtl(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    run = swap3_sim.run(SWAPS, SEED)
    io = run[0]
    n = len(io.core.trace)
    base = swap3_sim.run(0, SEED, total=n)[0]
    j = S.judge(io.core.trace[run[2]:], run[3], SWAPS)
    assert j["go"], j
    rtl = await replay(dut, io, "swap")
    # rtl[i] is the pins before clock i: compare with the baseline's, shifted alike
    base_pins = [Core(strap=1).pin_out] + list(base.core.trace[:-1])
    assert first_diff(rtl, base_pins) is None, "engines 0/1 moved on the RTL"
    dut._log.info(f"swap3 RTL: {SWAPS} swaps, {n} clocks, RTL == model every clock; "
                  f"pins 8/9/10/12 == no-swap run every clock; GO on the model's checker "
                  f"(UART {j['uart_bytes']} bytes, SPI {j['spi_words']} words, "
                  f"WS2812 {j['ws_phases']} phases, I2C {run[3]['i2c_phases']} phases)")
    for control in ("freeze1", "imem7"):
        c = swap3_sim.run(SWAPS, SEED, control)
        mfirst = first_diff(c[0].core.trace, base.core.trace)
        rtl_c = await replay(dut, c[0], control)
        rfirst = first_diff(rtl_c, base_pins)
        assert mfirst is not None and rfirst == mfirst + 1, (control, mfirst, rfirst)
        assert not S.judge(c[0].core.trace[c[2]:], c[3], SWAPS)["go"], control
        dut._log.info(f"negative control {control}: differs from clock {mfirst} on the model "
                      f"and on the RTL; GO rule fails")
