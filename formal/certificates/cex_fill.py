#!/usr/bin/env python3
"""Widen an rIC3 counterexample trace to every input of the model.

rIC3 1.5.2 writes trace columns only for inputs that the model uses (it drops
inputs nothing reads), so aigsim rejects the trace as too narrow. An unused
input cannot change anything, so it is filled with 0. The widened trace is
then replayed by aigsim (AIGER library), independently of rIC3.
Usage: cex_fill.py model.aag trace.txt out.txt
"""
import sys
aag, tr, dst = sys.argv[1:4]
lines = open(aag).read().split("\n")
h = lines[0].split()
M, I, L, O, A = map(int, h[1:6])
B, C = (list(map(int, h[6:8])) + [0, 0])[:2]
used = set()
p = 1 + I
for ln in lines[p:p + L]:
    used.add(int(ln.split()[1]) // 2)
p += L
for ln in lines[p:p + O + B + C]:
    used.add(int(ln) // 2)
p += O + B + C
for ln in lines[p:p + A]:
    _, a, b = map(int, ln.split())
    used.add(a // 2); used.add(b // 2)
inputs = [int(ln) // 2 for ln in lines[1:1 + I]]
keep = [k for k, v in enumerate(inputs) if v in used]
t = open(tr).read().split("\n")
out = t[:3]
for ln in t[3:]:
    if ln in (".", ""):
        out.append(ln); continue
    if len(ln) == I:  # already full width (rIC3 with ric3-full-trace.patch)
        out.append(ln); continue
    assert len(ln) == len(keep), f"trace width {len(ln)} != used inputs {len(keep)}"
    row = ["0"] * I
    for k, ch in zip(keep, ln):
        row[k] = ch
    out.append("".join(row))
open(dst, "w").write("\n".join(out))
print(f"{len(keep)} of {I} inputs used; trace widened")
