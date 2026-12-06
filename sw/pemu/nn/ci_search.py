"""Classifier search on GitHub Actions runners (.github/workflows/nn-search.yaml).

VAL and TRAIN only. This module never loads FRESH-TEST (ROUND3.md): it
refuses to start when R3_FINAL or R2_FINAL is set, it disables
sigrok_dumps.fresh_catalogue / irdb.fresh_dataset in its own process, it
never reads the OLD-TEST directories (dropped before any capture is opened),
and it checks that no capture it reads is in round3_fresh_files.txt.

    cd sw
    python -m pemu.nn.ci_search plan --grid smoke --shards 2 --out ../out/configs.json
    python -m pemu.nn.ci_search prepare SIGROK_DUMPS IRDB --out ../out/prepared
    python -m pemu.nn.ci_search run --configs ../out/configs.json --shard 0 --shards 2 \\
        --data ../out/prepared --out ../out/results
    python -m pemu.nn.ci_search merge ../out/results --summary ranking.md

A config is a dict; every key is optional (DEFAULT below):
  blocks "base,unit"   feature blocks (features.BLOCKS)
  hidden [16, 16]      hidden layer sizes
  lr 3e-3, lr2 lr/3    Adam rates of the float and the QAT phase
  epochs [40, 30]      float, QAT epochs
  l2 1e-4, batch 512, seed 1 (the training seed: init and batch order)
  cw_power 1.0         class weights (N / count) ** cw_power (needs round-3 train.py)
  aug 2                capture augmentation level (3 needs round-3 data.py)
  n_base 200, n_aug 15 generated base trials per source x recordings each
  neg false            add data.NEG3 negatives (needs round-3 data.py)
  real false           add TRAIN-REAL windows (sigrok TRAIN dirs + IRDB TRAIN brands)
  real_repeat 20       times each real window is repeated
  data_seed            train.TRAIN_SEED
Selection (ROUND3.md + amendment 1, per config): the threshold t on T_GRID
with the largest sigrok-VAL coverage at VAL AwA >= 95% and VAL negatives
rejected >= 80%, voted per wire over K windows; configs ranked the same way,
weights over MAX_BYTES last, ties -> fewer MACs. IRDB-VAL, single-window VAL
and simulation are reported beside it.
"""

import argparse
import collections
import hashlib
import inspect
import json
import os
import pickle
import random
import sys
import time
import traceback
import zlib

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL"):
    sys.exit("ci_search: refuses to run with R3_FINAL / R2_FINAL set (VAL and TRAIN only)")

import numpy as np

from . import data as D
from . import evaluate as E
from . import features as F
from . import irdb as I
from . import sigrok_dumps as S
from . import train as T


def _locked(*a, **k):
    raise PermissionError("ci_search never loads FRESH-TEST")


S.fresh_catalogue = _locked
I.fresh_dataset = _locked

HERE = os.path.dirname(os.path.abspath(__file__))
FRESH_LIST = os.path.join(HERE, "round3_fresh_files.txt")
K = 5                        # snapshots per wire (ROUND3.md)
PER_DIR = 4
SIM_SEED, SIM_BASE, SIM_AUG = 60_000_000, 40, 10       # as rounds 1-3
MAX_BYTES = 1536
TARGET_AWA, NEG_MIN = 0.95, 0.80
T_GRID = getattr(E, "T_GRID3", [0, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128])
NEG3 = list(getattr(D, "NEG3", []))

DEFAULT = dict(blocks="base,unit", hidden=[16, 16], lr=3e-3, lr2=None, epochs=[40, 30], l2=1e-4,
               batch=512, seed=1, cw_power=1.0, aug=2, n_base=200, n_aug=15, neg=False, real=False,
               real_repeat=20, data_seed=T.TRAIN_SEED, r4=None, r5=None, r6=None, r7=None)


def _grid(**axes):
    keys = list(axes)
    out = [{}]
    for k in keys:
        out = [dict(c, **{k: v}) for c in out for v in axes[k]]
    return out


