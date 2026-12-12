"""Round 9 of the on-chip recogniser (ROUND9.md): rebuild on all real data,
measured by grouped 5-fold cross-validation by source, with the vote V9.

    cd sw
    python3 -s -E -m pemu.nn.round9 build DUMPS VEVOR IRDB UBER R6 R7 [--out DIR]   # wires + windows (no model)
    python3 -s -E -m pemu.nn.round9 counts [--data DIR]                             # per fold / family (no model)
    python3 -s -E -m pemu.nn.round9 train MODEL [--data DIR] [--out DIR]            # one of MODELS (CI matrix)
    python3 -s -E -m pemu.nn.round9 eval --weights DIR [--data DIR] [--emit]        # the one declared evaluation

MODELS: per candidate (B0, N1) the outer models C_f (trained on the four
folds other than f) and the inner models C_fg (f < g, trained on the three
folds other than f and g); and N1_all (all five folds: the model that
would ship). Thresholds for outer fold f are chosen on the other folds'
wires, each predicted by the inner model that saw neither f nor that fold.
Training runs on GitHub (.github/workflows/nn-round9.yaml); the Mac builds
data and scores. No sealed test is left (ROUND9.md): every number is a
cross-validated estimate.
"""

import collections
import hashlib
import json
import math
import os
import pickle
import sys
import time
import zlib

import numpy as np

from . import data as D
from . import evaluate as E
from . import features as F
from . import irdb as I
from . import onchip as O
from . import r6data as R6
from . import r7data as R7
from . import round4 as R4
from . import round5 as R5
from . import round7 as R7M
from . import train as T
from . import train3 as R
from . import varlen as V
from .model import IntMLP

OUT = os.path.join(T.CACHE, "round9")
HERE = os.path.dirname(os.path.abspath(__file__))
FOLDS, K, KW, NMAX, NMIN = 5, 5, 20, O.N_WIN, 48
CAP = 300                                   # windows per LA source key (round 7's cap)
R9_SEED, CLK_SEED, N_CLOCK = 75_000_000, 75_100_000, 20_000
BOOT, BOOT_SEED = 2000, 9
GATE = dict(awa=0.95, neg=0.80, neg_src=0.60, src_min=5, t_min=8)       # threshold rule (round 5 / 7)
RULE = dict(gain=0.05, awa=0.90, neg=0.80, ir_awa=0.95, ir_min=20)      # ROUND9.md decision rule
FINAL_GATE = dict(awa=0.95, cov=0.70, neg=0.80)                         # ROUND5.md gates (reported)
CANDS = {"B0": dict(aug=False, vote="V8"), "N1": dict(aug=True, vote="V9")}
WORKERS = int(os.environ.get("R9_WORKERS", "4"))
A = "A"                                      # an abandoned window (scoring)
COMMITS = dict(sigrok="0ad13477abc959d37fc9a5acbd23901c371c9c76", vevor="5983a62122a24f0b9dbf3994c3a7ea0b1e47ca04",
               irdb="f7b15366521cc81ba11b341538f0097bddbb748b", uber="22ebd49b23e848eee1b55d23ea676a661913da42")


def log(*a):
    print(*a, flush=True)


def fold_of(key):
    return zlib.crc32(f"{key}|r9".encode()) % FOLDS


def sigrok_key(rel):
    d = os.path.dirname(rel).replace(os.sep, "/").split("/")
    return "sigrok:" + "/".join(d[:2])


def models():
    out = []
    for c in CANDS:
        out += [f"{c}_f{f}" for f in range(FOLDS)]
        out += [f"{c}_f{f}g{g}" for f in range(FOLDS) for g in range(f + 1, FOLDS)]
    return out + ["N1_all"]


def train_folds(model):
    """The folds a model trains on."""
    name = model.split("_", 1)[1]
    if name == "all":
        return set(range(FOLDS))
    out = {int(c) for c in name[1:].replace("g", "")}
    return set(range(FOLDS)) - out


# ----- data (no model) -----

def _wire_windows(recs, c, kind, chans):
    ws = []
    for i, w in enumerate(recs[c]):
        if w is None:
            ws.append(None)
            continue
        d = dict(f=np.array(O.extract(*O.window_of(w, 1)), dtype=np.uint8), n=len(w) - 2,
                 deg=E.degenerate(w), raw=list(w))
        if kind == "pair":
            dw = recs[chans[1]][i]
            d["nb"] = len(dw) - 2
            d["df"] = np.array(F.extract(dw, ext=True, unit=True), dtype=np.uint8)
        ws.append(d)
    return ws


