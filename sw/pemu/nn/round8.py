"""Round 8: the one FRESH4 run (ROUND8-FRESH4.md). Scores the SHIPPED
recogniser (recogniser.hex: r6_ft, t 32 / t_short 8, K = 5, onchip.vote =
round 7's L1 rule with >= 2 agreeing answers) on the sealed FRESH4 set, once.

    cd sw
    python3 -s -E -m pemu.nn.round8 check                       # shipped image = weights_varlen.json; numpy = onchip
    python3 -s -E -m pemu.nn.round8 selftest DUMPS VEVOR SPLIT  # the same pipeline on SEL5 or VAL4 (never FRESH4)
    R4_FINAL=1 python3 -s -E -m pemu.nn.round8 run DUMPS VEVOR  # THE run: FRESH4 only, once

Windows are cut exactly as round 7 cuts SEL5 (round7._file_job, capture
variant c0 = onchip.capture, 7 windows read, the first K = 5 used); wires
as round7.wires7 (a wire is scored if its capture holds >= 16 runs; a bus
pair gives a BUS wire and a PERIODIC clock wire). Every window is inferred
with onchip.infer on the shipped RAM image (bit-exact chip reference); the
numpy path (IntMLP.infer_np on weights_varlen.json) is computed beside it
and must agree on every window before any score is computed.

round4 / round5 / round7 refuse to import with R4_FINAL set (deliberate);
this module removes R4_FINAL from the environment while it imports them
and puts it back afterwards, so that round4.fresh4_catalogue (which needs
R4_FINAL=1) is the only gate to FRESH4. R3_FINAL / R2_FINAL must be unset:
FRESH-TEST and FRESH-IR are not loaded.
"""

import collections
import hashlib
import json
import os
import random
import sys
import time

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL"):
    sys.exit("round8 scores FRESH4 only: unset R2_FINAL / R3_FINAL")
_FINAL = os.environ.pop("R4_FINAL", None)

import numpy as np                                  # noqa: E402

from . import onchip as O                           # noqa: E402
from . import round4 as R4                          # noqa: E402
from . import round5 as R5                          # noqa: E402  (sets sigrok_dumps.WIDE_UNITS, as round 7)
from . import round7 as R7M                         # noqa: E402
from . import sigrok_dumps as S                     # noqa: E402
from . import train as T                            # noqa: E402
from . import varlen as V                           # noqa: E402
from .model import IntMLP                           # noqa: E402

if _FINAL is not None:
    os.environ["R4_FINAL"] = _FINAL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(T.CACHE, "round8")
RESULT = os.path.join(HERE, "round8_fresh4_result.json")
SHIPPED_JSON = os.path.join(HERE, "recogniser.json")
SHIPPED_HEX = os.path.join(HERE, "recogniser.hex")
WEIGHTS = os.path.join(HERE, "weights_varlen.json")
NMAX = O.N_WIN
GATE = dict(awa=0.95, cov=0.70, neg=0.80)            # ROUND5.md "Gates" (sigrok FRESH-TEST + FRESH4 part)
FAMILIES = ("NRZ", "BUS", "PERIODIC", "PWMBIT", "MANCH", "PULSE", "ONEWIRE")


def log(*a):
    print(*a, flush=True)


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ----- the shipped model -----

class OnChip:
    """net-like wrapper (classes, infer_np) around onchip.infer on the shipped RAM image."""

    def __init__(self, hex_path=SHIPPED_HEX, json_path=SHIPPED_JSON):
        self.ram = O.load_ram(hex_path)
        self.p = O.params(self.ram)
        self.classes = json.load(open(json_path))["classes"]

    def infer_np(self, X):
        cm = [O.infer(self.ram, [int(v) for v in row])[:2] for row in np.asarray(X)]
        return np.array([c for c, _ in cm], dtype=np.int64), np.array([m for _, m in cm], dtype=np.int64)


