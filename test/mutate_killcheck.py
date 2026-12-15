#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Apply mutants from a mutate_auto.py results file and run only the given chip tests.

    python3 test/mutate_killcheck.py results.json 18,172 test_engine_corners_2

Prints killed or survived per mutant, then the unmutated design (must survive)."""
import json, sys, shutil
sys.path.insert(0, "test")
import mutkit, mutate_auto
rows = {r["id"]: r for r in json.load(open(sys.argv[1]))}
ids = [int(x) for x in sys.argv[2].split(",")]
tests = sys.argv[3]
for i in ids + [-1]:
    w = mutkit.workdir()
    try:
        if i >= 0:
            mutate_auto.make_mutant(w, rows[i]["mutation"])
        v, failed, secs = mutkit.cocotb_run(w, test_filter=tests, timeout=1800)
        print(f"[{i:3}] {v:8} failed={failed} ({secs:.0f}s)" if i >= 0 else f"[unmutated] {v} failed={failed}", flush=True)
    finally:
        shutil.rmtree(w, ignore_errors=True)