def _wires_of_row(r):
    """varlen.wires for one row, keeping each window's raw words."""
    key, origin, kind, fam, rel, chans, rate, recs, negsrc, split = r
    out = []
    for c in (chans[:1] if kind == "pair" else chans):
        if recs.get(("n", c), 0) < F.MIN_RUNS:
            continue
        ws = _wire_windows(recs, c, kind, chans)
        base = dict(key=key, fold=fold_of(key), origin=origin, rel=rel, split=split, chan=c)
        if kind == "pair":
            out.append(dict(base, kind="pair", fam="BUS", wins=ws))
            out.append(dict(base, kind="clock", fam="PERIODIC", wins=ws))
        elif kind == "negative":
            out.append(dict(base, kind="negative", fam="UNKNOWN", source=negsrc, wins=ws))
        else:
            out.append(dict(base, kind=kind, fam=fam, wins=ws))
    return out


def la_rows(dumps, vevor, r6root, r7root):
    """Rows (key, origin, kind, fam, rel, chans, rate, recs, negsource, split)
    of every LA recording, windows cut by the shipped capture (round 7's c0),
    up to KW windows per wire."""
    cv = R7M.CAPS["c0"]
    rows = []
    ents5 = R5.catalogue5(dumps, vevor)                          # every split (ROUND9.md: all spent)
    rt = R4.roots(dumps, vevor)
    g = collections.OrderedDict()
    for e in ents5:
        g.setdefault((e[0], e[3]), []).append(e)
    jobs = [("sigrok", rt[src], rel, [x[:6] + (x[6], x[7]) for x in es], KW, cv) for (src, rel), es in g.items()]
    nread = 0
    for e, recs, rate in R7M._run_jobs(jobs):
        src, kind, fam, rel, chans, sp5, nsrc, sp4 = e
        key = "vevor" if src == "vevor" else sigrok_key(rel)
        rows.append((key, src, kind, fam, f"{src}:{rel}", chans, rate, recs, nsrc, sp4))
        nread += 1
    log(f"sigrok + vevor: {len(ents5)} catalogue rows, {len(g)} files, {nread} rows read")
    for tag, root, ents in (("r6", r6root, R6.catalogue(r6root, WORKERS)),
                            ("r7", r7root, R7.catalogue(r7root, WORKERS, names=R7M.USED))):
        assert tag != "r7" or not any(e[0] in R7M.COPYLEFT for e in ents)
        jobs = [("cap", root, rel, es, KW, cv) for rel, es in R6.by_file(ents).items()]
        n0 = len(rows)
        for e, recs, rate in R7M._run_jobs(jobs):
            name, kind, fam, rel, chans, h = e
            neg = fam == "NEG"
            rows.append((f"{tag}:{name}", tag, "negative" if neg else kind, "UNKNOWN" if neg else fam,
                         f"{tag}:{rel}", chans, rate, recs, f"{tag}:{name}" if neg else None, tag))
        log(f"{tag}: {len(ents)} catalogue entries, {len(rows) - n0} rows read")
    return rows


def _ir_job(args):
    kind, items = args
    out = []
    for rel, d, key, scored in items:
        fam = I.label(d)
        if fam is None or I.recording(d) is None:
            continue
        ws = O.capture(1, V.ir_ticks(d), NMIN, KW, NMAX)
        out.append(dict(key=key, fold=fold_of(key), origin=kind, kind="ir", fam=fam, rel=f"{kind}:{rel}",
                        scored=scored, wins=[None if w is None else dict(
                            f=np.array(O.extract(*O.window_of(w[2], 1)), dtype=np.uint8), n=len(w[2]) - 2,
                            deg=False) for w in ws]))
    return out


