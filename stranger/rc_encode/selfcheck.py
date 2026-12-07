"""Extra self-check (not used by the judge): several seeds, and also the
key-bit class 'code-word-data' and that no bit decodes as 'U'."""
import asyncio, importlib.util, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu import sigrok
from pemu.bench import ModelBench
spec = importlib.util.spec_from_file_location("att", os.path.join(HERE, "attempt.py"))
att = importlib.util.module_from_spec(spec); spec.loader.exec_module(att)
ok = True
for seed in range(int(sys.argv[1]) if len(sys.argv) > 1 else 20):
    b = ModelBench(); tr = b.monitor(sigrok.Trace(b))
    frames = asyncio.run(att.run(b, random.Random(seed)))
    res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS, ())
    a = sigrok.texts(res, "code-word-addr"); k = sigrok.texts(res, "code-word-data")
    u = sigrok.texts(res, "bit-U")
    good = (a == [att.addr_text(x) for x, _ in frames] and
            k == [att.key_text(y) for _, y in frames] and not u)
    ok &= good
    print(seed, "ok" if good else ("BAD", a[:2], k[:2], len(u)))
print("ALL OK" if ok else "FAILURES")
