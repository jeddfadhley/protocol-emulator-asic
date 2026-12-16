#!/usr/bin/env python3
"""Merge the bad-state properties of an ASCII AIGER (aag) file into one.

The model has one bad literal per `assert` (Yosys write_aiger). Some engines
(rIC3 kind, ic3) take a single property. The merged file has one bad, the OR
of all of them, so "no bad is ever reachable" means the same in both files.
Everything else (inputs, latches and their resets, constraints, gates) is
copied unchanged. Certifaiger checks the certificate against the ORIGINAL
file (it takes the conjunction of all its properties), so this script is not
trusted.
Usage: merge_bads.py in.aag out.aag [--only N]
  --only N  keep bad N alone (0-based) instead of the OR of all
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
only = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[3] == "--only" else None
lines = open(src).read().split("\n")
h = lines[0].split()
assert h[0] == "aag", "ASCII AIGER expected"
M, I, L, O, A = map(int, h[1:6])
B, C, J, F = (list(map(int, h[6:10])) + [0, 0, 0, 0])[:4]
assert J == 0 and F == 0, "no liveness expected"
p = 1
ins = lines[p:p + I]; p += I
lats = lines[p:p + L]; p += L
outs = lines[p:p + O]; p += O
bads = [int(x) for x in lines[p:p + B]]; p += B
cons = lines[p:p + C]; p += C
ands = lines[p:p + A]; p += A
rest = lines[p:]
if only is not None:
    bads = [bads[only]]
# OR(b1..bn) = NOT AND(NOT b1, ..., NOT bn), as a chain of new AND gates
new = []
var = M
acc = bads[0] ^ 1
for b in bads[1:]:
    var += 1
    new.append(f"{2 * var} {acc} {b ^ 1}")
    acc = 2 * var
merged = acc ^ 1
# keep the symbol table for inputs and latches only (bad names no longer apply)
sym = [s for s in rest if s[:1] in ("i", "l")]
out = [f"aag {var} {I} {L} {O} {A + len(new)} 1 {C} 0 0"] + ins + lats + outs + [str(merged)] + cons + ands + new + sym
what = f"bad {only} alone" if only is not None else f"OR of all {B}"
out += ["c", f"one bad property from {src.rsplit('/', 1)[-1]}: {what}"]
open(dst, "w").write("\n".join(out) + "\n")
print(f"{B} bads -> 1 ({what}); {len(new)} gates added")