GRIDS = {
    # a few minutes per config: checks the plumbing, not the classifier
    "smoke": _grid(hidden=[[8], [16]], seed=[1, 2], n_base=[12], n_aug=[4], epochs=[[4, 2]]),
    # round 3's step g (hyperparameters), on round-2 data (runs on committed code)
    "hp": _grid(blocks=["base,unit", "base,pair,unit"], hidden=[[16], [16, 16], [24]],
                lr=[3e-3, 1e-3], seed=[1, 2]),
    # data x model: real windows, augmentation level, size
    "data": _grid(real=[False, True], aug=[1, 2], hidden=[[16, 16], [24]], seed=[1, 2, 3]),
    # round-3 code only (aug 3, NEG3, cw_power): fails loudly on older code
    "r3": _grid(aug=[3], neg=[True], real=[True], blocks=["base,unit", "base,pair,unit"],
                hidden=[[16, 16], [24], [32]], lr=[3e-3, 1e-3], cw_power=[1.0, 0.5]),
}


def config_name(c):
    c = dict(DEFAULT, **c)
    if c.get("name"):
        return c["name"]
    diff = {k: v for k, v in c.items() if k != "name" and DEFAULT.get(k) != v}
    short = "_".join(f"{k}{'-'.join(map(str, v)) if isinstance(v, list) else v}"
                     for k, v in sorted(diff.items()))[:60] or "default"
    h = hashlib.sha1(json.dumps(diff, sort_keys=True).encode()).hexdigest()[:6]
    return f"{short}_{h}".replace(",", "+").replace("/", "-")


# ----- splits and the FRESH guard -----

def r3_split(rel):
    """ROUND3.md: VAL (old VAL dirs), TRAIN (half the old TEST dirs) or OLDTEST."""
    d = os.path.dirname(rel)
    if zlib.crc32(d.encode()) % 3 == 0:
        return "VAL"
    return "TRAIN" if zlib.crc32((d + "|r3").encode()) % 2 == 0 else "OLDTEST"


def fresh_paths():
    out = set()
    if os.path.exists(FRESH_LIST):
        for ln in open(FRESH_LIST):
            if ln.strip() and not ln.startswith("#"):
                out.add(ln.split()[0])
    return out


# ----- prepare: real captures (VAL + TRAIN only), IRDB, simulation -----

def _rec_job(args):
    root, entry = args
    try:
        recs, rate = S.recordings(root, entry, nmax=1022, windows=K, clkdiv="auto")
        return entry + (rate, recs)
    except Exception as e:                           # unreadable capture
        return ("skip", entry[2], str(e))


def _sim_job(args):
    src, = args
    return D.sample_set([src], SIM_BASE, SIM_AUG, SIM_SEED, mode="uniform")


