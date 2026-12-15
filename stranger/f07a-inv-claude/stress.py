"""Random messages through the hand-in on the model, with run_tx.py's own
harness (txcommon.run, the judge's host-word rule), decoded by check.py.
SLOW=k adds k idle clocks to every host access (like SPI on the RTL).
Usage: python3 stress.py SEED COUNT [SLOW]"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import txcommon                       # noqa: E402
from pemu.bench import ModelBench     # noqa: E402
import check                          # noqa: E402


class Rec:
    def __init__(self, b):
        self.b, self.ch, self.last, self.n = b, [], None, 0

    def step(self, w):
        v = w & 3
        if v != self.last:
            self.ch.append((self.n, v))
            self.last = v
        self.n += 1


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 16_000_000, 100_000

    def __init__(self, msgs):
        self.it = iter([8 * len(m) for m in msgs])

    def payload_bits(self, m):
        return next(self.it)


def one(msgs, slow):
    b = ModelBench()
    if slow:
        w0, r0 = b.write, b.read

        async def w(a, v):
            await b.run(slow)
            await w0(a, v)

        async def r(a, pop=True):
            await b.run(slow)
            return await r0(a, pop)
        b.write, b.read = w, r
    rec = b.monitor(Rec(b))
    A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
    probs, log = asyncio.run(txcommon.run(b, H(msgs), A, msgs))
    start = txcommon.run.setup_end
    path = os.path.join(HERE, "_stress_trace.txt")
    with open(path, "w") as f:
        for n, v in rec.ch:
            f.write(f"{n} {v:06x}\n")
    first, last, edges = check.edges_from_trace(path, start)
    errs, warns = [], []
    got, ev = check.decode(first, last, edges, errs, warns)
    ok = got == msgs and not errs and not warns and not probs
    if not ok:
        print("FAIL", probs, errs[:5], warns[:5], got[:3], msgs[:3])
    return ok, b.cycles


def main():
    seed, count = int(sys.argv[1]), int(sys.argv[2])
    slow = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    rng = random.Random(seed)
    bad = 0
    for k in range(count):
        nm = rng.randint(8, 16)
        msgs = []
        for _ in range(nm):
            n = rng.choice([1, 2, 3, 15, 16, rng.randint(1, 16)])
            kind = rng.random()
            if kind < 0.1:
                msgs.append([0] * n)
            elif kind < 0.2:
                msgs.append([255] * n)
            else:
                msgs.append([rng.randint(0, 255) for _ in range(n)])
        ok, cyc = one(msgs, slow)
        bad += not ok
    print(f"seed {seed}: {count} runs, {bad} failed, slow={slow}, last run {cyc} clocks")


if __name__ == "__main__":
    main()
