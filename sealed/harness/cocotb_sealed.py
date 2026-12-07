"""cocotb module: one cocotb test per sealed test file, on the full chip
(tb.v, host access over SPI). Files come from $SEALED_TESTS (a JSON list of
paths); outcomes are appended to $SEALED_OUT (JSON lines)."""

import json
import os
import time

import cocotb

from loader import classify, load
from shim import rtl_bench

TESTS = json.load(open(os.environ["SEALED_TESTS"]))
OUT = os.environ["SEALED_OUT"]
TIMEOUT_MS = float(os.environ.get("SEALED_TIMEOUT_MS", "5"))  # sim time per test
# Mutation runs (sealed/mutants.py): after the first fail/error, record the
# remaining tests as "notrun" without simulating them.
STOP_ON_FAIL = os.environ.get("SEALED_STOP_ON_FAIL") == "1"
_stopped = []


def _record(path, status, msg, clocks, t0):
    with open(OUT, "a") as f:
        f.write(json.dumps({"file": path, "status": status, "message": msg,
                            "clocks": clocks, "seconds": round(time.time() - t0, 2)}) + "\n")


def _make(i, path):
    async def run(dut):
        t0 = time.time()
        bench = None
        if _stopped:
            _record(path, "notrun", f"not run: stopped after {_stopped[0]}", 0, t0)
            return
        try:
            mod = load(path, f"sealed_test_{i}")
        except BaseException as e:
            _record(path, "error", f"could not load: {type(e).__name__}: {e}", 0, t0)
            return
        try:
            bench = await rtl_bench(dut, strap=int(getattr(mod, "STRAP", 0)))
            await mod.test(bench)
            exc = None
        except BaseException as e:  # noqa: BLE001
            exc = e
        status, msg = classify(exc)
        _record(path, status, msg, bench.now if bench else 0, t0)
        if STOP_ON_FAIL and status in ("fail", "error"):
            _stopped.append(os.path.basename(path))

    name = "sealed_" + os.path.splitext(os.path.basename(path))[0]
    run.__name__ = run.__qualname__ = name
    return cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")(run)


for _i, _p in enumerate(TESTS):
    globals()[f"sealed_{_i:03d}"] = _make(_i, _p)