def check():
    """The shipped image is r6_ft (weights_varlen.json) packed with t 32 / t_short 8 / K 5;
    onchip.infer reproduces recogniser_vectors.json; numpy agrees with onchip on them."""
    chip = OnChip()
    art = json.load(open(SHIPPED_JSON))
    net = IntMLP.load(WEIGHTS)
    p = chip.p
    out = dict(model=art.get("model"), weights_meta_name=net.meta.get("name"),
               t=p["t"], t_short=p["t_short"], K=p["K"], nmin=art["window_runs_min"],
               max_timeouts=art["max_timeouts"], weight_bytes=art["weight_bytes"],
               sha256=dict(recogniser_json=sha256(SHIPPED_JSON), recogniser_hex=sha256(SHIPPED_HEX),
                           weights_varlen=sha256(WEIGHTS), fresh4_list=sha256(R4.FRESH4_LIST)))
    out["hex_equals_json_words"] = chip.ram == art["words"]
    out["pack_weights_varlen_equals_hex"] = O.pack(net, p["t"], p["t_short"], p["K"]) == chip.ram
    vec = json.load(open(O.ART_VECTORS))["windows"]
    X = np.array([w["features"] for w in vec], dtype=np.int64)
    cc, mm = chip.infer_np(X)
    nc, nm = net.infer_np(X)
    out["vectors"] = len(vec)
    out["vectors_onchip_match"] = all(O.infer(chip.ram, w["features"]) == (w["cls"], w["margin"], w["logits"])
                                      for w in vec)
    out["vectors_numpy_equals_onchip"] = bool((cc == nc).all() and (mm == nm).all())
    # chip_vote (used for scoring) = onchip.vote on class indices (random answer lists)
    rng = random.Random(8)
    ok = True
    for _ in range(20000):
        k = rng.randint(1, 5)
        a = [rng.choice([None, None, 0, 1, 2, 5]) for _ in range(k)]
        c, _ = O.vote_r8(a)                         # the rule round 8 ran (onchip.vote until round 9)
        ok &= chip_vote(a) == c
    out["chip_vote_equals_onchip_vote"] = ok
    assert out["model"] == "r6_ft" and out["weights_meta_name"] == "r6_ft"
    assert (p["t"], p["t_short"], p["K"]) == (32, 8, 5)
    assert out["hex_equals_json_words"] and out["pack_weights_varlen_equals_hex"]
    assert out["vectors_onchip_match"] and out["vectors_numpy_equals_onchip"] and ok
    return out


# ----- wires -----

def rows_for(ents, dumps, vevor, windows=R7M.KMAX):
    """round7.sel_rows' SEL5 code for the given catalogue5 entries:
    rows (part, kind, fam, 'src:rel', chans, split, rate, recs, negsource)."""
    rt = R4.roots(dumps, vevor)
    g = collections.OrderedDict()
    for e in ents:
        g.setdefault((e[0], e[3]), []).append(e)
    jobs = [("sigrok", rt[src], rel, [x[:6] + (x[6],) for x in es], windows, R7M.CAPS["c0"])
            for (src, rel), es in g.items()]
    rows = []
    for e, recs, rate in R7M._run_jobs(jobs):
        src, kind, fam, rel, chans, sp, nsrc = e
        rows.append(("p", kind, fam, f"{src}:{rel}", chans, sp, rate, recs, nsrc))
    read = {r[3] for r in rows}
    unread = sorted(f"{s}:{r}" for s, r in g if f"{s}:{r}" not in read)
    return rows, unread


def wires(rows, k=R5.K):
    """round7.wires7 for one part: scored wires with their first k windows."""
    src = {r[3]: r[8] for r in rows if r[1] == "negative"}
    ws = R4.wires4([("x",) + r[1:8] for r in rows], k)
    for x in ws:
        x["rel"] = x["rel"].split(":", 1)[1]
        x["source"] = src.get(x["rel"]) if x["kind"] == "negative" else None
    return ws


def ctrl_entries(f4, dumps):
    """Secondary negatives (not in the gate): control lines of the FRESH4
    sigrok captures by round 5's CTRL rule (probe names), source ctl:<top dir>."""
    used = collections.defaultdict(set)
    for e in f4:
        if e[1] != "negative":
            used[(e[0], e[3])].update(e[4])
    out = []
    for src, rel in sorted({(e[0], e[3]) for e in f4 if e[1] != "negative" and e[0] == "sigrok"}):
        if os.path.dirname(rel) in R5.CTRL_EXCLUDE:
            continue
        _, _, probes, _ = S.read_meta(os.path.join(dumps, rel))
        cs = tuple(c for c, n in sorted(probes.items()) if R5.CTRL.search(n.strip()) and c not in used[(src, rel)])
        if cs:
            sp = next(e[5] for e in f4 if (e[0], e[3]) == (src, rel))
            out.append((src, "negative", "UNKNOWN", rel, cs, sp, "ctl:" + rel.split("/")[0], sp))
    return out


# ----- scoring -----

def chip_vote(answers):
    """onchip.vote (the shipped firmware's rule, L1 with >= 2): the class
    when every answering window names it and at least 2 windows answer."""
    c = collections.Counter(a for a in answers if a is not None)
    if len(c) != 1:
        return None
    best, n = next(iter(c.items()))
    return best if n >= 2 else None


def _vote(answers, how):
    return chip_vote(answers) if how == "chip" else R7M.vote7(answers, how)


