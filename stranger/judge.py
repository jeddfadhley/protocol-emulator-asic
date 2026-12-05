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

Second judge (amendment of 2026-12-05):

    python3 stranger/judge.py --export OUT <protocol> ...

also writes each trace as a sigrok session file (OUT/<protocol>.sr) and
OUT/manifest.json with the decoder setup, the expected texts and the
stand-in's annotations. `python3 -m pemu.sigrok_cli compare
OUT/manifest.json` (in sw/) then judges the same trace with the real
sigrok-cli by the same rule; .github/workflows/sigrok.yaml does this on
Linux. A protocol passes only if both judges say PASS.
"""
import asyncio
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sw"))
from pemu import sigrok                     # noqa: E402
from pemu import sigrok_cli                 # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

BEACON_FILE = os.path.join(HERE, "beacon.txt")


def judge(proto, export=None):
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
    if export is not None:
        call = {"pd": att.DECODER, "trace": tr.samples, "channels": att.CHANNELS,
                "samplerate": att.SAMPLERATE, "options": getattr(att, "OPTIONS", {}),
                "stack": list(getattr(att, "STACK", ())), "_results": res,
                "used": [f"*={att.ANNOTATION}"]}
        export.append(sigrok_cli.save_call(export.outdir, proto, call, {
            "check": proto, "want": list(want), "annotation": att.ANNOTATION,
            "standin_verdict": "PASS" if ok else "FAIL"}))
    if not ok:
        print("  expected:", list(want)[:20])
        print("  decoded: ", got[:20])
        if bad:
            print("  problems:", bad[:10])
    return ok


class Export(list):
    """Manifest entries for the second judge (real sigrok-cli)."""

    def __init__(self, outdir):
        super().__init__()
        self.outdir = outdir
        os.makedirs(outdir, exist_ok=True)

    def write(self):
        with open(os.path.join(self.outdir, "manifest.json"), "w") as f:
            json.dump({"kind": "stranger", **sigrok_cli.standin_version(), "entries": self}, f,
                      indent=1)


if __name__ == "__main__":
    args = sys.argv[1:]
    export = None
    if args[:1] == ["--export"]:
        export, args = Export(args[1]), args[2:]
    verdicts = [judge(p, export) for p in args]
    if export is not None:
        export.write()
    sys.exit(0 if all(verdicts) else 1)
