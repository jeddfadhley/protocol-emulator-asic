# SPDX-License-Identifier: Apache-2.0
"""sigrok-all, RULES.md Method step 2: one conversation on the RTL.

    cd test && make SIM=verilator COCOTB_TEST_MODULES=test_sigrok_all_rtl SIGROK_ALL=<decoder>
    python3 test/sigrok_all_rtl.py ...      # the driver: many decoders, one table

The conversation (sw/pemu/sigrok_all.py, the same scenario and device model
as the model run) runs on the full chip (tb.v, src/ unchanged): every host
access goes over the SPI port, bit by bit (test/rtl_bench.py). The pins are
recorded every clock (sigrok.Trace) and judged by the same code as the model
trace (sigrok_all.judge: stand-in decode, then the GO rule). The trace is
also exported as a sigrok session file for the real sigrok-cli.

The host is slower over SPI (one register write is about 220 clocks, against
1 on the model bench), so the RTL trace is not the model trace clock for
clock: the frames are the same, the gaps between host accesses are longer.

Results: SIGROK_ALL_OUT/<decoder>.rtl.json; the trace as
SIGROK_ALL_OUT/sr/<decoder>.sr with its manifest entry in
SIGROK_ALL_OUT/sr/<decoder>.entry.json.
"""

import json
import os
import time

import cocotb

from pemu import sigrok
from pemu import sigrok_all as sa
from rtl_bench import RtlBench

HERE = os.path.dirname(os.path.abspath(__file__))


@cocotb.test()
async def test_sigrok_all(dut):
    pd = os.environ["SIGROK_ALL"]
    outdir = os.environ.get("SIGROK_ALL_OUT") or os.path.join(HERE, "sigrok_all_out")
    srdir = os.path.join(outdir, "sr")
    os.makedirs(srdir, exist_ok=True)
    batch, conv = sa.find(pd)
    res = sa.new_result(conv, level="rtl")
    res.update(batch=batch, sim=os.environ.get("SIM", "icarus"))

    b = RtlBench(dut)
    tr = b.monitor(sigrok.Trace(b))
    await b.start_clock()
    t0 = time.time()
    ok = True
    try:
        await conv.scenario(b)
        if conv.after:
            await b.run(conv.after)
    except Exception as exc:                  # noqa: BLE001 - classified as on the model
        sa.conversation_failed(res, exc)
        ok = False
    res["clocks"] = b.cycles
    res["wall_s"] = round(time.time() - t0, 1)
    if ok:
        sa.judge(conv, tr.samples, res, srdir, extra={"level": "rtl"})
    entry = res.pop("entry", None)
    if entry is not None:
        with open(os.path.join(srdir, f"{pd}.entry.json"), "w") as f:
            json.dump(entry, f)
    with open(os.path.join(outdir, f"{pd}.rtl.json"), "w") as f:
        json.dump(res, f, indent=1)
    dut._log.info("sigrok-all %s on the RTL: %s: %s", pd, res["verdict"], res["reason"])
    if res.get("tb"):
        dut._log.info("%s", res["tb"])
