"""Invented-protocols round (INVENTED-PREREG.md): the judge's scenario.

One function, `scenario(bench, rng, pid, direction, handin_dir)`, runs a
hand-in on any bench (the model's ModelBench, the RTL's StrangerBench, or
a board bench with the same API) and judges the capture with BOTH decoders
of the protocol (the inventor's ref.py and the independent dec2.py):

  tx  setup(); send(msg) per message under the host-word rule (Round 5);
      finish(); 100,000 idle clocks. The capture is chip pins 0-3 (wire k =
      pin k) from the clock setup() returned. PASS: both decoders accept it
      with exactly the messages, and the host rule holds.
  rx  the inventor's encoder makes the sender's signal (timing drawn inside
      the spec's tolerance from the seed); it plays on ui_in[0..3] while
      receive() runs, under the receive round's host rule (rxcommon). PASS:
      receive() returns exactly the messages, the host rule holds, and both
      decoders accept the played signal with the messages (the signal is
      proven).

It returns a report dict and raises AssertionError on a FAIL (the reason in
the message), as the earlier rounds' shims do. `scenario.last` keeps the
report either way. `judge_capture(pid, wire, msgs)` judges a recorded
capture alone (the board's recorder can use it).
"""
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
KIT = os.path.join(HERE, "kit")
for p in (os.path.join(ROOT, "sw"), KIT, os.path.join(STR, "receive")):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                        # noqa: E402
import txcommon as TX                        # noqa: E402
import rxcommon as RX                        # noqa: E402

INV = os.path.join(STR, "inv")               # protocols: stranger/inv/<id>/


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_cache = {}


def protocol(pid, inv=None):
    """(ref, dec2) of a protocol."""
    inv = inv or INV
    key = (pid, inv)
    if key not in _cache:
        d = os.path.join(inv, pid)
        _cache[key] = (_load(os.path.join(d, "ref.py"), f"inv_ref_{pid}"),
                       _load(os.path.join(d, "dec2.py"), f"inv_dec2_{pid}"))
    return _cache[key]


def judge_capture(pid, wire, msgs, inv=None):
    ref, dec2 = protocol(pid, inv)
    return C.judge_wire({"ref": ref, "dec2": dec2}, wire, C.canon(msgs))


class _Rec:
    def __init__(self, bench):
        self.bench, self.samples = bench, []

    def step(self, wires):
        self.samples.append(wires & 0xF)


class _H:
    """What txcommon.run needs of a hidden test."""

    def __init__(self, ref):
        self.ref = ref
        self.MAX_CLOCKS = C.TX_MAX_CLOCKS
        self.TAIL_CLOCKS = C.TX_TAIL_CLOCKS

    def payload_bits(self, msg):
        return int(self.ref.payload_bits(msg))

    def limits(self, samples, msgs):
        return []


def _short(res):
    return {k: {"accepts": not p, "messages": (len(m) if m is not None else None),
                "equal": None, "problems": p[:5]} for k, (m, p) in res.items()}


async def scenario(bench, rng, pid, direction, handin_dir, corner=None, inv=None, out=None):
    ref, dec2 = protocol(pid, inv)
    decs = {"ref": ref, "dec2": dec2}
    A = _load(os.path.join(handin_dir, "handin.py"),
              f"inv_handin_{os.path.basename(handin_dir).replace('-', '_')}")
    msgs = C.canon(ref.messages(rng))
    rep = {"protocol": pid, "direction": direction, "corner": corner, "messages": len(msgs),
           "bench": type(bench).__name__}
    if direction == "tx":
        rec = _Rec(bench)
        first = bench.cycles
        bench.monitor(rec)
        problems, log = await TX.run(bench, _H(ref), A, msgs)
        start = (TX.run.setup_end - first) if TX.run.setup_end is not None else len(rec.samples)
        wire = [s & C.mask_of(ref) for s in rec.samples[start:]]
        ok, res = C.judge_wire(decs, wire, msgs)
        rep.update({"host_problems": problems, "host_words": log, "capture_clocks": len(wire),
                    "clocks": bench.cycles})
        for k, (m, p) in res.items():
            rep[k] = {"accepts": not p, "exact": m == msgs, "problems": p[:6],
                      "matched": RX.matched(m or [], msgs)}
        why = list(problems) + [f"{k} decoder: " + ("; ".join(res[k][1][:3]) if res[k][1] else
                                                   f"messages differ ({rep[k]['matched']} of {len(msgs)} right)")
                                for k in decs if not (res[k][0] == msgs and not res[k][1])]
        rep["verdict"] = "PASS" if ok and not problems else "FAIL"
    else:
        trng = random.Random(rng.getrandbits(64))
        sig = ref.encode(msgs, trng, corner)
        stim, mask = C.rx_stimulus(ref, sig)
        w = RX.words(ref, msgs)
        got, hrep = await RX.run(bench, stim, mask, A, len(msgs),
                                 RX.READS_PER_W * w + RX.READS_EXTRA,
                                 RX.WRITES_PER_W * w + RX.WRITES_EXTRA, 0)
        proven, res = C.judge_wire(decs, sig, msgs)
        n = RX.matched(got or [], msgs)
        exact = got == msgs
        rep.update(hrep)
        rep.update({"returned": None if got is None else len(got), "matched": n, "exact": exact,
                    "signal_clocks": len(sig), "signal_proven": proven, "clocks": bench.cycles,
                    "got": got, "truth": msgs})
        why = list(hrep["problems"])
        if not exact:
            why.insert(0, f"received {n} of {len(msgs)} messages right "
                          f"({'nothing' if got is None else len(got)} returned)")
        if not proven:
            why.append("NO VALID TEST: the decoders do not both accept the played signal: "
                       + json.dumps({k: r[1][:3] for k, r in res.items()}))
        rep["verdict"] = "PASS" if exact and not hrep["problems"] and proven else "FAIL"
    rep["why"] = why
    scenario.last = rep
    if out:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, f"{pid}{'.' + corner if corner else ''}.{type(bench).__name__}.json"), "w") as f:
            json.dump(rep, f, indent=1)
    if rep["verdict"] != "PASS":
        raise AssertionError(f"{pid} ({direction}): " + "; ".join(str(x) for x in why[:6]))
    return rep


SHIM = '''"""Invented-protocols round hand-in, joined to its protocol by stranger/invented.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv/{pid}/ (SPEC.md, ref.py, dec2.py)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STR = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_STR, "invented"))
import invjudge as _J                       # noqa: E402

PROTOCOL = "{pid}"
DIRECTION = "{direction}"
SEED_KEY = "{seed_key}"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>"), the same for both vendors
WIRES = {wires!r}
# Where the wires are: tx, chip pin k (uio[k]) is wire k; rx, ui_in[k] is wire k.


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises on a FAIL."""
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, out=out)


def judge_capture(wire, msgs):
    """Both decoders on a recorded capture (wire k = bit k): (ok, results)."""
    return _J.judge_capture(PROTOCOL, wire, msgs)
'''


def shim(pid, direction, wires, seed_key):
    return SHIM.format(pid=pid, direction=direction, wires=list(wires), seed_key=seed_key)
