"""Examiner's scratch check (not used by the judge): decode the signal with
the real decoder and compare EVERY annotation class, in time order, with
all slot texts of every frame (expected() checks class ch0 only).
Run from the repository root: python3 stranger/tdm_audio/check_all.py"""
import os
import random
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, os.path.join(ROOT, "stranger", "kit"))
import rxcommon                                      # noqa: E402
from pemu import sigrok                              # noqa: E402

H = rxcommon.load(os.path.join(ROOT, "stranger", "tdm_audio", "hidden.py"), "h")
bad = 0
for s in range(int(sys.argv[1]) if len(sys.argv) > 1 else 40):
    msgs = H.messages(random.Random(f"m{s}"))
    for c in [None] + H.CORNERS:
        sig = H.stimulus(msgs, random.Random(f"t{s}{c}"), c)
        sig += [sig[-1]] * H.TAIL_CLOCKS
        res = sigrok.decode(H.DECODER, sig, H.CHANNELS, H.SAMPLERATE, H.OPTIONS, ())
        got = [d[1][0] for ss, es, n, k, d in sorted(res, key=lambda r: r[0]) if k == "ann"]
        if got != H.all_texts(msgs):
            bad += 1
            print("MISMATCH", s, c, got[:3], H.all_texts(msgs)[:3])
print("all-class check:", "OK" if not bad else f"{bad} bad")