def score(wp, t, ts, how="chip"):
    """round7.score7 with the vote `how` (chip = onchip.vote; agree = round 7's
    L1; maj = L0). A mostly-degenerate wire answering PERIODIC is right
    (scored) / rejected (negative), as rounds 5 and 7."""
    units, per = [], collections.defaultdict(lambda: [0, 0, 0])
    negsrc = collections.defaultdict(lambda: [0, 0])
    for x in wp:
        ans = [R7M.E._window_answer(p, mg, t if n >= NMAX else ts) for p, mg, d, n in x["p"]]
        a = _vote(ans, how)
        dg = sum(d for _, _, d, _ in x["p"]) * 2 > len(x["p"])
        x.setdefault("answer", {})[how] = a
        if x["kind"] == "negative":
            negsrc[x["source"]][0] += 1
            negsrc[x["source"]][1] += a is None or (dg and a == "PERIODIC")
            continue
        okk = a is not None and (a == x["fam"] or (dg and a == "PERIODIC"))
        units.append((x["fam"], a, okk))
        per[x["fam"]][0] += 1
        per[x["fam"]][1] += a is not None
        per[x["fam"]][2] += okk
    n = len(units)
    ans = sum(u[1] is not None for u in units)
    ok = sum(u[2] for u in units)
    nn = sum(v[0] for v in negsrc.values())
    nr = sum(v[1] for v in negsrc.values())
    return dict(n=n, answered=ans, correct=ok, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0,
                overall=ok / n if n else 0.0, neg=nr / nn if nn else 0.0, neg_n=nn, neg_rejected=nr,
                neg_src={s: list(v) for s, v in sorted(negsrc.items())},
                per={f: list(v) for f, v in sorted(per.items())})


def single(wp, t, ts):
    """Single-window figures (round 4's '1 window' column: varlen.score single=True;
    abandoned windows are abstentions)."""
    m = V.score([dict(x) for x in wp], t, ts, single=True)
    return {k: m[k] for k in ("n", "awa", "cov", "overall", "neg", "neg_n")} | dict(
        per={f: list(v) for f, v in sorted(m["per"].items())})


def window_stats(wl):
    return R7M.window_counts(wl, R5.K)


def predictions(wl):
    """Per wire [(pred, margin, degenerate, n)] from the shipped image (onchip.infer)
    and from numpy (weights_varlen.json); they must agree."""
    chip, net = OnChip(), IntMLP.load(WEIGHTS)
    pc = V.preds(chip, wl)
    pn = V.preds(net, wl)
    bad = [(x["rel"], a["p"], b["p"]) for x, a, b in zip(wl, pc, pn) if a["p"] != b["p"]]
    if bad:
        raise RuntimeError(f"onchip and numpy disagree on {len(bad)} wires (first: {bad[0]}): no score computed")
    for p, x in zip(pc, wl):
        p["source"] = x.get("source")
    return pc, chip.p


def evaluate(wl, wl_ctrl=None):
    wp, p = predictions(wl)
    t, ts = p["t"], p["t_short"]
    res = dict(t=t, ts=ts, K=p["K"], windows=window_stats(wl),
               chip=score(wp, t, ts, "chip"), L1_round7=score(wp, t, ts, "agree"), L0_majority=score(wp, t, ts, "maj"),
               single=single(wp, t, ts))
    m = res["chip"]
    res["gate"] = dict(awa=m["awa"] >= GATE["awa"], cov=m["cov"] >= GATE["cov"], neg=m["neg"] >= GATE["neg"])
    res["gate"]["all"] = all(res["gate"].values())
    if wl_ctrl is not None:
        wc, _ = predictions(wl_ctrl)
        res["ctrl"] = score(wc, t, ts, "chip")
        res["ctrl_windows"] = window_stats(wl_ctrl)
        res["ctrl_wires"] = [dict(rel=x["rel"], source=x["source"], windows=[q[:2] + (bool(q[2]), q[3]) for q in x["p"]],
                                  answer=x["answer"]["chip"]) for x in wc]
    res["wires"] = [dict(rel=x["rel"], kind=x["kind"], fam=x["fam"], source=x.get("source"),
                         windows=[q[:2] + (bool(q[2]), q[3]) for q in x["p"]], answer=x["answer"]) for x in wp]
    return res


