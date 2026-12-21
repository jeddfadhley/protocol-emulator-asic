"""Independent task-writer round (INDEP-PREREG.md): the bench glue.

Written by the organiser (Claude). Nothing here knows any protocol, and
nothing here decides a verdict. `scenario(bench, rng, pid, direction,
handin_dir)` runs a hand-in on any bench (the model's ModelBench or the
RTL's StrangerBench) exactly as the invented round's judge does
(invented/invjudge.py: the same txcommon.run and rxcommon.run, the same
host counting), writes down what happened as a record (JUDGE-RECORD.md) and
hands the record to the GPT-written judge, `inv-indep/judge/gptjudge.py`:

    verdict(record) -> {"verdict": "PASS" | "FAIL" | "NO VALID TEST", "why": [...]}

That verdict is the hand-in's verdict. The verdict the invented round's
rule would give (this file, `glue_verdict`) is kept beside it in the
report, for comparison only.

Two things the bench does are choices, both from the task sheets: it stops
a run past the sheet's clock limits, and it leaves the host-access limit
strings out of `bench_events` (the counts are in the record; the limits
are the judge's to apply).
"""
import copy
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
for p in (os.path.join(ROOT, "sw"), os.path.join(STR, "invented", "kit"),
          os.path.join(STR, "invented"), os.path.join(STR, "receive")):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                        # noqa: E402
import txcommon as TX                        # noqa: E402
import rxcommon as RX                        # noqa: E402
import invjudge as J                         # noqa: E402

INV = os.path.join(STR, "inv-indep")         # protocols: stranger/inv-indep/<pid>/
LIMIT_WORDS = ("host writes, limit", "host reads, limit")


def rle(samples, nwires):
    runs = []
    prev, n = None, 0
    for s in samples:
        if s == prev:
            n += 1
        else:
            if prev is not None:
                runs.append([prev, n])
            prev, n = s, 1
    if prev is not None:
        runs.append([prev, n])
    return {"wires": nwires, "length": len(samples), "runs": runs}


def unrle(sig):
    out = []
    for v, n in sig["runs"]:
        out.extend([v] * n)
    return out


def judge_path(inv=None):
    return os.path.join(inv or INV, "judge", "gptjudge.py")


_judge = {}


def gpt_verdict(record, inv=None):
    """The GPT-written judge on one record. A judge that fails to load,
    raises or returns something else is a harness fault: JUDGE ERROR."""
    path = judge_path(inv)
    try:
        if path not in _judge:
            _judge[path] = J._load(path, "indep_gptjudge")
        v = _judge[path].verdict(copy.deepcopy(record))
        if not isinstance(v, dict) or v.get("verdict") not in ("PASS", "FAIL", "NO VALID TEST"):
            raise ValueError(f"not a verdict: {v!r}"[:300])
        return {"verdict": v["verdict"], "why": [str(x) for x in (v.get("why") or [])]}
    except Exception as e:                   # noqa: BLE001
        return {"verdict": "JUDGE ERROR", "why": [f"gptjudge: {e!r}"]}


