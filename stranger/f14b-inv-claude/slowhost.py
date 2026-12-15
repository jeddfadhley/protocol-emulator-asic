"""Run the hand-in like run_tx.py but with every host access taking ~220
clocks (as over SPI on the RTL), then decode with check.py."""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import txcommon  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402
import check  # noqa: E402

DELAY = int(sys.argv[2]) if len(sys.argv) > 2 else 220


class Slow(ModelBench):
    async def write(self, addr, value):
        await self.run(DELAY - 1)
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        await self.run(DELAY - 3)
        return await super().read(addr, pop)


class Rec:
    def __init__(self, b):
        self.b, self.v = b, []

    def step(self, wires):
        self.v.append(wires & 3)


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 16_000_000, 100_000

    def __init__(self, items):
        self.bits = iter(int(i["bits"]) for i in items)

    def payload_bits(self, m):
        return next(self.bits)


items = json.load(open(sys.argv[1]))
A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
b = Slow()
rec = b.monitor(Rec(b))
problems, log = asyncio.run(txcommon.run(b, H(items), A, [i["msg"] for i in items]))
print("problems:", problems or "none", "| writes:", [u for _, u, _ in log])
s = rec.v[txcommon.run.setup_end:]
runs = []
for x in s:
    if runs and runs[-1][0] == x:
        runs[-1][1] += 1
    else:
        runs.append([x, 1])
msgs, errs, stats = check.decode([tuple(r) for r in runs])
for k, v in sorted(stats.items()):
    print(f"{k:6s} n={len(v):5d} min={min(v)} max={max(v)}")
print("errors:", errs or "none")
want = [i["msg"] for i in items]
print("PASS" if not errs and msgs == want and not problems else "FAIL")
