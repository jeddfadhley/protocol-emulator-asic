"""Scratch self-check (not used by the judge): runs the attempt for many
seeds and compares more decoder fields than the judge does (CRC against an
independent CRC-15, DLC, full IDs, ACK, EOF) and the edge timing.
Run from the repository root: python3 stranger/can/check_local.py 0 20"""
import asyncio
import importlib.util
import random
import sys

sys.path.insert(0, "sw")
from pemu import sigrok                      # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

spec = importlib.util.spec_from_file_location("att", "stranger/can/attempt.py")
att = importlib.util.module_from_spec(spec)
spec.loader.exec_module(att)


def crc15(bits):
    c = 0
    for b in bits:
        fb = ((c >> 14) & 1) ^ b
        c = (c << 1) & 0x7FFF
        if fb:
            c ^= 0x4599
    return c


bad = 0
for seed in range(int(sys.argv[1]), int(sys.argv[2])):
    rng = random.Random(f"can:{seed}")
    r2 = random.Random(f"can:{seed}")
    frames = [att.random_frame(r2) for _ in range(att.N_FRAMES)]
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = asyncio.run(att.scenario(b, rng))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS)
    T = lambda c: sigrok.texts(res, c)
    warns = [d for *_, k, d in res if k == "ann" and ("warn" in d[0] or "error" in d[0])]
    exp_crc = ["CRC-15 sequence: 0x%04x" % crc15(att.frame_bits(i, e, d)) for e, i, d in frames]
    exp_dlc = ["Data length code: %d" % len(d) for e, i, d in frames]
    exp_fid = ["Full Identifier: %d (0x%x)" % (i, i) for e, i, d in frames if e]
    s = [(v >> att.PIN) & 1 for v in tr.samples]
    edges = [k for k in range(1, len(s)) if s[k] != s[k - 1]]
    # inside a frame (gaps under 11 bits; longer gaps are bus idle before a SOF)
    off = {(edges[k] - edges[k - 1]) % 100 for k in range(1, len(edges))
           if edges[k] - edges[k - 1] < 1100}
    checks = dict(data=T("data") == want, crc=T("crc-sequence") == exp_crc,
                  dlc=T("dlc") == exp_dlc, fid=T("full-id") == exp_fid,
                  ack=T("ack-slot") == ["ACK slot: ACK"] * len(frames),
                  eof=len(T("eof")) == len(frames), nowarn=not warns, timing=off <= {0})
    ok = all(checks.values())
    bad += not ok
    print(seed, "OK" if ok else f"BAD {checks} {warns[:3]}", len(want), "bytes,",
          len(T("stuff-bit")), "stuff bits,", sum(e for e, _, _ in frames), "extended")
print("bad seeds:", bad)
