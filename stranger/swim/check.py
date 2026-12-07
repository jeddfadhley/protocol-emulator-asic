"""Self-check, NOT the judge: runs attempt.py exactly as stranger/judge.py
does, but hands the trace to the stand-in decoder host with metadata()
called before start(), the order sigrok-cli uses (samplerate first, then
srd_session_start). The SWIM decoder reads self.samplerate in start(), so
the judge's stand-in (start() first, sw/pemu/sigrok.py _instance) crashes
on it before seeing any trace. Nothing in sw/ or the judge is modified:
this script builds the decoder instance itself.

    python3 stranger/swim/check.py [seed ...]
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


def decode(pd_id, samples, channels, samplerate, options):
    cls = sigrok._load(pd_id)
    inst = cls()
    sink = []
    inst._srd_outputs, inst._srd_sink, inst._srd_stacked = [], sink, []
    inst.options = {o["id"]: o["default"] for o in getattr(cls, "options", ())}
    inst.options.update(options)
    inst.samplenum, inst.matched = 0, None
    inst.metadata(sigrok.SRD_CONF_SAMPLERATE, int(samplerate))   # first, as sigrok-cli
    inst.start()
    ids = [c["id"] for c in cls.channels]
    inst._srd_map = [channels.get(i) for i in ids]
    inst._srd_samples, inst._srd_cur, inst._srd_old = samples, 0, 0
    inst._srd_had_conds, inst._srd_started = False, False
    try:
        inst.decode()
    except (sigrok._Done, EOFError):
        pass
    anns = cls.annotations
    out = [(ss, es, pd_id, "ann", (anns[d[0]][0], list(d[1])))
           for ss, es, kind, d in sink if kind == sigrok.OUTPUT_ANN]
    out.sort(key=lambda r: (r[0], r[1]))
    return out


def run(seed, verbose=False):
    spec = importlib.util.spec_from_file_location("attempt_swim", os.path.join(HERE, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    rng = random.Random(seed)
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = list(asyncio.run(att.scenario(b, rng)))
    res = decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE, att.OPTIONS)
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [r for r in res if "warn" in r[4][0].lower() or "error" in r[4][0].lower()]
    ok = got == want and not bad
    print(f"seed {seed!r}: {'PASS' if ok else 'FAIL'}  ({b.cycles} clocks, {len(want)} frames)")
    if verbose or not ok:
        for name in ("enterseq", "cmd", "bytes", "address", "data-write", "nack"):
            print(f"  {name}:", sigrok.texts(res, name))
    if not ok:
        print("  expected:", want)
        print("  decoded: ", got)
    return ok


if __name__ == "__main__":
    seeds = sys.argv[1:] or ["swim:dry-run"]
    oks = [run(s, verbose=(i == 0)) for i, s in enumerate(seeds)]
    sys.exit(0 if all(oks) else 1)
