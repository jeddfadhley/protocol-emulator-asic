import os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
import rxcommon
from pemu import sigrok
H = rxcommon.load(os.path.join(HERE, "hidden.py"), "h")
bad = 0
for seed in ["selftest-1", "selftest-2", "selftest-3", "a", "b", "c", "d"]:
    msgs = H.messages(random.Random(seed))
    for corner in [None] + H.CORNERS:
        sig = H.stimulus(msgs, random.Random(seed + str(corner)), corner)
        sig += [sig[-1]] * H.TAIL_CLOCKS
        res = sigrok.decode(H.DECODER, sig, H.CHANNELS, H.SAMPLERATE, H.OPTIONS, ())
        T = lambda a: sigrok.texts(res, a)
        want = {
            "id": ["Frame ID: %d" % m["id"] for m in msgs],
            "cycle": ["Cycle: %d" % m["cycle"] for m in msgs],
            "length": ["Payload length: %d" % (len(m["data"]) // 2) for m in msgs],
            "ppi": ["Payload preamble indicator: %d" % m["ppi"] for m in msgs],
            "null-frame": ["Null frame indicator: %s" % ("data frame" if m["nfi"] else "null frame") for m in msgs],
            "sync-frame": ["Sync frame indicator: %d" % m["sync"] for m in msgs],
            "startup-frame": ["Startup frame indicator: %d" % m["startup"] for m in msgs],
            "reserved-bit": ["Reserved bit: 0"] * len(msgs),
            "cid": ["Channel idle delimiter"] * len(msgs),
            "dts": ["Dynamic trailing sequence"] * sum(H._is_dynamic(m) for m in msgs),
            "cas": [], "warning": [],
            "data-byte": H.expected(msgs),
        }
        for k, w in want.items():
            if T(k) != w:
                bad += 1; print("BAD", seed, corner, k, T(k)[:3], w[:3])
        for k in ("header-crc", "frame-crc"):
            t = T(k)
            if len(t) != len(msgs) or not all(x.endswith("(OK)") for x in t):
                bad += 1; print("BAD", seed, corner, k, t[:3])
    print(seed, len(msgs), [ (m["id"], len(m["data"])) for m in msgs])
print("ALL OK" if not bad else "FAILURES %d" % bad)
