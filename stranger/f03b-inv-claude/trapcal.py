"""Calibration aid: when does the firmware trap (PC = 128) relative to the
last rising edge of a frame whose final high run is long?  Run from the
repository root: python3 stranger/f03b/trapcal.py"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
sys.path.insert(0, HERE)
import rxcommon                     # noqa: E402
import edge_test as E               # noqa: E402
from pemu.bench import ModelBench   # noqa: E402

D = int(sys.argv[1]) if len(sys.argv) > 1 else 0
runs = E.capture(E.frame(E.sym_with(D, 3), gap=3000))
s = E.samples(runs)


class Mon:
    def __init__(self, b):
        self.b, self.n, self.prev, self.hits = b, 0, None, []

    def step(self, w):
        pc = self.b.core.engines[0].pc
        if pc == 128 and self.prev != 128:
            self.hits.append(self.n)
        self.prev = pc
        self.n += 1


A = rxcommon.load(os.path.join(HERE, "handin.py"), "h")
b = ModelBench()
m = b.monitor(Mon(b))


async def go():
    await A.setup(b)
    pb = rxcommon.Playback(s, 1 << 16).attach(b)
    m.n = 0
    pb.start(0)
    await b.run(len(s) + 100)

asyncio.run(go())
t, rises = 0, []
for lvl, n in runs:
    if lvl == 1:
        rises.append(t)
    t += n
print("trap at", m.hits, "last rise", rises[-1], "diff", [h - rises[-1] for h in m.hits])