def prepare(sigrok, irdb, out, workers=None):
    from concurrent.futures import ProcessPoolExecutor
    workers = workers or os.cpu_count()
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    S.PER_DIR, S.WINDOWS = PER_DIR, K
    fresh = fresh_paths()
    cat = S.catalogue(sigrok)
    keep = [e for e in cat if r3_split(e[2]) in ("VAL", "TRAIN")]
    bad = [e[2] for e in keep if e[2] in fresh]
    if bad:
        raise RuntimeError(f"FRESH-TEST files in the VAL/TRAIN catalogue: {bad[:5]}")
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_rec_job, [(sigrok, e) for e in keep], chunksize=2))
    real = [r for r in res if r[0] != "skip"]
    skipped = [r[1:] for r in res if r[0] == "skip"]
    with open(os.path.join(out, "real.pkl"), "wb") as f:
        pickle.dump(real, f)
    ir, ir_skipped = I.dataset(irdb)
    with open(os.path.join(out, "ir.pkl"), "wb") as f:
        pickle.dump(ir, f)
    sim_src = [s for s in D.SINGLE if s not in NEG3]
    with ProcessPoolExecutor(workers) as ex:
        rows = [r for rs in ex.map(_sim_job, [(s,) for s in sim_src]) for r in rs]
    np.savez_compressed(os.path.join(out, "sim.npz"), X=np.array([r[0] for r in rows], dtype=np.uint8),
                        y=np.array([r[1] for r in rows]), src=np.array([r[3] for r in rows]))
    split_n = collections.Counter((r3_split(e[2]), e[0]) for e in real)
    man = dict(K=K, per_dir=PER_DIR, catalogue=len(cat), dropped_oldtest=len(cat) - len(keep),
               real=len(real), skipped=skipped, split={f"{a}/{b}": n for (a, b), n in sorted(split_n.items())},
               ir=dict(collections.Counter(sp for *_, sp in ir)), ir_unlabelled=ir_skipped,
               sim=len(rows), seconds=round(time.time() - t0))
    json.dump(man, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    print(json.dumps(man, indent=1))
    # round 4 (ROUND4.md): TRAIN4-REAL for {"r4": NAME} configs; reads TRAIN captures only
    try:
        from . import round4
        round4.prepare_ci(sigrok, irdb, os.path.join(out, "r4"))
    except Exception:
        traceback.print_exc()
    # round 5 (ROUND5.md): TRAIN-REAL for {"r5": NAME} configs; TRAIN captures only
    try:
        from . import round5
        round5.prepare_ci(sigrok, irdb, os.path.join(out, "r5"))
    except Exception:
        traceback.print_exc()
    # round 6 (ROUND6.md): TRAIN6-REAL for {"r6": NAME} configs; the round-6 TRAIN sources only
    try:
        from . import round6
        round6.prepare_ci(sigrok, irdb, os.path.join(out, "r6"), os.path.join(out, "r5"))
    except Exception:
        traceback.print_exc()
    # round 7 (ROUND7.md): TRAIN7-REAL for {"r7": NAME} configs; round-6 TRAIN + round-7 permissive TRAIN sources only
    try:
        from . import round7
        round7.prepare_ci(sigrok, irdb, os.path.join(out, "r7"), os.path.join(out, "r5"))
    except Exception:
        traceback.print_exc()


# ----- round-3 evaluation (evaluate.py's own when present, else the same rule here) -----

def wires(cache, k=K):
    if hasattr(E, "wires"):
        return E.wires(cache, k)
    out = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "other":
            continue
        if kind == "pair":
            c = [w for w in recs[chans[0]][:k] if len(w) - 2 >= F.MIN_RUNS]
            if c:
                d = recs[chans[1]][:k]
                out.append(dict(kind="pair", fam="BUS", rel=rel, wins=c,
                                data=[d[i] if i < len(d) else [0, 6] for i in range(len(c))]))
                out.append(dict(kind="clock", fam="PERIODIC", rel=rel, wins=c, data=None))
            continue
        for ch in chans:
            ws = [w for w in recs[ch][:k] if len(w) - 2 >= F.MIN_RUNS]
            if ws:
                out.append(dict(kind=kind, fam=fam, rel=rel, wins=ws, data=None))
    return out


def wire_preds(net, wl):
    if hasattr(E, "wire_preds"):
        return E.wire_preds(net, wl)
    from .model import classify_pair
    out = []
    for wr in wl:
        ps = []
        for i, w in enumerate(wr["wins"]):
            if wr["kind"] == "pair":
                got, _, mg = classify_pair(net, w, wr["data"][i])
                ps.append((got, mg, False))
            else:
                c, mg = net.infer(net.features(w))
                ps.append((net.classes[c], mg, E.degenerate(w)))
        out.append(dict(kind=wr["kind"], fam=wr["fam"], rel=wr["rel"], p=ps))
    return out


def _answer(p, mg, t):
    return p if p not in (None, "UNKNOWN") and mg >= t else None


def vote(ps, t):
    if hasattr(E, "vote"):
        return E.vote(ps, t)
    a = [_answer(p, mg, t) for p, mg, _ in ps]
    c = collections.Counter(x for x in a if x is not None)
    if c:
        best, n = c.most_common(1)[0]
        if n > len(a) / 2:
            return best
    return None


def score_wires(wp, t, single=False):
    if hasattr(E, "score_wires"):
        return E.score_wires(wp, t, single)
    units = []
    for w in wp:
        if single:
            units += [(w["kind"], w["fam"], _answer(p, mg, t), d) for p, mg, d in w["p"]]
        else:
            dg = sum(d for _, _, d in w["p"]) * 2 > len(w["p"])
            units.append((w["kind"], w["fam"], vote(w["p"], t), dg))
    sc = [u for u in units if u[0] in ("single", "clock", "pair", "ir")]
    neg = [u for u in units if u[0] == "negative"]
    ans = sum(u[2] is not None for u in sc)
    ok = sum(u[2] is not None and (u[2] == u[1] or (u[3] and u[2] == "PERIODIC")) for u in sc)
    per = collections.defaultdict(lambda: [0, 0, 0])
    conf = collections.Counter()
    for u in sc:
        good = u[2] is not None and (u[2] == u[1] or (u[3] and u[2] == "PERIODIC"))
        per[u[1]][0] += 1
        per[u[1]][1] += u[2] is not None
        per[u[1]][2] += good
        conf[(u[1], u[2] or "abstain")] += 1
    n = len(sc)
    return dict(n=n, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0,
                overall=ok / n if n else 0.0, neg=sum(u[2] is None for u in neg) / len(neg) if neg else 0.0,
                neg_n=len(neg), per={f: tuple(v) for f, v in per.items()}, conf=conf)


def choose(wp, single=False):
    """The threshold: largest coverage with AwA >= 95% and negatives >= 80%;
    else the best AwA + negatives (ROUND3.md)."""
    best = None
    for t in T_GRID:
        m = score_wires(wp, t, single)
        ok = m["awa"] >= TARGET_AWA and m["neg"] >= NEG_MIN
        key = (ok, m["cov"] if ok else m["awa"] + m["neg"], -t)
        if best is None or key > best[0]:
            best = (key, t, m)
    return best[1], best[2]


def _jsonable(m):
    m = dict(m)
    m["conf"] = {f"{a}->{b}": n for (a, b), n in sorted(m["conf"].items())}
    m["per"] = {f: list(v) for f, v in m["per"].items()}
    return m


# ----- training -----

def real_rows(cache, ir, seed=1):
    """TRAIN-REAL features (as train3.real_rows): every TRAIN window and one
    random sub-window of it; bus clock wires PERIODIC, negatives UNKNOWN;
    IRDB TRAIN brands."""
    rng = random.Random(seed)
    X, y = [], []

    def add(w, fam):
        if len(w) - 2 < F.MIN_RUNS:
            return
        X.append(F.extract(w, ext=True, unit=True))
        y.append(D.FAMILIES.index(fam))
        n = len(w) - 2
        m = rng.randint(F.MIN_RUNS, n)
        a = rng.randint(0, n - m)
        X.append(F.extract([w[0] ^ (a & 1), 6] + w[2 + a:2 + a + m], ext=True, unit=True))
        y.append(D.FAMILIES.index(fam))

    for kind, fam, rel, chans, rate, recs in cache:
        if r3_split(rel) != "TRAIN" or kind == "other":
            continue
        if kind == "pair":
            for w in recs[chans[0]]:
                add(w, "PERIODIC")
            continue
        for c in chans:
            for w in recs[c]:
                add(w, "UNKNOWN" if kind == "negative" else fam)
    for rel, fam, w, sp in ir:
        if sp == "TRAIN":
            add(w, fam)
    return np.array(X, dtype=np.uint8).reshape(-1, 83), np.array(y, dtype=np.int64)


def check_config(c):
    c = dict(DEFAULT, **c)
    unknown = set(c) - set(DEFAULT) - {"name"}
    if unknown:
        raise ValueError(f"unknown config keys {sorted(unknown)}")
    if c["r4"]:
        from . import round4
        if c["r4"] not in round4.CANDIDATES:
            raise ValueError(f"unknown round-4 candidate {c['r4']}")
        return c
    if c["r5"]:
        from . import round5
        if c["r5"] not in round5.CANDIDATES:
            raise ValueError(f"unknown round-5 candidate {c['r5']}")
        return c
    if c["r6"]:
        from . import round6
        if c["r6"] not in round6.CANDIDATES:
            raise ValueError(f"unknown round-6 candidate {c['r6']}")
        return c
    if c["r7"]:
        from . import round7
        if c["r7"] not in round7.CANDIDATES:
            raise ValueError(f"unknown round-7 candidate {c['r7']}")
        return c
    for b in c["blocks"].split(","):
        if b not in F.BLOCKS:
            raise ValueError(f"unknown feature block {b}")
    if c["neg"] and not NEG3:
        raise ValueError("neg=true needs data.NEG3 (round-3 data.py)")
    if c["aug"] >= 3 and not NEG3:
        raise ValueError("aug=3 needs round-3 data.py (older code silently treats it as aug 2)")
    if c["cw_power"] != 1.0 and "cw_power" not in inspect.signature(T.train).parameters:
        raise ValueError("cw_power needs round-3 train.py")
    return c


def run_one(cfg, data, out, workers):
    c = check_config(cfg)
    if c["r4"]:                      # a round-4 candidate: trained here, evaluated locally (VAL4)
        from . import round4
        return round4.ci_train(c["r4"], data["dir"], out, workers)
    if c["r5"]:                      # a round-5 candidate: trained here, evaluated locally (SEL5)
        from . import round5
        return round5.ci_train(c["r5"], data["dir"], out, workers)
    if c["r6"]:                      # a round-6 candidate: trained here, evaluated locally (SEL6)
        from . import round6
        return round6.ci_train(c["r6"], data["dir"], out, workers)
    if c["r7"]:                      # a round-7 candidate: trained here, evaluated locally (SEL7)
        from . import round7
        return round7.ci_train(c["r7"], data["dir"], out, workers)
    name = config_name(cfg)
    t0 = time.time()
    srcs = D.TRAIN_SOURCES + (NEG3 if c["neg"] else [])
    X, y, _, _ = T.dataset(srcs, c["n_base"], c["n_aug"], c["data_seed"], f"ci_n{int(c['neg'])}",
                           workers=workers, aug=c["aug"])
    n_gen = len(y)
    if c["real"]:
        Xr, yr = real_rows(data["real"], data["ir"])
        X = np.concatenate([X, np.repeat(Xr, c["real_repeat"], 0)])
        y = np.concatenate([y, np.repeat(yr, c["real_repeat"], 0)])
    blocks = c["blocks"].split(",")
    cols = sum((F.BLOCKS[b] for b in blocks), [])
    kw = dict(epochs=tuple(c["epochs"]), lr=(c["lr"], c["lr2"] or c["lr"] / 3), seed=c["seed"],
              batch=c["batch"], hidden=tuple(c["hidden"]), l2=c["l2"], log=lambda *a: None)
    if "cw_power" in inspect.signature(T.train).parameters:
        kw["cw_power"] = c["cw_power"]
    t1 = time.time()
    p = T.train(X[:, cols], y, len(D.FAMILIES), **kw)
    net = T.export(p, D.FAMILIES, blocks, dict(ci_config=c, ci_name=name, hidden=list(c["hidden"])))
    t2 = time.time()
    vp = wire_preds(net, data["val_wires"])
    t, mv = choose(vp)
    ts, m1 = choose(vp, single=True)
    mi = score_wires(wire_preds(net, data["ir_val"]), t)
    sim = float(np.mean(net.infer_np(data["sim_X"].astype(np.int64))[0] == data["sim_y"]))
    held = np.isin(data["sim_src"], D.HELD_OUT)
    sim_held = float(np.mean((net.infer_np(data["sim_X"][held].astype(np.int64))[0] == data["sim_y"][held])))
    wpath = os.path.join(out, "weights", name + ".json")
    os.makedirs(os.path.dirname(wpath), exist_ok=True)
    net.meta.update(threshold=t, snapshots=K)
    net.save(wpath)
    return dict(name=name, config=c, ok=True, bytes=net.weight_bytes(), macs=net.macs(), t=t,
                val=_jsonable(mv), t_single=ts, val_single=_jsonable(m1), ir_val=_jsonable(mi), sim=sim,
                sim_held=sim_held, n_train=int(len(y)), n_generated=int(n_gen),
                seconds=dict(data=round(t1 - t0), train=round(t2 - t1), eval=round(time.time() - t2)),
                weights=os.path.relpath(wpath, out))


def load_data(d):
    real = pickle.load(open(os.path.join(d, "real.pkl"), "rb"))
    ir = pickle.load(open(os.path.join(d, "ir.pkl"), "rb"))
    fresh = fresh_paths()
    for e in real:                                   # belt and braces
        if r3_split(e[2]) not in ("VAL", "TRAIN") or e[2] in fresh:
            raise RuntimeError(f"{e[2]} is not VAL/TRAIN")
    z = np.load(os.path.join(d, "sim.npz"))
    val = [w for w in wires(real, K) if r3_split(w["rel"]) == "VAL"]
    ir_val = [dict(kind="ir", fam=f, rel=r, wins=[w], data=None) for r, f, w, sp in ir if sp == "VAL"]
    return dict(dir=d, real=real, ir=ir, val_wires=val, ir_val=ir_val, sim_X=z["X"], sim_y=z["y"], sim_src=z["src"])


def run(configs, shard, shards, data_dir, out, round_label="", workers=None):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    workers = workers or os.cpu_count()
    cfgs = json.load(open(configs))[shard::shards]
    data = load_data(data_dir)
    os.makedirs(out, exist_ok=True)
    print(f"shard {shard}/{shards}: {len(cfgs)} configs; VAL wires {len(data['val_wires'])}, "
          f"IRDB-VAL {len(data['ir_val'])}", flush=True)
    sha = os.environ.get("GITHUB_SHA", "")
    for c in cfgs:
        name = config_name(c)
        try:
            r = run_one(c, data, out, workers)
        except Exception:
            r = dict(name=name, config=c, ok=False, error=traceback.format_exc())
        r.update(round=round_label, shard=shard, sha=sha)
        json.dump(r, open(os.path.join(out, name + ".json"), "w"), indent=1)
        if r["ok"] and (r.get("r4") or r.get("r5") or r.get("r6") or r.get("r7")):
            print(f"{name}: trained {r['shape']} {r['bytes']} B in {r['seconds']} s", flush=True)
        elif r["ok"]:
            v = r["val"]
            print(f"{name}: VAL AwA {v['awa']:.3f} cov {v['cov']:.2f} neg {v['neg']:.2f} t={r['t']} "
                  f"sim {r['sim']:.3f} {r['bytes']} B {r['seconds']}", flush=True)
        else:
            print(f"{name}: FAILED\n{r['error']}", flush=True)


# ----- merge -----

def rank_key(r):
    v = r["val"]
    good = v["awa"] >= TARGET_AWA and v["neg"] >= NEG_MIN
    return (r["bytes"] <= MAX_BYTES, good, v["cov"] if good else v["awa"] + v["neg"], -r["macs"])


def merge(results_dir, summary=None, out_json=None):
    rs = []
    for dp, _, fs in os.walk(results_dir):
        for f in fs:
            if f.endswith(".json") and os.path.basename(dp) != "weights":
                try:
                    r = json.load(open(os.path.join(dp, f)))
                except ValueError:
                    continue
                if isinstance(r, dict) and "config" in r and "name" in r:
                    rs.append(r)
    r4 = [r for r in rs if r.get("ok") and r.get("r4")]
    r5 = [r for r in rs if r.get("ok") and r.get("r5")]
    r6 = [r for r in rs if r.get("ok") and r.get("r6")]
    r7 = [r for r in rs if r.get("ok") and r.get("r7")]
    ok = sorted((r for r in rs if r.get("ok") and not r.get("r4") and not r.get("r5") and not r.get("r6")
                and not r.get("r7")),
                key=rank_key, reverse=True)
    bad = [r for r in rs if not r.get("ok")]
    lines = [f"## Classifier search: {len(ok)} configs ranked ({len(bad)} failed)", "",
             "VAL only (sigrok VAL wires voted over K = 5 windows; IRDB-VAL and simulation beside). "
             f"Rule: weights <= {MAX_BYTES} B, then the largest VAL coverage with AwA >= "
             f"{TARGET_AWA:.0%} and negatives rejected >= {NEG_MIN:.0%} (else AwA + neg), ties -> fewer MACs. "
             "FRESH-TEST is never loaded here.", "",
             "| # | config | B | MACs | t | VAL AwA | cov | neg | rule met | 1-win AwA/cov | IRDB-VAL AwA/cov "
             "| sim | sim held | train s |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(ok, 1):
        v, s, ir = r["val"], r["val_single"], r["ir_val"]
        good = v["awa"] >= TARGET_AWA and v["neg"] >= NEG_MIN
        lines.append(f"| {i} | `{r['name']}` | {r['bytes']} | {r['macs']} | {r['t']} | {v['awa']:.3f} | "
                     f"{v['cov']:.2f} | {v['neg']:.2f} | {'yes' if good else 'no'} | {s['awa']:.3f}/{s['cov']:.2f} | "
                     f"{ir['awa']:.3f}/{ir['cov']:.2f} | {r['sim']:.3f} | {r['sim_held']:.3f} | "
                     f"{r['seconds']['train']} |")
    if ok:
        v = ok[0]["val"]
        lines += ["", f"VAL: {v['n']} scored wires + {v['neg_n']} negative wires. "
                  f"Best config: `{json.dumps(ok[0]['config'], sort_keys=True)}`"]
    for r in r4:
        lines += ["", f"round 4 `{r['name']}`: trained {r['shape']} {r['bytes']} B in {r['seconds']} s "
                  f"(weights {r['weights']}; evaluated locally on VAL4, ROUND4.md)"]
    for r in r5:
        lines += ["", f"round 5 `{r['name']}`: trained {r['shape']} {r['bytes']} B in {r['seconds']} s "
                  f"(weights {r['weights']}; evaluated locally on SEL5, ROUND5.md)"]
    for r in r6:
        lines += ["", f"round 6 `{r['name']}`: trained {r['shape']} {r['bytes']} B in {r['seconds']} s "
                  f"(weights {r['weights']}; evaluated locally on SEL6, ROUND6.md)"]
    for r in r7:
        lines += ["", f"round 7 `{r['name']}`: trained {r['shape']} {r['bytes']} B in {r['seconds']} s "
                  f"(weights {r['weights']}; evaluated locally on SEL7, ROUND7.md)"]
    for r in bad:
        lines += ["", f"FAILED `{r['name']}`:", "```", r["error"][-1500:], "```"]
    text = "\n".join(lines) + "\n"
    print(text)
    if summary:
        with open(summary, "a") as f:
            f.write(text)
    if out_json:
        json.dump(dict(ranked=ok, failed=bad), open(out_json, "w"), indent=1)
    return ok


# ----- plan -----

def plan(grid, configs, shards, out, github_output=None):
    if configs and configs.strip():
        cfgs = json.loads(configs)
    else:
        if grid not in GRIDS:
            raise SystemExit(f"unknown grid {grid!r}; known: {sorted(GRIDS)}")
        cfgs = GRIDS[grid]
    if not isinstance(cfgs, list) or not all(isinstance(c, dict) for c in cfgs):
        raise SystemExit("configs must be a JSON list of objects")
    for c in cfgs:
        check_config(c)                              # fail before any runner starts
    names = [config_name(c) for c in cfgs]
    if len(set(names)) != len(names):
        raise SystemExit("duplicate config names")
    n = max(1, min(shards, len(cfgs)))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(cfgs, open(out, "w"), indent=1)
    print(f"{len(cfgs)} configs over {n} shards")
    for i, nm in enumerate(names):
        print(f"  shard {i % n}: {nm}")
    if github_output:
        with open(github_output, "a") as f:
            f.write(f"shards={json.dumps(list(range(n)))}\nnshards={n}\nnconfigs={len(cfgs)}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--grid", default="smoke")
    p.add_argument("--configs", default="")
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--out", required=True)
    p.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT"))
    p = sub.add_parser("prepare")
    p.add_argument("sigrok")
    p.add_argument("irdb")
    p.add_argument("--out", required=True)
    p = sub.add_parser("run")
    p.add_argument("--configs", required=True)
    p.add_argument("--shard", type=int, required=True)
    p.add_argument("--shards", type=int, required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--round", default="")
    p = sub.add_parser("merge")
    p.add_argument("results")
    p.add_argument("--summary", default=None)
    p.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        plan(a.grid, a.configs, a.shards, a.out, a.github_output)
    elif a.cmd == "prepare":
        prepare(a.sigrok, a.irdb, a.out)
    elif a.cmd == "run":
        run(a.configs, a.shard, a.shards, a.data, a.out, a.round)
    else:
        merge(a.results, a.summary, a.json)


if __name__ == "__main__":
    main()