def ir_wires(irroot, uber):
    """IR recordings: every raw entry of the official IRDB (scored: the first 3
    per file) and UberGuidoZ's FRESH-IR entries (first 3 per file, all scored)."""
    items = {"irdb": [], "uber": []}
    seen = collections.Counter()
    for rel, name, d in I.entries(irroot, per_file=10 ** 6):
        items["irdb"].append((rel, list(d), "ir:" + I._brand_official(rel), seen[rel] < 3))
        seen[rel] += 1
    for rel, name, d in I.fresh_entries(uber, irroot, per_file=3):
        items["uber"].append((rel, list(d), "ir:" + I._brand_uber(rel), True))
    jobs = [(k, v[i:i + 500]) for k, v in items.items() for i in range(0, len(v), 500)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        out = [x for r in ex.map(_ir_job, jobs) for x in r]
    log(f"IR: {len(items['irdb'])} official + {len(items['uber'])} UberGuidoZ entries; {len(out)} labelled recordings")
    return out


def build(dumps, vevor, irroot, uber, r6root, r7root, out=None):
    out = out or OUT
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    for name, root in (("sigrok", dumps), ("vevor", vevor), ("irdb", irroot), ("uber", uber)):
        log(f"{name}: {root} (commit {COMMITS[name]})")
    p = os.path.join(out, "la.pkl")
    if not os.path.exists(p):
        wl = [w for r in la_rows(dumps, vevor, r6root, r7root) for w in _wires_of_row(r)]
        pickle.dump(wl, open(p, "wb"))
    p = os.path.join(out, "ir.pkl")
    if not os.path.exists(p):
        pickle.dump(ir_wires(irroot, uber), open(p, "wb"))
    R5.generated5(out)                                           # round 5's generated set (cached in out)
    log(f"build: {round(time.time() - t0)} s; fingerprint {fingerprint(out)}")


def load(data=None):
    data = data or OUT
    return pickle.load(open(os.path.join(data, "la.pkl"), "rb")), pickle.load(open(os.path.join(data, "ir.pkl"), "rb"))


def fingerprint(data=None):
    """SHA-256[:16] over every window's features in order (CI and local data must agree)."""
    la, ir = load(data)
    h = hashlib.sha256()
    for x in la + ir:
        h.update(f"{x['key']}|{x['fam']}|{x['kind']}|{x['rel']}".encode())
        for w in x["wins"]:
            h.update(b"-" if w is None else bytes(w["f"]))
    return h.hexdigest()[:16]


def counts(data=None):
    la, ir = load(data)
    tab = collections.defaultdict(collections.Counter)
    keys = collections.defaultdict(set)
    for x in la:
        lab = "NEG" if x["kind"] == "negative" else x["fam"]
        tab[x["fold"]][lab] += 1
        keys[x["fold"]].add(x["key"])
    for x in ir:
        if x["scored"]:
            tab[x["fold"]]["IR:" + x["fam"]] += 1
            keys[x["fold"]].add(x["key"])
    out = {f: dict(sorted(tab[f].items()), sources=len(keys[f])) for f in range(FOLDS)}
    tot = collections.Counter()
    for f in range(FOLDS):
        tot.update(tab[f])
    out["all"] = dict(sorted(tot.items()), sources=len(set().union(*keys.values())))
    nw = collections.Counter()
    for x in la:
        ws = x["wins"][:K]
        nw["wires"] += 1
        nw["no window"] += not ws
        nw["windows"] += len(ws)
        nw["128 runs"] += sum(w is not None and w["n"] == NMAX for w in ws)
        nw["shorter"] += sum(w is not None and w["n"] < NMAX for w in ws)
        nw["abandoned"] += sum(w is None for w in ws)
        nw["fewer than 5 windows"] += len(ws) < K
    out["la_windows_first5"] = dict(nw)
    out["fresh4_wires"] = sum(x["split"] == "FRESH4" for x in la if x["kind"] != "negative")
    out["la_sources_by_origin"] = dict(collections.Counter(k.split(":")[0] for k in {x["key"] for x in la}))
    return out


# ----- training data -----

def clock_windows(n_total=N_CLOCK, seed=CLK_SEED):
    """ROUND9.md's bursty clock lines (PERIODIC), cut by onchip.capture."""
    rng = np.random.default_rng(seed)
    X = []
    while len(X) < n_total:
        P = math.exp(rng.uniform(math.log(16), math.log(2000)))
        duty = rng.uniform(0.3, 0.7)
        b = int(rng.choice([8, 9, 16, 18, 24, 27]))
        lvl = int(rng.integers(2))
        t, ticks = 0, []
        run = lambda d: max(6, int(round(d + rng.normal(0, 0.02 * P))))
        while len(ticks) < 600:
            for i in range(b):
                ticks.append(t)
                t += run(duty * P)
                ticks.append(t)
                t += run((1 - duty) * P)
            if rng.random() < 0.5:
                t += int(round(rng.uniform(1, 4) * P))
            else:
                t += int(round(math.exp(rng.uniform(math.log(10 * P), math.log(300_000)))))
        for w in O.capture(lvl, ticks, NMIN, 3, NMAX):
            if w is not None:
                X.append(O.extract(*O.window_of(w[2], 1)))
    return np.array(X[:n_total], dtype=np.uint8).reshape(-1, 83)


def real_windows(la, ir, folds, aug):
    """{X, y, rep, neg} of the training folds' windows (as round 7's
    _windows_of_rows: up to KW per wire, a pair's clock PERIODIC, negatives
    UNKNOWN with short ones x 2; each LA key capped at CAP windows, seeded by
    crc32(key); IR uncapped); aug: plus one truncated copy per 128-run LA window."""
    win = []                                      # (f, label, rep, neg, key, raw)
    for x in la:
        if x["fold"] not in folds or x["kind"] == "pair":
            continue
        isneg = x["kind"] == "negative"
        lab = D.FAMILIES.index(x["fam"])
        for w in x["wins"][:KW]:
            if w is not None:
                win.append((w["f"], lab, V.NEG_SHORT_REPEAT if isneg and w["n"] < NMAX else 1, isneg, x["key"], w["raw"]))
    by = collections.defaultdict(list)
    for i, w in enumerate(win):
        by[w[4]].append(i)
    keep = []
    for s, idx in sorted(by.items()):
        if len(idx) > CAP:
            rng = np.random.default_rng(zlib.crc32(s.encode()))
            idx = [idx[j] for j in np.sort(rng.choice(len(idx), CAP, replace=False))]
        keep += idx
    win = [win[i] for i in sorted(keep)]
    n_la = len(win)
    extra = []
    if aug:
        rng = np.random.default_rng(R9_SEED)
        for f, lab, rep, isneg, key, raw in win:
            L, runs = O.window_of(raw, 1)
            if len(runs) < NMAX:
                continue
            m = int(rng.integers(NMIN, NMAX))                       # 48..127
            extra.append((np.array(O.extract(L, runs[:m]), dtype=np.uint8), lab,
                          V.NEG_SHORT_REPEAT if isneg else 1, isneg, key, None))
    irw = [(w["f"], D.FAMILIES.index(x["fam"]), 1, False, x["key"], None)
           for x in ir if x["fold"] in folds for w in x["wins"][:KW] if w is not None]
    allw = win + extra + irw
    z = dict(X=np.array([w[0] for w in allw], dtype=np.uint8).reshape(-1, 83),
             y=np.array([w[1] for w in allw], dtype=np.int64), rep=np.array([w[2] for w in allw], dtype=np.int64),
             neg=np.array([w[3] for w in allw], dtype=bool))
    return z, dict(la=n_la, truncated=len(extra), ir=len(irw),
                   la_by_family=dict(collections.Counter(D.FAMILIES[w[1]] for w in win)))


def train_model(model, data=None, out=None):
    data, out = data or OUT, out or os.path.join(OUT, "weights")
    path = os.path.join(out, model + ".json")
    if os.path.exists(path):
        return path
    os.environ["OMP_NUM_THREADS"] = "1"
    cand = model.split("_")[0]
    aug = CANDS[cand]["aug"]
    folds = train_folds(model)
    la, ir = load(data)
    z, cnt = real_windows(la, ir, folds, aug)
    Xg, yg, gcnt = R5.generated5(data)
    Xr, yr, share = R7M.real_mix(z, R5.REAL_REPEAT)
    parts_X, parts_y = [Xg, Xr], [yg, yr]
    if aug:
        Xc = clock_windows()
        parts_X.append(Xc)
        parts_y.append(np.full(len(Xc), D.FAMILIES.index("PERIODIC"), dtype=np.int64))
    X, y = np.concatenate(parts_X), np.concatenate(parts_y)
    t0 = time.time()
    p = T.train(X[:, R.cols(V.BLOCKS)], y, len(D.FAMILIES), epochs=V.EPOCHS, lr=(V.LR, V.LR / 3), seed=1, batch=512,
                hidden=(16,), cw_power=V.CW, init=None, log=lambda *a: None)
    extra = dict(name=model, round=9, candidate=cand, train_folds=sorted(folds), hidden=[16], lr=V.LR, cw_power=V.CW,
                 epochs=list(V.EPOCHS), cap=CAP, real_repeat=R5.REAL_REPEAT, truncated=aug, clock_lines=N_CLOCK if aug else 0,
                 window_runs=[NMIN, NMAX], f31="N >> 2", n_generated=int(len(yg)), n_real=int(len(yr)),
                 real_neg_share=round(share, 4), real_counts=cnt, n_train=int(len(y)), train_seconds=round(time.time() - t0),
                 data_fingerprint=fingerprint(data))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out, exist_ok=True)
    net.save(path)
    log(f"{model}: {net.shape()} {net.weight_bytes()} B; {len(y)} rows ({len(yg)} generated; real {len(yr)}, "
        f"neg share {share:.3f}; {cnt}); {round(time.time() - t0)} s")
    return path


