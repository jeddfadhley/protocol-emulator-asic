#!/usr/bin/env python3
"""Non-vacuity of the pad theorem P AIGER export: the covers of ni_pad.v
(the one P itself carries, and the six of NI_COVERS, formal/ni_pad.sh modes
P and P_cover) must be reachable in the AIGER model.
Writes OUT_DIR/{ni_pad.v, ni_pad_lib.v, ni_pad_chip.vh} in which every
`assert` is disabled (`if (1'b0) assert`) and every `cover (E);` of ni_pad.v
becomes `assert (!(E));`. Assumptions are unchanged.
Usage: covers_pad.py HARNESS_DIR OUT_DIR
"""
import re, sys
src, out = sys.argv[1], sys.argv[2]
n = 0
for f in ("ni_pad.v", "ni_pad_lib.v", "ni_pad_chip.vh"):
    t = open(f"{src}/{f}").read()
    t = re.sub(r"\bassert \(", "if (1'b0) assert (", t)
    if f == "ni_pad.v":
        t, n = re.subn(r"\bcover \((.*?)\);", lambda m: f"assert (!({m.group(1)}));", t, flags=re.S)
    open(f"{out}/{f}", "w").write(t)
print(n, "covers turned into bad states")
