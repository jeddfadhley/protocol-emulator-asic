"""Many messages on the model, through the judge's glue (host rule), with the
host at model speed and at SPI speed (idle clocks before each access).
Run from the repository top: python3 stranger/f11b/selftest.py"""
import asyncio
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(TOP, "sw"), os.path.join(TOP, "stranger", "kit"), HERE]
import txcommon                                 # noqa: E402
from pemu.bench import ModelBench               # noqa: E402
from check import decode, edges_of              # noqa: E402


class SlowBench(ModelBench):
    slow = 0

    async def write(self, a, v):
        await ModelBench.run(self, self.slow)
        return await super().write(a, v)

    async def read(self, a, pop=True):
        await ModelBench.run(self, self.slow)
        return await super().read(a, pop)


class Rec:
    def __init__(self):
        self.c, self.last, self.n = [], None, 0

    def step(self, w):
        if w & 3 != self.last:
            self.last = w & 3
            self.c.append((self.n, w & 3))
        self.n += 1


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 16_000_000, 100_000
    payload_bits = staticmethod(lambda m: 8 * len(m["data"]))


def one(msgs, slow):
    b = SlowBench()
    b.slow = slow
    r = b.monitor(Rec())
    A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
    p, _ = asyncio.run(txcommon.run(b, H, A, msgs))
    assert not p, p
    init, E = edges_of(r.c, txcommon.run.setup_end)
    got = decode(init, E, 100)
    assert got == msgs, (got, msgs)
    left = b.cycles - txcommon.run.setup_end - E[-1][0]
    print(f"slow={slow}: {len(msgs)} messages, {len(E)} edges, {b.cycles} clocks, "
          f"{left} idle at the end: OK", flush=True)


rnd = random.Random(5)


def rb(n):
    return {"data": [rnd.randrange(256) for _ in range(n)]}


tests = [[rb(n) for n in range(16)],
         [{"data": []}] * 12 + [rb(15)] * 2 + [{"data": []}] * 2,
         [{"data": [v] * n} for n in (15, 14, 1, 2) for v in (0, 255)] + [{"data": [167]}]]
tests += [[rb(rnd.randrange(16)) for _ in range(rnd.randint(8, 16))] for _ in range(4)]
cases = [(t, slow) for t in tests for slow in (0, 220, 300)]


def child(k):
    r = subprocess.run([sys.executable, os.path.abspath(__file__), str(k)],
                       capture_output=True, text=True)
    print(r.stdout + r.stderr, end="", flush=True)
    return r.returncode


if len(sys.argv) > 1:                           # one case
    one(*cases[int(sys.argv[1])])
else:                                           # all, on half the cores
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as ex:
        bad = sum(1 for c in ex.map(child, range(len(cases))) if c)
    print(f"{len(cases) - bad} of {len(cases)} cases OK")
    sys.exit(bool(bad))
