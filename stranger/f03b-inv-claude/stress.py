"""Stress over the receiver's whole windows (wider than any sender inside
the tolerance): every symbol low drawn uniformly in its window, every
period in 186..214, START low in 372..428, START high in 88..112, GAP in
600..3000 (sometimes exactly 600), idle lead 1..5000.  Checks each capture
with gen.decode() and plays it into the hand-in on the model.

    python3 stranger/f03b/stress.py FIRSTSEED LASTSEED
"""
import asyncio
import random
import sys

import edge_test as E
import gen


def capture(rng):
    msgs = gen.random_msgs(rng, rng.randint(8, 16))
    runs = [(1, rng.randint(1, 5000))]
    for m in msgs:
        runs += [(0, rng.randint(372, 428)), (1, rng.randint(88, 112))]
        syms = gen.symbols(m)
        for j, d in enumerate(syms):
            a, b = gen.WINDOWS[d]
            L = rng.randint(a, b)
            if j < len(syms) - 1:
                H = rng.randint(186, 214) - L
            else:
                H = 600 if rng.random() < 0.2 else rng.randint(600, 3000)
            runs += [(0, L), (1, H)]
    runs[-1] = (1, runs[-1][1] + rng.randint(0, 2000))
    return msgs, runs


bad = 0
for seed in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
    msgs, runs = capture(random.Random(seed))
    assert gen.decode(runs) == msgs
    got, probs = asyncio.run(E.play(runs, len(msgs)))
    ok = got == msgs and not probs
    bad += not ok
    print(f"seed {seed}: {'ok' if ok else 'FAIL'} {len(msgs)} messages"
          + ("" if ok else f" got {got} {probs}"), flush=True)
print("stress failures:", bad)
