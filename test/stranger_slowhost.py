#!/usr/bin/env python3
"""Stranger tests, rule 8: an attempt on the model bench with every host access
slowed by PAD idle clocks, to see whether it depends on a fast host.

    python3 test/stranger_slowhost.py lfast flexray

Over SPI (SCK = clk/8, the manual's limit) a register write takes about 220
clocks; the judge's model bench takes 1."""
import asyncio, importlib.util, random, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import sigrok
from pemu.bench import ModelBench
spec = importlib.util.spec_from_file_location("j", os.path.join(ROOT, "stranger/judge.py")); j = importlib.util.module_from_spec(spec); spec.loader.exec_module(j)
class Slow(ModelBench):
    def __init__(self, pad): super().__init__(); self.pad = pad
    async def write(self, a, v):
        await self.run(self.pad); await super().write(a, v)
    async def read(self, a, pop=True):
        await self.run(self.pad); return await super().read(a, pop)
for proto in sys.argv[1:]:
    for pad in (0, 50, 100, 150, 216):
        spec = importlib.util.spec_from_file_location("a", os.path.join(ROOT, "stranger", proto, "attempt.py")); att = importlib.util.module_from_spec(spec); spec.loader.exec_module(att)
        b = Slow(pad); tr = b.monitor(sigrok.Trace(b))
        want = asyncio.run(att.scenario(b, random.Random(f"{proto}:{j.beacon_for(proto)}")))
        res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
        got = sigrok.texts(res, att.ANNOTATION)
        bad = [1 for ss, es, n, k, d in res if k == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
        print(proto, "host access +%d clocks:" % pad, "PASS" if got == want and not bad else "FAIL", f"{sum(g==w for g,w in zip(got,want))}/{len(want)} in place, {len(got)} decoded, {len(bad)} warnings, {b.cycles} clocks")
