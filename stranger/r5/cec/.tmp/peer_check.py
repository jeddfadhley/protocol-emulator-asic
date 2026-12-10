"""Scratch: the follower model, fed the initiator-only waveform, must give synth()."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import hidden as H  # noqa: E402

for seed in ["selftest-1", "selftest-2"]:
    msgs = H.messages(random.Random(seed))
    init = H._wave(msgs, follower=False)
    good = H.synth(msgs)
    for lag in (0, 1):
        dev = H.CecFollower()
        prev = 1
        out = []
        for v in init:
            seen = prev if lag else (v & 1)
            pull = dev.step(seen)
            w = v & ~pull & 1
            out.append(w)
            prev = w
        diff = [i for i in range(len(good)) if good[i] != out[i]]
        print(seed, "lag", lag, "diff samples", len(diff), diff[:4], "limits", H.limits(out, msgs)[:2])
