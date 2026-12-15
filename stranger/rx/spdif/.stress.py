import sys, random
sys.path.insert(0, "sw"); sys.path.insert(0, "stranger/kit")
import rxcommon
from pemu import sigrok
H = rxcommon.load("stranger/spdif/hidden.py", "h")
bad = 0
for s in range(300):
    msgs = H.messages(random.Random(f"m{s}"))
    corner = [None, None, None, "fast", "slow"][s % 5]
    sig = H.stimulus(msgs, random.Random(f"t{s}"), corner)
    res = sigrok.decode("spdif", sig + [0]*10000, H.CHANNELS, H.SAMPLERATE)
    t = lambda a: sigrok.texts(res, a)
    sfs = [m[c] for m in msgs for c in ("ch1", "ch2")][1:]
    ok = (t("sample") == H.expected(msgs)
          and t("validity") == ["E" if f["v"] else "V" for f in sfs]
          and t("subcode") == ["S: %d" % f["u"] for f in sfs]
          and t("chan_stat") == ["C: %d" % f["c"] for f in sfs]
          and len(t("parity")) == len(sfs)
          and all(x in ("Preamble W", "Preamble M") for x in t("preamble")))
    if not ok:
        bad += 1; print("BAD", s, corner)
print("bad", bad, "of 300; preambles e.g.", t("preamble")[:3], t("bitrate"))
