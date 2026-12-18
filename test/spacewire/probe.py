"""Documented, not counted: RX margin below the claimed rate, and worst-case data.

    python3 test/spacewire/probe.py > test/spacewire/results/probe.json
"""
# Documented, not counted (RESULTS.md "Extra probes"): margin below the claim, and worst-case data.
import asyncio, json, random, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "sw")]
import spw_model as sm, stim, spw_ref as ref
from pemu.bench import ModelBench
orig = stim.chars
out = []
for T in (4.0, 4.1, 4.25, 4.4, 4.5):
    for J in (0.0, 1.0):
        for fill in (None, 0x00, 0xFF):
            if fill is not None:
                stim.chars = lambda n, seed, f=fill: ["NULL"] * 4 + [("D", f)] * n + ["NULL"] * 2
            else:
                stim.chars = orig
            ok = sum(asyncio.run(sm.rx_case(ModelBench(), T, J, 200, s))["passed"] for s in (1, 2, 3, 4))
            out.append(dict(T=T, J=J, data="random" if fill is None else hex(fill), passed=f"{ok}/4"))
stim.chars = orig
print(json.dumps(out, indent=0))