def glue_verdict(record, decs=None):
    """What the invented round's rule (invjudge.py) gives for this record.
    Reported beside the GPT judge's verdict; it decides nothing."""
    if decs is None:
        decs = {"ref": J._load(record["ref"], "glue_ref"), "dec2": J._load(record["dec2"], "glue_dec2")}
    msgs = record["messages"]
    why = list(record["bench_events"])
    if record["direction"] == "tx":
        ph = record["host"]["phases"]
        k = 0
        for p in ph:
            if p["phase"] == "finish":
                lim = TX.FINISH_WORDS
            else:
                lim = -(-int(record["payload_bits"][k]) // 8) + TX.SLACK
                k += 1
            if p["writes"] > lim:
                why.append(f"{p['phase']}: {p['writes']} host writes, limit {lim}")
        ok, res = C.judge_wire(decs, unrle(record["capture"]), msgs)
        why += [f"{n} decoder: " + ("; ".join(r[1][:3]) if r[1] else "messages differ")
                for n, r in res.items() if not (r[0] == msgs and not r[1])]
        return {"verdict": "PASS" if ok and not why else "FAIL", "why": why}
    w = sum(-(-int(b) // 8) + 4 for b in record["payload_bits"])
    rl, wl = RX.READS_PER_W * w + RX.READS_EXTRA, RX.WRITES_PER_W * w + RX.WRITES_EXTRA
    if record["host"]["reads"] > rl:
        why.append(f"receive: {record['host']['reads']} host reads, limit {rl}")
    if record["host"]["writes"] > wl:
        why.append(f"receive: {record['host']['writes']} host writes, limit {wl}")
    if record["returned"] != msgs:
        why.insert(0, f"received {RX.matched(record['returned'] or [], msgs)} of {len(msgs)} messages right")
    proven, res = C.judge_wire(decs, unrle(record["signal"]), msgs)
    if not proven:
        return {"verdict": "NO VALID TEST", "why": why + ["the decoders do not both accept the played signal"]}
    return {"verdict": "PASS" if not why else "FAIL", "why": why}


def base_record(pid, direction, handin_dir, bench, ref, msgs, inv):
    d = os.path.join(inv or INV, pid)
    return {"format": 1, "handin": os.path.basename(handin_dir), "protocol": pid, "direction": direction,
            "bench": type(bench).__name__, "ref": os.path.join(d, "ref.py"), "dec2": os.path.join(d, "dec2.py"),
            "wires": len(ref.WIRES), "messages": msgs,
            "payload_bits": [int(ref.payload_bits(m)) for m in msgs]}


async def scenario(bench, rng, pid, direction, handin_dir, corner=None, inv=None, out=None):
    inv = inv or INV
    ref, dec2 = J.protocol(pid, inv)
    decs = {"ref": ref, "dec2": dec2}
    A = J._load(os.path.join(handin_dir, "handin.py"),
                f"indep_handin_{os.path.basename(handin_dir).replace('-', '_')}")
    msgs = C.canon(ref.messages(rng))
    rec = base_record(pid, direction, handin_dir, bench, ref, msgs, inv)
    if direction == "tx":
        mon = J._Rec(bench)
        first = bench.cycles
        bench.monitor(mon)
        problems, log = await TX.run(bench, J._H(ref), A, msgs)
        start = (TX.run.setup_end - first) if TX.run.setup_end is not None else len(mon.samples)
        wire = [s & C.mask_of(ref) for s in mon.samples[start:]]
        rec.update({"capture": rle(wire, len(ref.WIRES)),
                    "host": {"phases": [{"phase": p, "writes": u} for p, u, _ in log]},
                    "bench_events": [p for p in problems if not any(w in p for w in LIMIT_WORDS)],
                    "clocks": bench.cycles})
    else:
        trng = random.Random(rng.getrandbits(64))
        sig = ref.encode(msgs, trng, corner)
        stim, mask = C.rx_stimulus(ref, sig)
        w = RX.words(ref, msgs)
        got, hrep = await RX.run(bench, stim, mask, A, len(msgs),
                                 RX.READS_PER_W * w + RX.READS_EXTRA,
                                 RX.WRITES_PER_W * w + RX.WRITES_EXTRA, 0)
        rec.update({"signal": rle(sig, len(ref.WIRES)), "returned": got,
                    "host": {"reads": hrep["reads"], "writes": hrep["writes"]},
                    "bench_events": [p for p in hrep["problems"] if not any(w in p for w in LIMIT_WORDS)],
                    "clocks": bench.cycles})
    gv = gpt_verdict(rec, inv)
    cv = glue_verdict(rec, decs)
    rep = {"protocol": pid, "direction": direction, "corner": corner, "messages": len(msgs),
           "bench": rec["bench"], "clocks": bench.cycles, "verdict": gv["verdict"], "why": gv["why"],
           "judge": "gptjudge.py (GPT-written)", "glue_verdict": cv["verdict"], "glue_why": cv["why"][:8],
           "judges_agree": gv["verdict"] == cv["verdict"], "record": rec}
    scenario.last = rep
    if out:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, f"{rec['handin']}{'.' + corner if corner else ''}.{rec['bench']}.json"), "w") as f:
            json.dump(rep, f)
    if rep["verdict"] != "PASS":
        raise AssertionError(f"{pid} ({direction}): {rep['verdict']}: " + "; ".join(rep["why"][:6]))
    return rep


SHIM = '''"""Independent task-writer round hand-in, joined to its protocol by stranger/indep.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv-indep/{pid}/ (SPEC.md, ref.py, dec2.py); the
judge is stranger/inv-indep/judge/gptjudge.py."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_INV = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(os.path.dirname(_INV), "indep"))
import indepjudge as _J                     # noqa: E402

PROTOCOL = "{pid}"
DIRECTION = "{direction}"
SEED_KEY = "{pid}-indep"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>")


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises unless PASS."""
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=_INV, out=out)
'''


def shim(pid, direction):
    return SHIM.replace("{pid}", pid).replace("{direction}", direction)