def report(res):
    f = lambda m: (f"AwA {m['awa']:.3f} ({m.get('correct', '-')}/{m.get('answered', '-')}) | coverage {m['cov']:.3f} "
                   f"({m.get('answered', '-')}/{m['n']}) | negatives rejected {m['neg']:.3f} "
                   f"({m.get('neg_rejected', '-')}/{m['neg_n']})")
    log(f"thresholds t {res['t']} / t_short {res['ts']}, K {res['K']}; windows {res['windows']}")
    log("RESULT (shipped vote, onchip.vote): " + f(res["chip"]))
    log("  per family [n, answered, correct]: " + json.dumps(res["chip"]["per"]))
    log("  negatives per source [n, rejected]: " + json.dumps(res["chip"]["neg_src"]))
    log("  gate (AwA >= .95, coverage >= .70, negatives >= .80): " +
        ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in res["gate"].items()))
    log("round-7 L1 (1 answer enough for a 1-window wire): " + f(res["L1_round7"]))
    log("L0 majority (reported only): " + f(res["L0_majority"]))
    s = res["single"]
    log(f"single window: AwA {s['awa']:.3f} | coverage {s['cov']:.3f} (n {s['n']}) | negatives {s['neg']:.3f} "
        f"(n {s['neg_n']}) | per family {json.dumps(s['per'])}")
    if "ctrl" in res:
        log("secondary negatives, control lines (not in the gate): " +
            f"{res['ctrl']['neg']:.3f} ({res['ctrl']['neg_rejected']}/{res['ctrl']['neg_n']}) "
            + json.dumps(res["ctrl"]["neg_src"]) + f"; windows {res['ctrl_windows']}")


# ----- entry points -----

def selftest(dumps, vevor, split, limit=None):
    """The whole pipeline on a non-FRESH4 split (SEL5 or VAL4)."""
    assert os.environ.get("R4_FINAL") is None, "selftest must not run with R4_FINAL"
    assert split in ("SEL5", "VAL4")
    ents = [e for e in R5.catalogue5(dumps, vevor) if e[5] == split]
    assert not any(e[7] in ("FRESH", "FRESH4", "OLDTEST") for e in ents)
    if limit:
        keep = sorted({(e[0], e[3]) for e in ents})[:limit]
        ents = [e for e in ents if (e[0], e[3]) in keep]
    rows, unread = rows_for(ents, dumps, vevor)
    crow, _ = rows_for(ctrl_entries([e for e in ents if e[1] != "negative"], dumps), dumps, vevor)
    log(f"selftest {split}: {len({(e[0], e[3]) for e in ents})} files, unreadable {unread}")
    res = evaluate(wires(rows), wires(crow))
    report(res)
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, f"selftest_{split}{'_' + str(limit) if limit else ''}.json"), "w"),
              indent=1, default=str)
    return res


def run(dumps, vevor):
    """THE FRESH4 run (ROUND8-FRESH4.md). Refuses if a result exists."""
    if os.environ.get("R4_FINAL") != "1":
        sys.exit("round8 run: set R4_FINAL=1 (the one FRESH4 run)")
    if os.path.exists(RESULT):
        sys.exit(f"round8 run: {RESULT} exists; the FRESH4 run happens once")
    t0 = time.time()
    chk = check()
    ents = R4.fresh4_catalogue(R5.catalogue5(dumps, vevor))          # FRESH4 rows only (R4_FINAL gate)
    assert ents and all(e[5] == "FRESH4" for e in ents)
    lst = [ln.split() for ln in open(R4.FRESH4_LIST) if ln.strip() and not ln.startswith("#")]
    want = {(a, b): h for a, b, h in lst}
    files = sorted({(e[0], e[3]) for e in ents})
    assert set(files) == set(want), "FRESH4 catalogue differs from round4_fresh4_files.txt"
    rt = R4.roots(dumps, vevor)
    bad = [k for k in files if sha256(os.path.join(rt[k[0]], k[1]))[:16] != want[k]]
    assert not bad, f"FRESH4 files differ from their recorded SHA-256: {bad}"
    cents = ctrl_entries(ents, dumps)
    rows, unread = rows_for(ents, dumps, vevor)
    crow, cunread = rows_for(cents, dumps, vevor)
    wl = wires(rows)
    res = evaluate(wl, wires(crow))
    res.update(check=chk, files=len(files), entries=len(ents), unreadable=unread, ctrl_unreadable=cunread,
               scored_wires_by_family=dict(collections.Counter(x["fam"] for x in wl if x["kind"] != "negative")),
               catalogued_not_scored=sorted({f"{e[0]}:{e[3]}" for e in ents} - {x["rel"] for x in wl}),
               command="R4_FINAL=1 python3 -s -E -m pemu.nn.round8 run DUMPS VEVOR",
               dumps_commit=R4.SOURCES4["sigrok"]["commit"], vevor_commit=R4.SOURCES4["vevor"]["commit"],
               started=time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(t0)), seconds=round(time.time() - t0))
    with open(RESULT, "w") as fh:
        json.dump(res, fh, indent=1, default=str)
    log(f"FRESH4: {len(files)} files, {len(ents)} catalogue rows; unreadable {unread}; "
        f"files with no scored wire {res['catalogued_not_scored']}")
    report(res)
    log(f"written {RESULT}")
    return res


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "check":
        log(json.dumps(check(), indent=1))
    elif cmd == "selftest":
        selftest(a[0], a[1], a[2], int(a[3]) if len(a) > 3 else None)
    elif cmd == "run":
        run(a[0], a[1])
    else:
        sys.exit(__doc__)
