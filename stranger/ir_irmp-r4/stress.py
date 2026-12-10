"""Scratch check (not used by the judge): run the attempt with chosen and
random messages and decode with the judge's stand-in."""
import asyncio, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, HERE)
from pemu import sigrok
from pemu.bench import ModelBench
import attempt


class Fixed:
    def __init__(self, vals):
        self.vals = list(vals)

    def randrange(self, n):
        return self.vals.pop(0) % n


def run(rng):
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = asyncio.run(attempt.scenario(b, rng))
    res = sigrok.decode(attempt.DECODER, tr.samples, attempt.CHANNELS, attempt.SAMPLERATE,
                        attempt.OPTIONS)
    got = sigrok.texts(res, attempt.ANNOTATION)
    bad = [d[0] for *_, kind, d in res if kind == "ann" and ("warn" in d[0] or "error" in d[0])]
    print("PASS" if got == want and not bad else "FAIL")
    if got != want:
        print(" want", want)
        print(" got ", got)


edge = [0x87EE, 0x12, 0, 0, 0xFFFF, 0xFF, 0xFFFF, 0xFF, 0x00FF, 0x5A,
        0x00FF, 0x5A, 0xAA55, 0xC3, 0x1234, 0x56, 0x87EE, 0xEE]
run(Fixed(edge))
for s in sys.argv[1:]:
    run(random.Random(s))