# ----- scoring -----

def answers(p, t, ts):
    """The K window answers as the chip has them: a class, None (not sure) or
    A (abandoned); a recording that ends before K windows: the rest abandoned."""
    a = []
    for pred, mg, d, n in p[:K]:
        a.append(A if n == 0 else E._window_answer(pred, mg, t if n >= NMAX else ts))
    return a + [A] * (K - len(a))


def vote(a, rule):
    c = collections.Counter(x for x in a if x is not None and x != A)
    if len(c) != 1:
        return None
    best, n = next(iter(c.items()))
    if n >= 2:
        return best
    if rule == "V9" and n == 1 and not any(x is None for x in a):
        return best
    return None


def wire_outcome(x, t, ts, rule):
    """(answer, right / rejected) for one predicted wire."""
    a = vote(answers(x["p"], t, ts), rule)
    dg = sum(d for _, _, d, _ in x["p"]) * 2 > len(x["p"])
    if x["kind"] == "negative":
        return a, a is None or (dg and a == "PERIODIC")
    return a, a is not None and (a == x["fam"] or (dg and a == "PERIODIC"))


def score(wp, t, ts, rule):
    """Metrics over predicted wires; t / ts either numbers or per-wire (x['t'], x['ts'])."""
    per, negsrc = collections.defaultdict(lambda: [0, 0, 0]), collections.defaultdict(lambda: [0, 0])
    n = ans = ok = 0
    for x in wp:
        a, good = wire_outcome(x, x["t"] if t is None else t, x["ts"] if ts is None else ts, rule)
        x["_a"], x["_ok"] = a, good
        if x["kind"] == "negative":
            negsrc[x["source"]][0] += 1
            negsrc[x["source"]][1] += good
            continue
        n += 1
        ans += a is not None
        ok += good
        per[x["fam"]][0] += 1
        per[x["fam"]][1] += a is not None
        per[x["fam"]][2] += good
    nn = sum(v[0] for v in negsrc.values())
    nr = sum(v[1] for v in negsrc.values())
    return dict(n=n, answered=ans, correct=ok, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0,
                overall=ok / n if n else 0.0, neg=nr / nn if nn else 0.0, neg_n=nn, neg_rejected=nr,
                neg_src={s: (v[0], v[1], v[1] / v[0]) for s, v in sorted(negsrc.items())},
                per={f: tuple(v) for f, v in sorted(per.items())})


