"""Batch tests of the hand-in on the model (same host rule as run_receive.py).

    python3 tests.py random N [--slow S]   N random captures (rate, jitter, gaps)
    python3 tests.py corners               window edges and framing errors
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
import rxcommon  # noqa: E402
import gen  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402


class SlowBench(ModelBench):
    def __init__(self, pad):
        super().__init__()
        self.pad = pad

    async def write(self, addr, value):
        for _ in range(self.pad):
            self._cycle()
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        for _ in range(self.pad):
            self._cycle()
        return await super().read(addr, pop)


def samples(changes):
    s = []
    for (c0, v), (c1, _) in zip(changes, changes[1:]):
        s += [v] * (c1 - c0)
    return s


def run(changes, msgs, slow=0):
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin_t")
    b = SlowBench(slow) if slow else ModelBench()
    w = sum(len(m) + 4 for m in msgs) or 1
    got, rep = asyncio.run(rxcommon.run(b, samples(changes), 3 << 16, A, len(msgs),
                                        4 * w + 64, w + 16))
    return got, rep


def random_tests(n, slow):
    bad = 0
    for seed in range(n):
        rng = random.Random(1000 + seed)
        k = rng.randint(8, 16)
        msgs = gen.random_msgs(rng, k)
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        changes = gen.build([gen.bursts(m) for m in msgs], rng, rate, 2,
                            gap=rng.choice([None, 1000, 1000 * 1.0]))
        got, rep = run(changes, msgs, slow)
        ok = got == msgs and not rep["problems"]
        bad += not ok
        print(f"seed {seed}: rate {rate:.4f} {k} msgs: {'ok' if ok else 'FAIL'} "
              f"reads {rep['reads']}/{rep['read_limit']} {rep['problems']}")
        if not ok:
            print("  got ", got)
            print("  want", msgs)
    print(f"{n - bad} of {n} passed")


def corner_tests():
    """Each case: one capture of [good, case, good]; the case's message must
    appear iff it is valid by the spec's windows. Timing exact (no jitter,
    rate 1), one duration changed."""
    good = [12, 200]
    cases = []

    def case(name, valid, **kw):
        cases.append((name, valid, kw))
    # CLK high 40..60
    for hi, v in ((39, 0), (40, 1), (60, 1), (61, 0)):
        case(f"high {hi}", v, hi=hi)
    for lo, v in ((39, 0), (40, 1), (60, 1), (61, 0)):
        case(f"low in burst {lo}", v, lo=lo)
    for g, v in ((159, 0), (160, 1), (240, 1), (241, 0)):
        case(f"gap between bursts {g}", v, bgap=g)
    results = []
    for name, valid, kw in cases:
        rng = random.Random(5)
        groups = [gen.bursts(good), gen.bursts([1, 2, 3]), gen.bursts(good)]
        ch = gen.build(groups, rng, 1.0, 0, gap=1000, **kw)
        # all durations changed together; valid only if the window allows it
        got, rep = run(ch, [good, [1, 2, 3], good] if valid else [])
        exp = [good, [1, 2, 3], good] if valid else []
        ok = got == exp
        results.append(ok)
        print(f"{name:28s} expect {'valid' if valid else 'rejected'}: {'ok' if ok else 'FAIL ' + str(got)}")
    # message gap: 599 joins the groups into one bad group, 600 separates
    for g, v in ((599, 0), (600, 1)):
        rng = random.Random(5)
        ch = gen.build([gen.bursts(good), gen.bursts(good)], rng, 1.0, 0, gap=g)
        got, _ = run(ch, [good, good] if v else [])
        ok = got == ([good, good] if v else [])
        results.append(ok)
        print(f"{'message gap ' + str(g):28s} expect {'valid' if v else 'rejected'}: {'ok' if ok else 'FAIL ' + str(got)}")
    # framing errors (each alone in the capture, between two good messages)
    def framed(name, bl):
        rng = random.Random(5)
        ch = gen.build([gen.bursts(good), bl, gen.bursts(good)], rng, 1.0, 0, gap=1000)
        got, _ = run(ch, [good, good])
        ok = got == [good, good]
        results.append(ok)
        print(f"{name:28s} expect rejected: {'ok' if ok else 'FAIL ' + str(got)}")
    b = gen.bursts([12, 200])
    framed("bad check byte", b[:-2] + [(b[-2][0], 1 - b[-2][1])] + b[-1:])
    framed("no start marker", b[1:])
    framed("start (5,0)", [(5, 0)] + b[1:])
    framed("no end marker", b[:-1])
    framed("end (5,1)", b[:-1] + [(5, 1)])
    framed("6-pulse burst", b[:3] + [(6, 0)] + b[3:])
    framed("5-burst inside", b[:3] + [(5, 0)] + b[3:])
    framed("only a start marker", b[:1])
    framed("one symbol too many", b[:-1] + [(1, 0)] + b[-1:])
    framed("one symbol too few", b[:-2] + b[-1:])
    framed("K = 1 (check only)", [(5, 1)] + [((v >> 1) + 1, v & 1) for v in
                                             [2, 6, 4]] + [(5, 0)])     # 0x5A = 010 110 100
    # padding: [1] -> bytes 01 5A^... ; make a 1-byte message and flip a pad bit
    m = [7]
    bb = gen.bursts(m)                  # 16 bits + 2 pad bits: last symbol has 2 pads
    n, d = bb[-2]
    framed("nonzero padding", bb[:-2] + [(n, 1 - d)] + bb[-1:]) if d == 0 else None
    # K = 17 (16 message bytes)
    framed("16 message bytes", gen.bursts(list(range(16))))
    print(f"{sum(results)} of {len(results)} corner checks ok")


if __name__ == "__main__":
    if sys.argv[1] == "random":
        slow = int(sys.argv[sys.argv.index("--slow") + 1]) if "--slow" in sys.argv else 0
        random_tests(int(sys.argv[2]), slow)
    else:
        corner_tests()
