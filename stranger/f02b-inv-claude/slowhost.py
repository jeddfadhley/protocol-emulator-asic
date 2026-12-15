"""Run the hand-in with every host access slowed to ~N clocks (like SPI on
the RTL) and decode; also print the example frame's edges vs TASK.md.

    python3 stranger/f02b/slowhost.py [N]
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
sys.path.insert(0, HERE)
import txcommon                                   # noqa: E402
import decode                                     # noqa: E402
from pemu.bench import ModelBench                 # noqa: E402


class Rec:
    def __init__(self):
        self.s = []

    def step(self, wires):
        self.s.append(wires & 3)


class Slow(ModelBench):
    def __init__(self, n):
        super().__init__()
        self.n = n

    async def write(self, addr, value):
        for _ in range(self.n - 1):
            self._cycle()
        self._cycle(we=True, addr=addr, wdata=value)

    async def read(self, addr, pop=True):
        for _ in range(self.n - 3):
            self._cycle()
        return await super().read(addr, pop)


class H:
    MAX_CLOCKS, TAIL_CLOCKS = 16_000_000, 100_000

    def __init__(self, msgs):
        self.b = iter([12 * len(m) for m in msgs])

    def payload_bits(self, m):
        return next(self.b)


def edges_from(samples, start):
    e = {0: [], 1: []}
    for i in range(start + 1, len(samples)):
        d = samples[i] ^ samples[i - 1]
        for w in (0, 1):
            if d >> w & 1:
                e[w].append((i - start, samples[i] >> w & 1))
    return e


def run(msgs, n):
    b = Slow(n)
    rec = b.monitor(Rec())
    A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
    probs, log = asyncio.run(txcommon.run(b, H(msgs), A, msgs))
    start = txcommon.run.setup_end
    s = rec.s
    e = edges_from(s, start)
    got, errs, st = decode.decode(s[start], s[-1], e, len(s) - start)
    return probs, got, errs, st, e


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 220
    probs, got, errs, st, e = run([[100, 4000]], n)
    e0 = e[0][0][0]
    print("STB edges rel e0:", [i - e0 for i, _ in e[0]])
    print("DAT up rel e0:   ", [i - e0 for i, l in e[1] if l])
    allok = True
    for seed in range(4):
        rng = random.Random(100 + seed)
        msgs = [[rng.randint(0, 4095) for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(8, 16))]
        if seed == 0:
            msgs = [[4095] * 8] * 16
        probs, got, errs, st, _ = run(msgs, n)
        ok = not probs and not errs and got == msgs
        allok &= ok
        print(f"seed {seed}: {len(msgs)} msgs, probs {probs}, errs {errs[:3]}, match {got == msgs}, "
              f"T {min(st['T'])}..{max(st['T'])} W {min(st['W'])}..{max(st['W'])}")
    print("ALL PASS" if allok else "FAIL")


if __name__ == "__main__":
    main()
