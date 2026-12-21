"""Longest time engine 0 is away from its edge wait after a data run (must stay
below the 75 clocks the watcher guards), and the flags and trap at the end."""
import asyncio
import collections
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.argv = ["x"]
import sweep as S                          # noqa: E402
from pemu import assemble_file             # noqa: E402

p = assemble_file(os.path.join(H, "..", "answer.pasm"))
top, last = p.wrap_bottom, p.wrap_top
away = collections.Counter()


class Mon:
    def __init__(self, b):
        self.b, self.n, self.w = b, 0, 0

    def step(self, wires):
        pc = self.b.core.engines[0].pc
        if pc == top:
            if self.n:
                away[self.n] += 1
            self.n, self.w = 0, 1
        elif self.w and top < pc <= last:
            self.n += 1
        else:
            self.n = self.w = 0


for seed in (900, 901):
    t = S.P.make_test(seed, "limits", nm=8, kinds=["c"])
    pe = S.P.make_peer(t)
    b = S.RD.ModelBench()
    b.monitor(Mon(b))
    A = S.RD.load(os.path.join(H, "..", "handin.py"), "handin")
    got, rep = asyncio.run(S.DX.run_answer(b, pe, A, {"clocks": t["clocks"], "requests": len(t["bits"])}, t["bits"]))
print("clocks away from the wait: count", dict(sorted(away.items())))