def ok_rule(m):
    return (m["awa"] >= GATE["awa"] and m["neg"] >= GATE["neg"] and
            all(r >= GATE["neg_src"] for nn, _, r in m["neg_src"].values() if nn >= GATE["src_min"]))


def choose(wp, rule):
    """ROUND9.md (round 5 / 7's rule) under the vote `rule`."""
    best = None
    for t in E.T_GRID3:
        for ts in E.T_GRID3:
            if t < GATE["t_min"] or ts < GATE["t_min"]:
                continue
            m = score(wp, t, ts, rule)
            ok = ok_rule(m)
            key = (ok, m["cov"] if ok else m["awa"] + m["neg"], t, ts)
            if best is None or key > best[0]:
                best = (key, t, ts, m)
    return best[1], best[2], best[3], best[0][0]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def predict(net, wl):
    wk = [dict(kind=x["kind"], fam=x["fam"], rel=x["rel"], wins=x["wins"][:K]) for x in wl]
    ps = V.preds(net, wk)
    out = []
    for p, x in zip(ps, wl):
        out.append(dict(kind=x["kind"], fam=x["fam"], rel=x["rel"], key=x["key"], fold=x["fold"],
                        origin=x["origin"], split=x.get("split"), source=x.get("source"), p=p["p"]))
    return out


def bootstrap(pairs, seed=BOOT_SEED, n_boot=BOOT):
    """Paired source-cluster bootstrap of (N1 - B0) in overall, coverage, AwA.
    pairs: [(key, b_answered, b_ok, n_answered, n_ok)] over LA scored wires."""
    by = collections.defaultdict(lambda: np.zeros(5))
    for key, ba, bo, na, no in pairs:
        by[key] += (1, ba, bo, na, no)
    keys = sorted(by)
    M = np.array([by[k] for k in keys])
    rng = np.random.default_rng(seed)
    d = {"overall": [], "cov": [], "awa": []}
    for _ in range(n_boot):
        s = M[rng.integers(0, len(keys), len(keys))].sum(0)
        n, ba, bo, na, no = s
        d["overall"].append((no - bo) / n)
        d["cov"].append((na - ba) / n)
        d["awa"].append((no / na if na else 0) - (bo / ba if ba else 0))
    return {k: (round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)) for k, v in d.items()}


