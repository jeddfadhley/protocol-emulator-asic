# SPDX-License-Identifier: Apache-2.0
"""Rerun a wire-judged attempt on the RTL: the invented-protocols round's
hand-ins (stranger/INVENTED-PREREG.md) and the coverage sweep's sample
(sw/tests/SWEEP-PROTOCOLS.md).

    cd test && make COCOTB_TEST_MODULES=test_wire_rtl WIRE=<name> WIRE_DIR=<dir> WIRE_SEED=<seed> [SIM=verilator]
    python3 test/wire_rtl.py ...      # the driver: many attempts, one table

The attempt (WIRE_DIR/<name>/attempt.py) defines `async scenario(bench, rng)`,
which runs the hand-in on the bench and judges the capture itself (both
decoders); it returns a report with "verdict" PASS, or raises
AssertionError on a FAIL. Here the bench is test_stranger_rtl's
StrangerBench: the full chip (tb.v), every host access over SPI, and the
Python model clocked alongside and compared with the RTL on every clock
(pins) and every host read. rng is random.Random("<key>:<WIRE_SEED>"), key
being the attempt's SEED_KEY (or its folder name).

Results: WIRE_OUT/<name>.rtl.json with the verdict, the attempt's report
and the lockstep record.
"""
import importlib.util
import json
import os
import random
import time

import cocotb

from test_stranger_rtl import StrangerBench

HERE = os.path.dirname(os.path.abspath(__file__))


@cocotb.test()
async def test_wire(dut):
    name = os.environ["WIRE"]
    wdir = os.environ["WIRE_DIR"]
    seed = os.environ["WIRE_SEED"]
    outdir = os.environ.get("WIRE_OUT") or os.path.join(HERE, "wire_out")
    os.makedirs(outdir, exist_ok=True)
    spec = importlib.util.spec_from_file_location(f"attempt_{name}", os.path.join(wdir, name, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    key = getattr(att, "SEED_KEY", name)
    b = StrangerBench(dut, lockstep=True, cap=0)
    await b.start_clock()
    t0 = time.time()
    rep, crashed = None, None
    try:
        rep = await att.scenario(b, random.Random(f"{key}:{seed}"))
    except AssertionError as e:
        crashed = f"FAIL: {e}"
        rep = getattr(getattr(att, "_J", None), "scenario", None)
        rep = dict(getattr(rep, "last", {}) or {})
    except Exception as e:      # noqa: BLE001 - recorded as a FAIL
        crashed = f"raised {e!r}"
    wall = time.time() - t0
    verdict = "PASS" if crashed is None and (rep or {}).get("verdict") == "PASS" else "FAIL"
    out = {"protocol": name, "level": "rtl", "seed": f"{key}:{seed}", "clocks": b.cycles,
           "wall_s": round(wall, 1), "sim": os.environ.get("SIM", "icarus"),
           "verdict": verdict, "why": crashed,
           "lockstep": {"clocks_compared": b.compared, "reads_compared": b.reads,
                        "match": b.mismatch is None,
                        "first_mismatch": b.mismatch and {"clock": b.mismatch[0], "what": b.mismatch[1]}},
           "report": rep}
    with open(os.path.join(outdir, f"{name}.rtl.json"), "w") as f:
        json.dump(out, f, indent=1, default=str)
    dut._log.info("wire %s", json.dumps({k: v for k, v in out.items() if k != "report"}, default=str))
    assert b.mismatch is None, f"{name}: RTL differs from the model at clock {b.mismatch[0]}: {b.mismatch[1]}"
    assert verdict == "PASS", f"{name}: {crashed or 'FAIL'}"
