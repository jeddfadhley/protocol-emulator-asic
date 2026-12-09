"""Scratch check (not used by the judge): run the attempt with other seeds and
summarise the non-bit annotations (resets, presence, overdrive)."""
import asyncio
import collections
import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu import sigrok                     # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

spec = importlib.util.spec_from_file_location("att", os.path.join(HERE, "attempt.py"))
att = importlib.util.module_from_spec(spec)
spec.loader.exec_module(att)
for seed in sys.argv[1:]:
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = list(asyncio.run(att.scenario(b, random.Random(seed))))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS, ())
    got = sigrok.texts(res, att.ANNOTATION)
    kinds = collections.Counter(d[0] + ":" + d[1][0] for ss, es, n, k, d in res
                                if k == "ann" and d[0] != "bit")
    print(seed, "PASS" if got == want else "FAIL", len(want), dict(kinds), flush=True)
