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
With --export the exit status only says whether every attempt was exported
(the verdicts are applied again by the compare step); an attempt that raises
is exported as a FAIL with the trace up to the crash.
"""
import asyncio
import importlib.util
import json
import os
import random
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sw"))
from pemu import sigrok                     # noqa: E402
from pemu import sigrok_cli                 # noqa: E402
from pemu.bench import ModelBench           # noqa: E402

BEACON_FILE = os.path.join(HERE, "beacon.txt")
# Stranger test 2 (drawn 2026-12-07 18:30 UTC): the ten protocols listed in draw2.txt are
# seeded with beacon2.txt; everything else (test 1, the example) with
# beacon.txt as before. Neither file exists in an agent's sandbox: "dry-run".
DRAW2_FILE = os.path.join(HERE, "draw2.txt")
BEACON2_FILE = os.path.join(HERE, "beacon2.txt")


# Catalogue sweep (pre-registered in SWEEP.md): the protocols listed in
# sweep.txt are seeded with beacon-sweep.txt (drand round 34625212).
SWEEP_FILE = os.path.join(HERE, "sweep.txt")
BEACON_SWEEP_FILE = os.path.join(HERE, "beacon-sweep.txt")


# Round 3 (pre-registered in ROUND3.md): the decoders listed in round3.txt are
# seeded with beacon-round3.txt.
ROUND3_FILE = os.path.join(HERE, "round3.txt")
BEACON_ROUND3_FILE = os.path.join(HERE, "beacon-round3.txt")


# Round 4 (pre-registered in ROUND4.md): the decoders listed in round4.txt are
# seeded with beacon-round4.txt. Their attempts live in stranger/<decoder>-r4/
# (earlier rounds' attempts keep stranger/<decoder>/).
ROUND4_FILE = os.path.join(HERE, "round4.txt")
BEACON_ROUND4_FILE = os.path.join(HERE, "beacon-round4.txt")
ROUND4_SUFFIX = "-r4"


# Receive round (pre-registered in RECEIVE-PREREG.md): hand-ins are
# stranger/<decoder>-rx/ for the decoders in receive.txt (the draw), seeded
# with beacon-receive.txt. The example (example_uart_rx-rx, not in the pool)
# is seeded with "practice".
RECEIVE_FILE = os.path.join(HERE, "receive.txt")
BEACON_RECEIVE_FILE = os.path.join(HERE, "beacon-receive.txt")
RECEIVE_SUFFIX = "-rx"


# Cross-vendor receive round (pre-registered in XVENDOR-PREREG.md): GPT
# programmers' hand-ins are stranger/<decoder>-xv/. Phase A's decoders
# (xvendor-a.txt, the receive round's 8) are seeded with beacon-xvendor-a.txt,
# phase B's (xvendor-b.txt, the other 30) with beacon-xvendor-b.txt.
XVENDOR_SUFFIX = "-xv"
XVENDOR_FILES = {ph: (os.path.join(HERE, f"xvendor-{ph}.txt"),
                      os.path.join(HERE, f"beacon-xvendor-{ph}.txt")) for ph in ("a", "b")}


def _names(path):
    """Decoder ids in a list file (one per line, '#' starts a comment)."""
    if not os.path.exists(path):
        return []
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


def sweep_names():
    """The sweep's decoder ids (sweep.txt)."""
    return _names(SWEEP_FILE)


def round3_names():
    """Round 3's decoder ids (round3.txt)."""
    return _names(ROUND3_FILE)


def round4_names():
    """Round 4's decoder ids (round4.txt)."""
    return _names(ROUND4_FILE)


# Round 5 (pre-registered in ROUND5-PREREG.md): hand-ins are stranger/<decoder>-r5/
# for the decoders in round5.txt, seeded with beacon-round5.txt. The practice
# protocol's dry run (r5pwb-r5) is seeded with "practice".
ROUND5_FILE = os.path.join(HERE, "round5.txt")
BEACON_ROUND5_FILE = os.path.join(HERE, "beacon-round5.txt")
CROSSJUDGE_FILE = os.path.join(HERE, "crossjudge.txt")
BEACON_CROSSJUDGE_FILE = os.path.join(HERE, "beacon-crossjudge.txt")


