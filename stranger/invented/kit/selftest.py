"""Inventor's selftest (INVENTED-PREREG.md, "Inventors"): one protocol folder.

    python3 kit/selftest.py stranger/<family>/<id>        # SPEC.md + ref.py
    python3 kit/selftest.py stranger/<family>/<id> --case "agree-0/p03:..."   # one damaged signal

Checks the reference file against the contract (kit/proto_template.py) and
the envelope (ENVELOPE.md): for each of the three agreement seeds, every
valid capture (random timing, every corner, the nominal signal scaled inside
RATE_TOL) must be accepted by your decoder with exactly the messages; every
BROKEN signal must not be; your decoder must not raise on the damaged
copies the organiser's agreement check uses; idle decodes to no messages;
timing varies with the seed; SPEC.md fits the page. Prints SELFTEST OK or
SELFTEST FAILED.
"""
import importlib.util
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import invcommon as C                      # noqa: E402

HEADINGS = ["## Wires", "## Message", "## Signalling", "## Framing", "## Timing tolerance",
            "## Errors", "## Example"]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(folder, case=None):
    bad = []

    def chk(ok, text):
        print(("ok   " if ok else "FAIL ") + text, flush=True)
        if not ok:
            bad.append(text)
        return ok
    ref = load(os.path.join(folder, "ref.py"), "ref")
    if case:
        seed = case.split("/")[0]
        msgs, valid, broken = C.signals(ref, seed)
        for name, s in valid + broken + C.perturbations(ref, valid[0][1], seed):
            if name == case:
                print(name, "->", C.run_decoder(ref, s))
                return 0
        print("no such case; names look like agree-0/p03:drop_pulse wire 0 run 17")
        return 1
    chk(isinstance(ref.NAME, str) and ref.NAME and ref.NAME != "CHANGE-ME", "NAME set")
    chk(1 <= len(ref.WIRES) <= C.MAX_WIRES, f"1-4 wires ({len(ref.WIRES)})")
    chk(len(ref.IDLE) == len(ref.WIRES) and all(v in (0, 1) for v in ref.IDLE), "IDLE: one level per wire")
    chk(float(ref.RATE_TOL) >= C.MIN_RATE_TOL, f"RATE_TOL >= {C.MIN_RATE_TOL} ({ref.RATE_TOL})")
    chk("nominal" in ref.CORNERS and len(ref.CORNERS) >= 3, "CORNERS: nominal plus at least two")
    chk(len(ref.BROKEN) >= 3, f"at least 3 BROKEN signals ({len(ref.BROKEN)})")
    spec = os.path.join(folder, "SPEC.md")
    if chk(os.path.isfile(spec), "SPEC.md exists"):
        text = open(spec).read()
        n = len(text.splitlines())
        chk(n <= C.SPEC_MAX_LINES, f"SPEC.md at most {C.SPEC_MAX_LINES} lines ({n})")
        miss = [h for h in HEADINGS if h not in text]
        chk(not miss, "SPEC.md has the template's headings" + (f" (missing {miss})" if miss else ""))
    for seed in C.AGREE_SEEDS:
        msgs, valid, broken = C.signals(ref, seed)
        chk(C.MIN_MSGS <= len(msgs) <= C.MAX_MSGS, f"{seed}: {len(msgs)} messages (8-16)")
        pb = [int(ref.payload_bits(m)) for m in msgs]
        chk(max(pb) <= C.MAX_PAYLOAD_BITS, f"{seed}: payload bits {min(pb)}-{max(pb)} (<= 128)")
        for name, s in valid:
            sp = C.shape_problems(ref, s, name)
            chk(not sp, f"{name}: envelope" + (f" {sp}" if sp else ""))
            t = time.time()
            got = C.run_decoder(ref, s)
            dt = time.time() - t
            chk(got[0] == msgs and not got[1], f"{name}: your decoder accepts it with the messages"
                + ("" if got[0] == msgs and not got[1] else f" (got {json.dumps(got[0])[:200]}, problems {got[1][:3]})"))
            chk(dt < 20, f"{name}: decoded in {dt:.1f} s (< 20)")
        for name, s in broken:
            ok = isinstance(s, list) and s and all(isinstance(x, int) for x in s[:100])
            got = C.run_decoder(ref, s) if ok else (None, ["not a signal"])
            chk(ok and not (got[0] == msgs and not got[1]), f"{name}: your decoder does not accept it")
        a = valid[0][1]
        b = ref.encode(msgs, random.Random(f"{seed}:timing-other"), None)
        chk(a != b, f"{seed}: two timing seeds give different signals")
        cs = [s for name, s in valid if "/corner:" in name]
        chk(len({tuple(s[:200000]) + (len(s),) for s in cs}) == len(cs), f"{seed}: the corners differ")
        if seed in C.PERTURB_SEEDS:
            raised = [n for n, s in C.perturbations(ref, a, seed)
                      if any("decoder raised" in p for p in C.run_decoder(ref, s)[1])]
            chk(not raised, f"{seed}: your decoder never raises on the damaged copies"
                + (f" (raised on {raised[:3]})" if raised else ""))
    idle = C.run_decoder(ref, [C.idle_value(ref)] * 200_000)
    chk(idle == ([], []), f"idle capture: no messages, no problems (got {idle})")
    print("SELFTEST OK" if not bad else f"SELFTEST FAILED ({len(bad)} checks)")
    return 0 if not bad else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    case = a[a.index("--case") + 1] if "--case" in a else None
    sys.exit(main(a[0], case))
