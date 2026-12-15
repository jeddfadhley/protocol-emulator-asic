"""Development helper: writes f10b.pasm from main.inc plus the permutation
tables (pages 2-5). The hand-in is f10b.pasm itself; this only saves typing
the 16 x 2 table entries by hand."""
import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu import assemble  # noqa: E402

PERMS = list(itertools.permutations(range(4)))  # dictionary order: index = V


def entry(v, start, ret):
    order = PERMS[v]
    lvl, vals = start, []
    for w in order:
        lvl ^= 1 << w
        vals.append(lvl)
    return [f"    set pins, {vals[0]} [19]     ; V={v}: order {''.join(map(str, order))}",
            f"    set pins, {vals[1]} [19]",
            f"    set pins, {vals[2]} [19]",
            f"    set pins, {vals[3]}",
            f"    ljmp {ret}",
            "    nop",
            "    nop"]


p0, p1 = open(os.path.join(HERE, "main.inc")).read().split("; @page 1\n")
n0 = len(assemble(p0 + "check_body:\n    nop\n").code) - 1
assert n0 <= 64, n0
text = p0 + "    nop\n" * (64 - n0) + "; ---- page 1 (word 64)\n" + p1
pages = {2: (0, "ret_hi", 0), 3: (0, "ret_hi", 8), 4: (15, "ret_lo", 0), 5: (15, "ret_lo", 8)}
for page, (start, ret, v0) in pages.items():
    n = len(assemble(text).code)
    assert n <= page * 64, (page, n)
    text += "    nop\n" * (page * 64 - n)
    kind = "high nibble (odd group), wires start 0000" if start == 0 else \
        "low nibble (even group), wires start 1111"
    text += f"; ---- page {page} (word {page * 64}): {kind}; V {v0}..{v0 + 7}, entry V at word 8*(V%8)\n"
    for v in range(v0, v0 + 8):
        text += "\n".join(entry(v, start, ret)) + "\n"
open(os.path.join(HERE, "f10b.pasm"), "w").write(text)
print(len(assemble(text).code), "words")
