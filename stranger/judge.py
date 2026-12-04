"""The stranger test's judge.

    python3 stranger/judge.py <protocol>        # e.g. ir_rc5

Runs stranger/<protocol>/attempt.py on the reference model, records every
pin on every clock, and hands the trace to sigrok's decoder for that
protocol (unmodified, pinned commit: see sw/pemu/sigrok.py). The attempt
file must define:

    DECODER   = "ir_rc5"              # the sigrok decoder id
    CHANNELS  = {"ir": 8}             # decoder channel -> trace bit
                                      # (0-15 pins, 16-23 ui_in from devices)
    OPTIONS   = {...}                 # decoder options (may be empty)
    SAMPLERATE = 50e6                 # samples (clocks) per second
    ANNOTATION = "fields"             # the annotation class that carries
                                      # the messages
    async def scenario(bench, rng):   # sends messages made from rng;
        ...                           # returns the texts the decoder must show

The judge passes the random generator, so the attempt cannot pick easy
messages. The verdict is PASS only if the decoder's texts of that class
equal the returned list exactly and no annotation's name contains
"warning" or "error".
"""
import asyncio
import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sw"))
from pemu import sigrok                     # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

BEACON_FILE = os.path.join(HERE, "beacon.txt")


def judge(proto):
    path = os.path.join(HERE, proto, "attempt.py")
    spec = importlib.util.spec_from_file_location(f"attempt_{proto}", path)
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    beacon = open(BEACON_FILE).read().split()[0] if os.path.exists(BEACON_FILE) else "dry-run"
    rng = random.Random(f"{proto}:{beacon}")
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = asyncio.run(att.scenario(b, rng))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                        getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [(ss, d[0], d[1][0]) for ss, es, name, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    ok = got == list(want) and not bad
    print(f"{proto}: {'PASS' if ok else 'FAIL'}  ({b.cycles} clocks, decoder {att.DECODER})")
    if not ok:
        print("  expected:", list(want)[:20])
        print("  decoded: ", got[:20])
        if bad:
            print("  problems:", bad[:10])
    return ok


if __name__ == "__main__":
    sys.exit(0 if all([judge(p) for p in sys.argv[1:]]) else 1)
