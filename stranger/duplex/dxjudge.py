"""DUPLEX round (DUPLEX-PREREG.md): the judge's scenario.

`scenario(bench, rng, role, handin_dir)` runs a hand-in on any bench (the
model's ModelBench or the RTL's StrangerBench) against the reference's live
device on the other end of LINE (stranger/inv-duplex/ref.py: Answerer when
the chip asks, Asker when the chip answers), records uio[0] on every clock
from the clock setup() returned, and judges:

  1. both decoders (ref.py's, the inventor's own, and the independent
     dec2.py) return exactly the exchanges the script requires
     (ref.expected) from the capture, with no problem;
  2. what the hand-in told its host: ask, the outcome of every message
     (ref.outcomes); answer, the list of good requests it said YES to
     (ref.delivered);
  3. the host rule (stranger/duplex/kit/dxcommon.py).

It also runs the two reference devices against each other with the same
script and the same timing seed; if the decoders do not both accept that
session, the run is NO VALID TEST. Returns a report dict and raises
AssertionError on a FAIL. `scenario.last` keeps the report either way.
"""
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
for p in (os.path.join(ROOT, "sw"), os.path.join(STR, "invented", "kit"), os.path.join(STR, "receive"),
          os.path.join(HERE, "kit")):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                        # noqa: E402
import dxcommon as DX                        # noqa: E402

INV = os.path.join(STR, "inv-duplex")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_cache = {}


def protocol(inv=None):
    inv = inv or INV
    if inv not in _cache:
        _cache[inv] = (_load(os.path.join(inv, "ref.py"), "dx_ref"), _load(os.path.join(inv, "dec2.py"), "dx_dec2"))
    return _cache[inv]


def peers(ref, role, scr, seed, corner):
    """(asker, answerer) reference devices for one run; both draw their
    timing from `seed` the same way whoever the chip replaces."""
    r = random.Random(seed)
    ra, rb = random.Random(r.getrandbits(64)), random.Random(r.getrandbits(64))
    a = ref.Asker(scr, ra, corner, damage=(role == "answer"), lead=DX.LEAD_CLOCKS)
    b = ref.Answerer(scr, rb, corner, noise=(role == "ask"))
    return a, b


def reference_session(ref, role, scr, seed, corner):
    a, b = peers(ref, role, scr, seed, corner)
    a.start()
    b.start()
    return ref.simulate(a, b, tail=20_000), a


def judge_capture(wire, exchanges, inv=None):
    ref, dec2 = protocol(inv)
    return C.judge_wire({"ref": ref, "dec2": dec2}, wire, C.canon(exchanges))


async def scenario(bench, rng, role, handin_dir, corner=None, inv=None, out=None):
    ref, dec2 = protocol(inv)
    decs = {"ref": ref, "dec2": dec2}
    A = _load(os.path.join(handin_dir, "handin.py"),
              f"dx_handin_{os.path.basename(handin_dir).replace('-', '_')}")
    scr = C.canon(ref.script(rng, role))
    seed = rng.getrandbits(64)
    want = C.canon(ref.expected(scr))
    rep = {"role": role, "corner": corner, "messages": len(scr), "exchanges": len(want),
           "bench": type(bench).__name__}
    rec = DX.Recorder()
    first = bench.cycles
    bench.monitor(rec)
    asker, answerer = peers(ref, role, scr, seed, corner)
    if role == "ask":
        told_want = C.canon(ref.outcomes(scr))
        told, hrep = await DX.run_ask(bench, answerer, A, [m["request"] for m in scr],
                                      [ref.payload_bits(m["request"]) for m in scr])
    else:
        told_want = C.canon(ref.delivered(scr))
        bits = ref.request_bits(scr)
        told, hrep = await DX.run_answer(bench, asker, A, {"clocks": ref.max_clocks(scr), "requests": len(bits)}, bits)
    start = (hrep["setup_end"] - first) if hrep["setup_end"] is not None else len(rec.samples)
    wire = [s & 1 for s in rec.samples[start:]]
    ok, res = C.judge_wire(decs, wire, want)
    refwire, _ = reference_session(ref, role, scr, seed, corner)
    proven, pres = C.judge_wire(decs, refwire, want)
    rep.update(hrep)
    rep.update({"capture_clocks": len(wire), "told": told, "told_want": told_want, "told_right": told == told_want,
                "signal_proven": proven})
    for k, (m, p) in res.items():
        rep[k] = {"accepts": not p, "exact": m == want, "problems": p[:8],
                  "exchanges": None if m is None else len(m)}
    why = list(hrep["problems"])
    for k in decs:
        m, p = res[k]
        if not (m == want and not p):
            why.append(f"{k} decoder: " + ("; ".join(p[:4]) if p else "the exchanges differ from the script's"))
    if told != told_want:
        n = sum(1 for x, y in zip(told or [], told_want) if x == y)
        why.append(f"host was told {n} of {len(told_want)} right "
                   f"({'nothing' if told is None else len(told)} returned)")
    if not proven:
        why.append("NO VALID TEST: the decoders do not both accept the reference devices' own session: "
                   + json.dumps({k: r[1][:3] for k, r in pres.items()}))
    rep["verdict"] = "PASS" if ok and told == told_want and not hrep["problems"] and proven else "FAIL"
    rep["why"] = why
    scenario.last = rep
    scenario.last_wire = wire
    if out:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, f"{os.path.basename(handin_dir)}{'.' + corner if corner else ''}."
                                    f"{type(bench).__name__}.json"), "w") as f:
            json.dump(rep, f, indent=1)
    if rep["verdict"] != "PASS":
        raise AssertionError(f"{role}: " + "; ".join(str(x) for x in why[:6]))
    return rep
