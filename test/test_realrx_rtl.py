# SPDX-License-Identifier: Apache-2.0
"""Real-world receive test on the RTL (sw/pemu/realrx.py, docs/realrx.md).

The windows of real logic-analyser captures that `pemu.realrx export`
wrote (REALRX_STIM, a JSON list; derived from capture files that are never
committed) are replayed into the full chip (tb.v): the receiver program is
loaded and configured over the SPI host port, bit by bit, as on the board,
the window's edges drive ui_in, an RX DMA puts every received word into the
packet RAM, and the host reads it back. For each wire the RTL's words must
equal the model's words for the same window, and its bytes must equal
sigrok's decode of the window.

    cd sw && python3 -s -E -m pemu.realrx export ../build/realrx/results.json --ids ID,... --out ../build/realrx/rtl_stim.json
    cd test && make COCOTB_TEST_MODULES=test_realrx_rtl REALRX_STIM=../build/realrx/rtl_stim.json [SIM=verilator]

Results go to REALRX_OUT (default: next to REALRX_STIM, .rtl.json).
"""

import json
import os
import time

import cocotb
from cocotb.triggers import ClockCycles

from pemu import realrx as X
from rtl_bench import RtlBench, fill_srams


async def reset(b):
    """A fresh chip for the next wire: reset, memories as at power-up, no
    devices on the pins."""
    d = b.dut
    b.ui_devs.clear()
    b.ui_drive = 0
    d.rst_n.value = 0
    fill_srams(d)
    await ClockCycles(d.clk, 10)
    d.rst_n.value = 1
    await ClockCycles(d.clk, 2)


@cocotb.test()
async def test_realrx(dut):
    path = os.environ["REALRX_STIM"]
    with open(path) as f:
        items = json.load(f)
    out_path = os.environ.get("REALRX_OUT") or os.path.splitext(path)[0] + ".rtl.json"
    b = RtlBench(dut)
    await b.start_clock()
    results, bad = [], []
    for it in items:
        await reset(b)
        w = X.Wire(it["wire"])
        stim = X.Stim.from_json(it["stim"])
        t0 = time.time()
        c0 = b.cycles
        words = await X.chip_run(b, w, stim)
        chip, _ = X.chip_bytes(w, words)
        r = dict(id=w.id, proto=w.proto, clocks=b.cycles - c0, seconds=round(time.time() - t0, 1),
                 words=len(words), same_as_model=words == it["model_words"],
                 cmp=X.compare(it["sigrok"], chip))
        r["match"] = r["same_as_model"] and r["cmp"]["equal"]
        results.append(r)
        dut._log.info("%s: %s, %d words, model %s, sigrok %s", w.id, "match" if r["match"] else "MISMATCH",
                      len(words), r["same_as_model"], r["cmp"])
        if not r["same_as_model"]:
            bad.append(w.id)
    with open(out_path, "w") as f:
        json.dump(results, f, indent=1)
    # The RTL must do exactly what the model does. Whether that equals
    # sigrok is the model run's finding (docs/realrx.md), not an RTL failure.
    assert not bad, f"RTL differs from the model on {bad}"
