"""The decoder samples an idle line every 1024 clocks after the last fall
(first at +128). Put the next START fall within a few clocks of such a
sample (gap after a symbol of low 80: fall-to-fall = G + 80) and check the
START low edges 371/372/428/429.   python3 race_test.py"""
import asyncio

import edge_test as E

bad = 0
for m in (1, 2, 5):
    for delta in range(-5, 6):
        G = 128 + 1024 * m + delta - 80
        for L in (371, 372, 428, 429):
            runs = E.capture(E.frame(E.S1, gap=G), E.frame(E.S2, start=(L, 100)))
            got, probs = asyncio.run(E.play(runs, 2))
            ok = (got == [E.M1, E.M2]) == (372 <= L <= 428) and not probs
            bad += not ok
            if not ok:
                print("FAIL m", m, "delta", delta, "gap", G, "START low", L, got, flush=True)
print("race failures:", bad)
