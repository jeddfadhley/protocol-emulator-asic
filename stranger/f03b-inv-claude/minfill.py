"""Shortest high run (fill) the firmware times correctly: symbol 4 of the
worked example (s=3) with low L and fill H, for L + H inside 186..214.
Also the shortest low after a fill.  python3 stranger/f03b/minfill.py"""
import asyncio

import edge_test as E

for L, H in [(170, 16), (170, 18), (170, 20), (170, 22), (170, 24), (170, 26), (165, 28)]:
    runs = E.capture(E.frame(E.S1, {4: (L, H)}), E.frame(E.S2))
    got, _ = asyncio.run(E.play(runs, 2))
    print(f"s=3 low {L} fill {H}: {'ok' if got == [E.M1, E.M2] else 'WRONG ' + str(got)}")
for L, H in [(33, 153), (33, 181)]:
    runs = E.capture(E.frame(E.S1, {3: (L, H)}), E.frame(E.S2))
    got, _ = asyncio.run(E.play(runs, 2))
    print(f"s=0 low {L} fill {H}: {'ok' if got == [E.M1, E.M2] else 'WRONG ' + str(got)}")