def evaluate(wdir, data=None, emit=False):
    la, ir = load(data)
    ir_scored = [x for x in ir if x["scored"]]
    fp = fingerprint(data)
    log(f"data fingerprint {fp}; LA wires {len(la)}, IR scored {len(ir_scored)}")
    nets = {m: IntMLP.load(os.path.join(wdir, m + ".json")) for m in models()}
    for m, net in nets.items():
        assert net.meta.get("data_fingerprint") == fp, f"{m}: trained on other data"
        assert sorted(net.meta["train_folds"]) == sorted(train_folds(m)), m
    res = dict(date=time.strftime("%Y-%m-%d %H:%M:%S %Z"), fingerprint=fp, counts=counts(data))
    oof = {}
    for c, cfg in CANDS.items():
        thr, folds_out = {}, {}
        lap, irp = [], []
        for f in range(FOLDS):
            inner = []
            for g in range(FOLDS):
                if g == f:
                    continue
                net = nets[f"{c}_f{min(f, g)}g{max(f, g)}"]
                inner += predict(net, [x for x in la if x["fold"] == g])
            t, ts, mi, okk = choose(inner, cfg["vote"])
            thr[f] = (t, ts)
            outer = predict(nets[f"{c}_f{f}"], [x for x in la if x["fold"] == f])
            for x in outer:
                x["t"], x["ts"] = t, ts
            lap += outer
            ip = predict(nets[f"{c}_f{f}"], [x for x in ir_scored if x["fold"] == f])
            for x in ip:
                x["t"], x["ts"] = t, ts
            irp += ip
            mf = score(outer, t, ts, cfg["vote"])
            folds_out[f] = dict(t=t, ts=ts, inner_ok=okk, inner=dict(awa=mi["awa"], cov=mi["cov"], neg=mi["neg"]),
                                outer=dict(n=mf["n"], awa=mf["awa"], cov=mf["cov"], overall=mf["overall"], neg=mf["neg"],
                                           neg_n=mf["neg_n"]))
            log(f"{c} fold {f}: t {t} / ts {ts} (inner ok {okk}: AwA {mi['awa']:.3f} cov {mi['cov']:.3f} neg {mi['neg']:.3f}) "
                f"| outer AwA {mf['awa']:.3f} cov {mf['cov']:.3f} overall {mf['overall']:.3f} neg {mf['neg']:.3f} "
                f"(n {mf['n']} + {mf['neg_n']})")
        oof[c] = dict(la=lap, ir=irp, thr=thr, folds=folds_out)

    def full(wp, rule):
        m = score(wp, None, None, rule)
        m["ci"] = dict(awa=wilson(m["correct"], m["answered"]), cov=wilson(m["answered"], m["n"]),
                       overall=wilson(m["correct"], m["n"]), neg=wilson(m["neg_rejected"], m["neg_n"]))
        return m

    def subsets(wp, rule):
        o = {}
        for name, sel in (("sigrok", lambda x: x["origin"] == "sigrok"), ("vevor", lambda x: x["origin"] == "vevor"),
                          ("r6", lambda x: x["origin"] == "r6"), ("r7", lambda x: x["origin"] == "r7"),
                          ("fresh4_files", lambda x: x["split"] == "FRESH4")):
            q = [x for x in wp if sel(x)]
            if q:
                m = score(q, None, None, rule)
                o[name] = {k: m[k] for k in ("n", "answered", "correct", "awa", "cov", "overall", "neg", "neg_n", "per")}
        return o

    res["candidates"] = {}
    for c, cfg in CANDS.items():
        r = dict(thresholds=oof[c]["thr"], folds=oof[c]["folds"])
        for rule in ("V8", "V9"):
            r[rule] = dict(la=full(oof[c]["la"], rule), ir=full(oof[c]["ir"], rule), subsets=subsets(oof[c]["la"], rule))
        res["candidates"][c] = r
    # the declared comparison: N1 under V9 vs B0 under V8
    B, N = oof["B0"]["la"], oof["N1"]["la"]
    pairs = []
    for b, n in zip(B, N):
        assert b["rel"] == n["rel"] and b["kind"] == n["kind"]
        if b["kind"] == "negative":
            continue
        ba, bo = wire_outcome(b, b["t"], b["ts"], "V8")
        na, no = wire_outcome(n, n["t"], n["ts"], "V9")
        pairs.append((b["key"], ba is not None, bo, na is not None, no))
    mB, mN = res["candidates"]["B0"]["V8"]["la"], res["candidates"]["N1"]["V9"]["la"]
    iN = res["candidates"]["N1"]["V9"]["ir"]
    ci = bootstrap(pairs)
    gain = mN["overall"] - mB["overall"]
    # the final model: all folds, thresholds chosen on N1's pooled out-of-fold predictions
    tF, tsF, mF, okF = choose(oof["N1"]["la"], "V9")
    final = nets["N1_all"]
    sizes = dict(weight_bytes=final.weight_bytes(), shape=final.shape())
    from . import firmware as FW
    sizes["host_segments"] = {s: len(FW.program(s).code) for s in FW.SEGMENTS}
    sizes["chip_programs"] = [len(FW.chip_program(e).code) for e in range(3)]
    checks = {
        "1 overall gain >= .05 and bootstrap low > 0": bool(gain >= RULE["gain"] and ci["overall"][0] > 0),
        "2 LA AwA(N1) >= .90": bool(mN["awa"] >= RULE["awa"]),
        "3 LA negatives(N1) >= .80": bool(mN["neg"] >= RULE["neg"]),
        "4 IR AwA(N1) >= .95 (if >= 20 answers)": bool(iN["answered"] < RULE["ir_min"] or iN["awa"] >= RULE["ir_awa"]),
        "5a sizes": bool(sizes["weight_bytes"] <= 1536 and sizes["shape"] == [83, 16, 7]
                         and max(sizes["host_segments"].values()) <= 512 and max(sizes["chip_programs"]) <= 496),
    }
    replace = all(checks.values())
    res["decision"] = dict(gain_overall=round(gain, 4), bootstrap=ci, checks=checks,
                           replace_pending_tests=replace, final=dict(t=tF, ts=tsF, rule_ok=okF,
                                                                     oof_at_final_thresholds={k: mF[k] for k in ("awa", "cov", "overall", "neg")}),
                           sizes=sizes, gates_N1=dict(awa=mN["awa"] >= FINAL_GATE["awa"], cov=mN["cov"] >= FINAL_GATE["cov"],
                                                      neg=mN["neg"] >= FINAL_GATE["neg"]))
    # reference only: the shipped r6_ft (in-sample for most sources)
    r6 = IntMLP.load(V.WEIGHTS_VARLEN)
    lr6, ir6 = predict(r6, la), predict(r6, ir_scored)
    res["r6_ft_reference_in_sample"] = {rule: dict(la={k: v for k, v in score(lr6, 32, 8, rule).items() if k != "neg_src"},
                                                   ir={k: v for k, v in score(ir6, 32, 8, rule).items() if k != "neg_src"})
                                        for rule in ("V8", "V9")}
    f = lambda m: (f"AwA {m['awa']:.3f} ({m['correct']}/{m['answered']}) cov {m['cov']:.3f} ({m['answered']}/{m['n']}) "
                   f"overall {m['overall']:.3f} neg {m['neg']:.3f} ({m['neg_rejected']}/{m['neg_n']})")
    for c in CANDS:
        for rule in ("V8", "V9"):
            r = res["candidates"][c][rule]
            log(f"{c} {rule} LA: {f(r['la'])} ci {r['la']['ci']}")
            log(f"   per family (n, answered, correct): {r['la']['per']}")
            log(f"   IR: AwA {r['ir']['awa']:.3f} cov {r['ir']['cov']:.3f} (n {r['ir']['n']}) per {r['ir']['per']}")
            log(f"   subsets: " + "; ".join(f"{k} {v['awa']:.3f}/{v['cov']:.3f}/{v['overall']:.3f} (n {v['n']})"
                                            for k, v in r["subsets"].items()))
    log(f"decision: gain {gain:+.4f} bootstrap {ci}; checks {checks}; final thresholds t {tF} / ts {tsF}; sizes {sizes}")
    log(f"r6_ft reference (in-sample): " + json.dumps({k: {p: round(v[p]['overall'], 3) for p in ('la', 'ir')}
                                                       for k, v in res['r6_ft_reference_in_sample'].items()}))
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, "round9.json"), "w"), indent=1, default=str)
    json.dump(res, open(os.path.join(HERE, "round9_result.json"), "w"), indent=1, default=str)
    if emit and replace:
        import shutil
        assert final.shape() == [83, 16, 7]
        shutil.copy(V.WEIGHTS_VARLEN, os.path.join(HERE, "weights_r6_ft.json"))
        final.meta.update(name="r9_n1", window_runs=[NMIN, NMAX], threshold=tF, threshold_short=tsF,
                          selected_on="ROUND9.md: N1 on all folds; thresholds from its pooled out-of-fold predictions under V9")
        final.save(V.WEIGHTS_VARLEN)
        ram = O.emit(final, tF, tsF, K, extra=dict(model="r9_n1", weights="weights_varlen.json", vote="V9 (ROUND9.md)",
                                                   previous="r6_ft, t 32 / t_short 8 (ROUND6.md; weights_r6_ft.json)"))
        O.vectors(ram)
        log("artefacts written")
    elif emit:
        log("r6_ft kept: artefacts unchanged (ROUND9.md)")
    return res


