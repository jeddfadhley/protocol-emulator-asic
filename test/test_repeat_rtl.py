# SPDX-License-Identifier: Apache-2.0
"""Hear it, then repeat it (sw/pemu/repeat.py, docs/replay.md) on the chip's
RTL.

    cd test && make COCOTB_TEST_MODULES=test_repeat_rtl REPEAT_CASE=uart_123456_8o2 [SIM=verilator]

One built-in case (repeat.CASES) per run: the unknown wire drives ui_in[1]
from reset on; the pipeline runs unchanged on the full chip (tb.v), every
host access over the SPI port bit by bit, as on the board. As in
test_stranger_rtl.py, the reference model is clocked alongside the RTL with
the same pins and the same bus operations the RTL's SPI slave hands its
core, and every clock the RTL's pins and every host read must equal the
model's. The case must then come out as it should: a UART repeated with
the right rate and framing and sigrok's uart decoder agreeing on the
repeat pin, or a refusal for a wire that is not a UART.

REPEAT_OUT (default test/repeat_out) gets <case>.rtl.json; with
REPEAT_SIGROK_CLI=<command> the real sigrok-cli also judges both pins
(.sr files written there too).
"""

import json
import os
import time

import cocotb

from pemu import repeat as R
from test_stranger_rtl import StrangerBench

HERE = os.path.dirname(os.path.abspath(__file__))


@cocotb.test()
async def test_repeat(dut):
    name = os.environ.get("REPEAT_CASE", "uart_123456_8o2")
    outdir = os.environ.get("REPEAT_OUT") or os.path.join(HERE, "repeat_out")
    os.makedirs(outdir, exist_ok=True)
    b = StrangerBench(dut, lockstep=True, cap=0)
    await b.start_clock()
    t0 = time.time()
    res = await R.run_case(b, name, log=lambda s: dut._log.info(s))
    if os.environ.get("REPEAT_SIGROK_CLI") and res["verdict"] == "PASS":
        res["sigrok_cli"] = R.sigrok_cli_check(res, outdir, os.environ["REPEAT_SIGROK_CLI"])
        res["ok"] = res["ok"] and res["sigrok_cli"]["ok"]
    res.update(level="rtl", sim=os.environ.get("SIM", "icarus"), wall_s=round(time.time() - t0, 1),
               lockstep={"clocks_compared": b.compared, "reads_compared": b.reads,
                         "match": b.mismatch is None,
                         "first_mismatch": b.mismatch and {"clock": b.mismatch[0], "what": b.mismatch[1]}})
    with open(os.path.join(outdir, f"{name}.rtl.json"), "w") as f:
        json.dump({k: v for k, v in res.items() if not k.startswith("_")}, f, indent=1)
    dut._log.info(R.summary_row(res))
    assert b.mismatch is None, f"RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    assert res["ok"], f"{name}: {res['verdict']} {res['truth_problems']}"
