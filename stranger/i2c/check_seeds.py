"""Scratch: run the attempt with many seeds and show the decoder's view.
python3 stranger/i2c/check_seeds.py N   (from the repository root)"""
import asyncio
import collections
import importlib.util
import os
import random
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import sigrok                     # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

spec = importlib.util.spec_from_file_location(
    "att", os.path.join(ROOT, "stranger", "i2c", "attempt.py"))
att = importlib.util.module_from_spec(spec)
spec.loader.exec_module(att)
fails = 0
for seed in range(int(sys.argv[1])):
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = asyncio.run(att.scenario(b, random.Random(f"i2c:{seed}")))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS)
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [d for ss, es, n, k, d in res if k == "ann" and ("warn" in d[0] or "error" in d[0])]
    ok = got == want and not bad
    fails += not ok
    if seed == 0 or not ok:
        print(seed, ok, dict(collections.Counter(d[0] for ss, es, n, k, d in res if k == "ann")))
        print([d[1][0] for ss, es, n, k, d in res if k == "ann" and d[0] != "bit"][:40])
        tgt = b.gpio_devs[0]
        print("target", hex(tgt.address), tgt.log[:20])
print("fails", fails)
