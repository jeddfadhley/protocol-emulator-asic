# SPDX-License-Identifier: Apache-2.0
"""Reset release at every instant of the clock period.

rst_n reaches the design unsynchronised (src/project.v: straight to every
synchronous-reset flip-flop), so its rising edge can land anywhere in the
clock period, including inside a flip-flop's setup/hold window. This sweeps
the release instant across one full period in fine steps and checks, after
each release, that the chip comes up working:

  * while in reset and on the first clock after release, every engine pin is
    an input (uio_oe = 0) and no output is X;
  * the chip ID reads 0x5045 over SPI;
  * engine 0 runs uart_tx.pasm and sends "Hi PEMU\\r\\n" (the protocol
    scenario of sw/pemu/scenarios.py, decoded on the pin, no framing error).

One simulation, one release per step: rst_n is pulled low for 10 clocks,
then released RR offset picoseconds after a rising clock edge. The first
step starts from power-up (SRAMs filled per PEMU_MEMINIT); later steps
re-enter reset from a running chip.

    cd test && make COCOTB_TEST_MODULES=test_reset_release               # RTL
    cd test && make -f sdf.mk COCOTB_TEST_MODULES=test_reset_release \\
         NETLIST=... SDF=... CELLS=... UDP=...                           # timed gates
    RR_STEP_PS=500 (default), RR_FROM_PS / RR_TO_PS (default one period),
    RR_OUT=<file.json> for the per-step results.

Icarus applies the cells' delays but not their setup/hold checks
(test/sdf.mk), so a release inside a window is not modelled as
metastability: each flip-flop takes the new or the old value, by its own
delay. What this does show is the real hazard of an unsynchronised reset
in a design with a large reset tree: flip-flops leaving reset on different
clocks (reset skew), and whether the chip still comes up right from every
such split.
"""

import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

from pemu import scenarios as sc
from rtl_bench import CS_BIT, RtlBench, fill_srams


class SweepBench(RtlBench):
    """RtlBench whose reset is released at a chosen instant, many times."""

    tasks = ()

    async def boot(self, offset_ps, power_up):
        d = self.dut
        for t in self.tasks:
            t.cancel()
        self.gpio_devs, self.ui_devs, self.monitors = [], [], []
        self.dev_low = self.dev_high = self.pulldown = self.ui_drive = 0
        self.spi_bits = 1 << CS_BIT
        d.ui_in.value = self.spi_bits
        d.uio_in.value = 0xFF
        d.rst_n.value = 0
        if power_up:
            fill_srams(d)
        await ClockCycles(d.clk, 10)
        assert int(d.uio_oe.value) == 0, f"in reset: uio_oe {d.uio_oe.value}"
        int(d.uo_out.value)                   # raises on X
        if offset_ps:
            await Timer(offset_ps, unit="ps")
        d.rst_n.value = 1
        await RisingEdge(d.clk)
        self.tasks = [cocotb.start_soon(self._pins()), cocotb.start_soon(self._half_clock())]
        await ClockCycles(d.clk, 1)
        assert int(d.uio_oe.value) == 0, f"after release: uio_oe {d.uio_oe.value}"
        int(d.uo_out.value)


@cocotb.test()
async def test_reset_release_sweep(dut):
    period_ps = round(float(os.environ.get("PEMU_CLK_NS", "20")) * 1000)
    step = int(os.environ.get("RR_STEP_PS", "500"))
    lo = int(os.environ.get("RR_FROM_PS", "0"))
    hi = int(os.environ.get("RR_TO_PS", str(period_ps)))
    gates = os.environ.get("GATES") == "yes"
    cocotb.start_soon(Clock(dut.clk, period_ps, unit="ps").start())
    dut.ena.value = 1
    b = SweepBench(dut)
    results = []
    for i, off in enumerate(range(lo, hi, step)):
        err = None
        try:
            await b.boot(off, power_up=(i == 0))
            await sc.check_id(b)
            await sc.uart_tx(b)
        except Exception as e:      # noqa: BLE001 - recorded, judged below
            err = f"{type(e).__name__}: {e}"[:300]
        results.append({"release_ps_after_edge": off, "ok": err is None, "error": err})
        dut._log.info("release +%5d ps: %s", off, "OK" if err is None else "FAIL " + err)
    out = os.environ.get("RR_OUT")
    if out:
        with open(out, "w") as f:
            json.dump({"level": "gl" if gates else "rtl", "clk_ps": period_ps, "step_ps": step,
                       "sdf": os.environ.get("RR_SDF"), "steps": results}, f, indent=1)
    bad = [r for r in results if not r["ok"]]
    dut._log.info("reset release sweep: %d/%d instants OK", len(results) - len(bad), len(results))
    assert not bad, f"{len(bad)} release instants failed, first: {bad[0]}"
