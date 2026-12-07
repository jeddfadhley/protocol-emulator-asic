"""Judge the swim attempt with the decoder started the way libsigrokdecode
starts it: metadata(SAMPLERATE) first, then start().

    python3 stranger/swim/verify.py [seed ...] [--export OUTDIR]

Why: sw/pemu/sigrok.py (the stand-in) calls start() before metadata(), and
the swim decoder reads self.samplerate in start() without setting it in
__init__, so under the stand-in it raises AttributeError before decoding a
single sample (whatever the trace). This script changes nothing on disk: it
builds the decoder instance itself in the other order and otherwise uses the
stand-in's own decode loop, the judge's rng seeding (no seed = the judge's
"swim:<beacon>" seed) and the judge's PASS rule. --export writes the trace as
a sigrok session (OUTDIR/swim.sr) and a manifest for
`python3 -m pemu.sigrok_cli compare OUTDIR/manifest.json`, the real
sigrok-cli judge (not installed on this machine).
"""
import asyncio
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import sigrok, sigrok_cli          # noqa: E402
from pemu.bench import ModelBench           # noqa: E402


def instance_lsrd_order(pd_id, options, sink, samplerate):
    cls = sigrok._load(pd_id)
    inst = cls()
    inst._srd_outputs, inst._srd_sink, inst._srd_stacked = [], sink, []
    inst.options = {o["id"]: o["default"] for o in getattr(cls, "options", ())}
    inst.options.update(options or {})
    inst.samplenum, inst.matched = 0, None
    inst._srd_samples = None
    inst.annotations_list = getattr(cls, "annotations", ())
    inst.metadata(sigrok.SRD_CONF_SAMPLERATE, int(samplerate))
    inst.start()
    return inst


def run(seed, export=None):
    spec = importlib.util.spec_from_file_location("attempt_swim", os.path.join(HERE, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    want = list(asyncio.run(att.scenario(b, random.Random(seed))))
    saved, sigrok._instance = sigrok._instance, instance_lsrd_order
    try:
        res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                            getattr(att, "OPTIONS", {}))
    finally:
        sigrok._instance = saved
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [d for *_, kind, d in res if kind == "ann"
           and ("warn" in d[0].lower() or "error" in d[0].lower())]
    ok = got == want and not bad
    print(f"swim [{seed}]: {'PASS' if ok else 'FAIL'}  ({b.cycles} clocks, {len(want)} frames; "
          f"cmd {len(sigrok.texts(res, 'cmd'))}, data-write {len(sigrok.texts(res, 'data-write'))}, "
          f"ack {len(sigrok.texts(res, 'ack'))}, nack {len(sigrok.texts(res, 'nack'))})")
    if not ok:
        print("  expected:", want[:20])
        print("  decoded: ", got[:20])
    if export:
        os.makedirs(export, exist_ok=True)
        call = {"pd": att.DECODER, "trace": tr.samples, "channels": att.CHANNELS,
                "samplerate": att.SAMPLERATE, "options": getattr(att, "OPTIONS", {}),
                "stack": [], "_results": res, "used": [f"*={att.ANNOTATION}"]}
        entry = sigrok_cli.save_call(export, "swim", call, {
            "check": "swim", "want": want, "annotation": att.ANNOTATION,
            "standin_verdict": "PASS" if ok else "FAIL"})
        with open(os.path.join(export, "manifest.json"), "w") as f:
            json.dump({"kind": "stranger", **sigrok_cli.standin_version(), "entries": [entry]},
                      f, indent=1)
    return ok


if __name__ == "__main__":
    args = sys.argv[1:]
    export = None
    if "--export" in args:
        i = args.index("--export")
        export = args[i + 1]
        del args[i:i + 2]
    if not args:
        beacon_file = os.path.join(ROOT, "stranger", "beacon.txt")
        beacon = open(beacon_file).read().split()[0] if os.path.exists(beacon_file) else "dry-run"
        args = [f"swim:{beacon}"]
    sys.exit(0 if all([run(s, export) for s in args]) else 1)