def describe(wdir, data=None):
    """Descriptive only (asked after the rule; decides nothing): training class
    balance per family (all folds, B0 vs N1 recipe), and how often PWMBIT is
    predicted out of fold on clock windows and on short (< 128-run) windows of
    wires that are not PWMBIT, raw and at each fold's thresholds."""
    la, ir = load(data)
    out = {}
    Xg, yg, _ = R5.generated5(data)
    for c, aug in (("B0", False), ("N1", True)):
        z, _ = real_windows(la, ir, set(range(FOLDS)), aug)
        _, yr, _ = R7M.real_mix(z, R5.REAL_REPEAT)
        yc = np.full(N_CLOCK if aug else 0, D.FAMILIES.index("PERIODIC"))
        y = np.concatenate([yg, yr, yc])
        out[f"train_share_{c}"] = {D.FAMILIES[k]: round(float(np.mean(y == k)), 4) for k in range(len(D.FAMILIES))}
        out[f"train_real_unrepeated_{c}"] = {D.FAMILIES[k]: int(np.sum(z["y"] == k)) for k in range(len(D.FAMILIES))}
    out["generated_share"] = {D.FAMILIES[k]: round(float(np.mean(yg == k)), 4) for k in range(len(D.FAMILIES))}
    res = json.load(open(os.path.join(HERE, "round9_result.json")))
    for c in CANDS:
        thr = {int(k): v for k, v in res["candidates"][c]["thresholds"].items()}
        st = collections.Counter()
        for f in range(FOLDS):
            net = IntMLP.load(os.path.join(wdir, f"{c}_f{f}.json"))
            for x in predict(net, [x for x in la if x["fold"] == f and x["kind"] != "pair" and x["fam"] != "PWMBIT"]):
                t, ts = thr[f]
                grp = "clock" if x["kind"] == "clock" else ("negative" if x["kind"] == "negative" else "other")
                for pred, mg, d, n in x["p"][:K]:
                    if n == 0:
                        continue
                    ln = "full" if n >= NMAX else "short"
                    st[(grp, ln, "windows")] += 1
                    st[(grp, ln, "PWMBIT raw")] += pred == "PWMBIT"
                    st[(grp, ln, "PWMBIT answered")] += pred == "PWMBIT" and mg >= (t if n >= NMAX else ts)
                    if x["split"] == "FRESH4" and any(s in x["rel"] for s in ("mlx90614", "sht7x")):
                        st[("fresh4 mlx/sht", ln, "windows")] += 1
                        st[("fresh4 mlx/sht", ln, "PWMBIT raw")] += pred == "PWMBIT"
                        st[("fresh4 mlx/sht", ln, "PWMBIT answered")] += pred == "PWMBIT" and mg >= (t if n >= NMAX else ts)
        out[f"pwmbit_oof_{c}"] = {" / ".join(k): v for k, v in sorted(st.items())}
    log(json.dumps(out, indent=1))
    json.dump(out, open(os.path.join(HERE, "round9_describe.json"), "w"), indent=1)
    return out


def _arg(a, name, default=None):
    return a[a.index(name) + 1] if name in a else default


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "build":
        build(*a[:6], out=_arg(a, "--out"))
    elif cmd == "counts":
        log(json.dumps(counts(_arg(a, "--data")), indent=1))
    elif cmd == "fingerprint":
        log(fingerprint(_arg(a, "--data")))
    elif cmd == "models":
        log(json.dumps(models()))
    elif cmd == "train":
        train_model(a[0], _arg(a, "--data"), _arg(a, "--out"))
    elif cmd == "describe":
        describe(_arg(a, "--weights"), _arg(a, "--data"))
    elif cmd == "eval":
        evaluate(_arg(a, "--weights"), _arg(a, "--data"), emit="--emit" in a)
    else:
        sys.exit(__doc__)
