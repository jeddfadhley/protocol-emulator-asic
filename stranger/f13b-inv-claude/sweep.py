"""Sweep: many random signals (gen_signal.py) through the hand-in, judged
exactly as stranger/kit/run_receive.py does (same rxcommon.run, same limits).

    python3 stranger/f13b/sweep.py MODE SEEDS [--slow N]

MODE: spec    rate 0.97..1.03, +-2 jitter, DAT midway, gaps >= 300 f
      corners rate 0.97 or 1.03 exactly, gaps at the minimum
      flips   as spec, plus one flipped bit in ~60 % of codewords
      dat     DAT changes anywhere >= 11 from CLK edges, DAT noise in gaps
      stress  CLK spacing uniform 38..62 (the receiver's limits), gaps >= 155
"""
import argparse
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
import gen_signal as G                     # noqa: E402
import run_receive as RR                   # noqa: E402  (puts sw/ on the path)
import rxcommon                            # noqa: E402
from pemu.bench import ModelBench          # noqa: E402


def one(mode, seed, slow):
    rng = random.Random(seed * 7919 + hash(mode) % 1000)
    msgs = G.random_msgs(rng, rng.randint(8, 16))
    kw = {}
    if mode == "corners":
        kw = dict(rate=rng.choice([0.97, 1.03]), gap_min=300)
    elif mode == "flips":
        kw = dict(flips=True)
    elif mode == "dat":
        kw = dict(dat_anywhere=True, flips=rng.random() < 0.5)
    elif mode == "stress":
        kw = dict(spacing=(38, 62), jitter=0, gap_min=155, dat_anywhere=True)
    samples = G.build(msgs, rng, **kw)
    if mode == "corners":   # all gaps at the sender's minimum
        pass
    assert G.reference_decode(samples) == msgs
    vals = [c << 16 | d << 17 for c, d in samples]
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = RR.SlowBench(slow) if slow else ModelBench()
    w = sum(len(m) + 4 for m in msgs)
    got, rep = asyncio.run(rxcommon.run(b, vals, 3 << 16, A, len(msgs),
                                        4 * w + 64, w + 16, 1000))
    ok = got == msgs and not rep["problems"]
    return ok, got, msgs, rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode")
    ap.add_argument("seeds", type=int)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--slow", type=int, default=0)
    a = ap.parse_args()
    bad = 0
    for s in range(a.first, a.first + a.seeds):
        ok, got, msgs, rep = one(a.mode, s, a.slow)
        if not ok:
            bad += 1
            print(f"FAIL seed {s}: {rep['problems']}\n  got  {got}\n  want {msgs}")
    print(f"{a.mode}: {a.seeds - bad} of {a.seeds} pass")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
