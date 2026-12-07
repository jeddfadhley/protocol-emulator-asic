"""Self-check: run attempt.py with many rng seeds on the model + stand-in decoder,
and print the run lengths (clocks) of the keyed line for the first seed.
    python3 stranger/morse/seeds_check.py"""
import asyncio, collections, importlib.util, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu import sigrok                    # noqa: E402
from pemu.bench import ModelBench          # noqa: E402
spec = importlib.util.spec_from_file_location("att", os.path.join(HERE, "attempt.py"))
att = importlib.util.module_from_spec(spec); spec.loader.exec_module(att)
fails = 0
for s in range(int(sys.argv[1]) if len(sys.argv) > 1 else 60):
    b = ModelBench(); tr = b.monitor(sigrok.Trace(b))
    want = asyncio.run(att.scenario(b, random.Random(f"seed{s}")))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS)
    got = sigrok.texts(res, att.ANNOTATION)
    if got != want:
        fails += 1; print(s, want, got)
    if s == 0:
        bits = [(x >> att.PIN) & 1 for x in tr.samples]
        runs = collections.Counter(); prev = bits[0]; n = 0
        for v in bits:
            if v == prev: n += 1
            else: runs[(prev, n)] += 1; prev, n = v, 1
        print(sorted(runs.items()), "tail", (prev, n))
print("fails", fails)