def beacon_for(proto):
    """The word the judge seeds `proto`'s random generator with."""
    if proto == "r5pwb-r5":
        return "practice"
    if proto.endswith("-xj"):
        # the crossjudge round (CROSSJUDGE-PREREG.md, "Seed"): before the seed,
        # and for the rehearsal's r5pwb-xj, a dry run; no fallback to another round
        if proto[:-3] in (_names(CROSSJUDGE_FILE) if os.path.exists(CROSSJUDGE_FILE) else []):
            return (open(BEACON_CROSSJUDGE_FILE).read().split()[0]
                    if os.path.exists(BEACON_CROSSJUDGE_FILE) else "dry-run")
        return "dry-run"
    if proto.endswith("-r5") and proto[:-3] in _names(ROUND5_FILE):
        return open(BEACON_ROUND5_FILE).read().split()[0] if os.path.exists(BEACON_ROUND5_FILE) \
            else "dry-run"
    if proto == "example_uart_rx" + RECEIVE_SUFFIX:
        return "practice"
    if proto.endswith(XVENDOR_SUFFIX):
        for names, beacon in XVENDOR_FILES.values():
            if proto[:-len(XVENDOR_SUFFIX)] in _names(names):
                # no fallback to another round's beacon: before the seed, a dry run
                return open(beacon).read().split()[0] if os.path.exists(beacon) else "dry-run"
        return "dry-run"
    if proto.endswith(RECEIVE_SUFFIX) and proto[:-len(RECEIVE_SUFFIX)] in _names(RECEIVE_FILE):
        # no fallback to another round's beacon: before the seed, a dry run
        return (open(BEACON_RECEIVE_FILE).read().split()[0]
                if os.path.exists(BEACON_RECEIVE_FILE) else "dry-run")
    if os.path.exists(BEACON_ROUND4_FILE) and proto.endswith(ROUND4_SUFFIX) \
            and proto[:-len(ROUND4_SUFFIX)] in round4_names():
        return open(BEACON_ROUND4_FILE).read().split()[0]
    if os.path.exists(BEACON_ROUND3_FILE) and proto in round3_names():
        return open(BEACON_ROUND3_FILE).read().split()[0]
    if os.path.exists(BEACON_SWEEP_FILE) and proto in sweep_names():
        return open(BEACON_SWEEP_FILE).read().split()[0]
    if os.path.exists(BEACON2_FILE) and os.path.exists(DRAW2_FILE):
        drawn2 = [ln.split(". ", 1)[1].strip() for ln in open(DRAW2_FILE)
                  if ". " in ln and ln.split(".")[0].strip().isdigit()]
        if proto in drawn2:
            return open(BEACON2_FILE).read().split()[0]
    return open(BEACON_FILE).read().split()[0] if os.path.exists(BEACON_FILE) else "dry-run"


def judge(proto, export=None):
    path = os.path.join(HERE, proto, "attempt.py")
    spec = importlib.util.spec_from_file_location(f"attempt_{proto}", path)
    att = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(att)
        att.DECODER, att.CHANNELS, att.SAMPLERATE, att.ANNOTATION, att.scenario
    except Exception:
        # Nothing to decode or export without these: a FAIL, and the export
        # cannot carry it (main() then exits 1 after writing the others).
        traceback.print_exc()
        print(f"{proto}: FAIL  (attempt.py does not load or lacks a required name)")
        if export is not None:
            export.missing.append(proto)
        return False
    beacon = beacon_for(proto)
    rng = random.Random(f"{proto}:{beacon}")
    b = ModelBench()
    tr = b.monitor(sigrok.Trace(b))
    crashed = None
    try:
        want = list(asyncio.run(att.scenario(b, rng)))
    except Exception as e:
        # A FAIL. The trace up to the crash is still decoded and exported, with
        # an expected text no decoder emits, so both judges say FAIL and the
        # other attempts are still judged.
        traceback.print_exc()
        crashed = f"scenario raised {e!r}"
        want = [f"<{proto}: {crashed}>"]
    try:
        res = sigrok.decode(att.DECODER, tr.samples, att.CHANNELS, att.SAMPLERATE,
                            getattr(att, "OPTIONS", {}), getattr(att, "STACK", ()))
    except Exception as e:
        # The decoder (or the stand-in running it) raised: no verdict from
        # this judge. A FAIL here, and the attempt cannot be exported (no
        # annotations), but the other attempts are still judged and exported.
        traceback.print_exc()
        print(f"{proto}: FAIL  (the stand-in decoder raised {e!r}; not judged)")
        if export is not None:
            export.missing.append(proto)
        return False
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [(ss, d[0], d[1][0]) for ss, es, name, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    ok = got == want and not bad and crashed is None
    print(f"{proto}: {'PASS' if ok else 'FAIL'}  ({b.cycles} clocks, decoder {att.DECODER})"
          + (f"  [{crashed}]" if crashed else ""))
    if export is not None:
        call = {"pd": att.DECODER, "trace": tr.samples, "channels": att.CHANNELS,
                "samplerate": att.SAMPLERATE, "options": getattr(att, "OPTIONS", {}),
                "stack": list(getattr(att, "STACK", ())), "_results": res,
                "used": [f"*={att.ANNOTATION}"]}
        export.append(sigrok_cli.save_call(export.outdir, proto, call, {
            "check": proto, "want": want, "annotation": att.ANNOTATION,
            "standin_verdict": "PASS" if ok else "FAIL"}))
    if not ok:
        print("  expected:", want[:20])
        print("  decoded: ", got[:20])
        if bad:
            print("  problems:", bad[:10])
    return ok


class Export(list):
    """Manifest entries for the second judge (real sigrok-cli)."""

    def __init__(self, outdir):
        super().__init__()
        self.outdir = outdir
        self.missing = []     # attempts that did not load or whose decoder raised: not in the manifest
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
        # With --export the verdicts are applied again, to the stand-in's and
        # sigrok-cli's annotations, by `pemu.sigrok_cli compare`, which fails
        # on any FAIL. So a FAIL here must not stop the export (in
        # sigrok.yaml it would keep every attempt from the second judge);
        # only an attempt that could not be exported at all fails it.
        export.write()
        if export.missing:
            print("not exported (did not load, or the decoder raised):", ", ".join(export.missing))
        sys.exit(1 if export.missing else 0)
    sys.exit(0 if all(verdicts) else 1)
