#!/usr/bin/env python3
"""Non-vacuity of the AIGER export: the five covers of ni_taint.v must be
reachable in the AIGER model too (same assumptions, same reset).
Writes HARNESS_COPY/ni_taint.v in which every `assert` is commented out and
every `cover (E);` of the COVERS block becomes `assert (!(E));`, so a
counterexample to bad i is a trace reaching cover i. Then export_aig.sh
builds it with -DCOVERS (pass DEFINES=-DCOVERS) and the model checker is run
on each bad alone. Usage: covers_aig.py HARNESS_DIR OUT_DIR
"""
import re, shutil, sys
src, out = sys.argv[1], sys.argv[2]
text = open(f"{src}/ni_taint.v").read()
head, cov = text.split("`ifdef COVERS", 1)
head = re.sub(r"\bassert \(", "/*cert*/ if (0) assert (", head)
cov = re.sub(r"\bcover \((.*?)\);", lambda m: f"assert (!({m.group(1)}));", cov, flags=re.S)
open(f"{out}/ni_taint.v", "w").write(head + "`ifdef COVERS" + cov)
shutil.copy(f"{src}/rule.vh", f"{out}/rule.vh")
print(cov.count("assert (!("), "covers turned into bad states")
