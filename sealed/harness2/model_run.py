"""Run ONE sealed test file on the Python model.

usage: python3 -I model_run.py <repo> <test.py> <result.json>
(-I: the received folder is never on sys.path, so a test file cannot shadow
a module by name.)
"""

import asyncio
import json
import os
import sys
import time


def main():
    repo, path, out = sys.argv[1:4]
    sys.path[:0] = [os.path.join(repo, "sw"), os.path.dirname(os.path.abspath(__file__))]
    from loader import classify, load
    from shim import model_bench

    t0 = time.time()
    status, msg, clocks = "error", "", 0
    try:
        mod = load(path, "sealed_test")
        bench = model_bench(strap=int(getattr(mod, "STRAP", 0)))
        try:
            asyncio.run(mod.test(bench))
            exc = None
        except BaseException as e:  # noqa: BLE001 - every outcome is recorded
            exc = e
        clocks = bench.now
        status, msg = classify(exc)
    except BaseException as e:  # import / definition errors
        status, msg = "error", f"could not load: {type(e).__name__}: {e}"
    with open(out, "w") as f:
        json.dump({"status": status, "message": msg, "clocks": clocks,
                   "seconds": round(time.time() - t0, 2)}, f)


if __name__ == "__main__":
    main()
