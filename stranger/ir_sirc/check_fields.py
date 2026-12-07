"""Self-check beyond the judge: run attempt.py with a given seed and compare
every field class (command, address, extended) and check for warnings.

    python3 stranger/ir_sirc/check_fields.py SEED
"""
import asyncio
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

seed = sys.argv[1] if len(sys.argv) > 1 else "x"
b = ModelBench()
tr = b.monitor(sigrok.Trace(b))
asyncio.run(att.scenario(b, random.Random(f"ir_sirc:{seed}")))
res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS, ())
got = [(d[0], d[1][0]) for ss, es, name, kind, d in res
       if kind == "ann" and d[0] in ("command", "address", "extended")]
bad = [d for ss, es, name, kind, d in res
       if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
ok = got == att.EXPECTED_FIELDS and not bad
print(f"seed {seed}: {'OK' if ok else 'MISMATCH'}  {len(got)} fields, {b.cycles} clocks")
if not ok:
    print(" want", att.EXPECTED_FIELDS)
    print(" got ", got)
    print(" bad ", bad)
