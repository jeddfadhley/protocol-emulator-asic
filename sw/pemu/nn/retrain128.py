"""Retrain the round-3 architecture on 128-run windows (WIN128.md), chosen
on VAL with round 3's rule. VAL / TRAIN only; FRESH-TEST stays locked.

    cd sw && python3 -m pemu.nn.retrain128 SIGROK_DUMPS IRDB

Same as round 3 except the window: generated training windows are exactly
128 runs (data.augment nfix=128; sources, R3_SEED, aug=3, NEG3 as UNKNOWN,
500 x 65 per source as S4), TRAIN-REAL = every full 128-run window of the
TRAIN directories (K = 5 per wire) and of the IRDB-TRAIN entries (cut to 128
runs when longer, and the frame repeated after a 40 ms gap), x REAL_REPEAT.
Architecture base+pair+unit 83-16-7 (1,534 B), QAT. Variants (declared before
any result): scratch lr 3e-3 cw 1.0 / lr 1e-3 cw 1.0 / lr 3e-3 cw 0.5, and a
warm start from the round-3 float weights (lr 1e-3, 10 + 20 epochs); then one
round of hard-example mining (generated 128-run pools, MINE_SEED) on the best.
Selection: the w128 VAL rule (largest coverage at AwA >= 0.95 and negatives
>= 0.80, t on the grid; else best AwA + negatives), ties -> fewer MACs.
"""

import json
import os
import random
import sys
import time

import numpy as np

from . import data as D
from . import evaluate as E
from . import irdb as I
from . import onchip as O
from . import train as T
from . import train3 as R
from . import win128 as W
from .model import IntMLP, WEIGHTS

OUT = os.path.join(T.CACHE, "win128")
N = O.N_WIN
BLOCKS = ("base", "pair", "unit")
VARIANTS = [("w128_lr3e-3_cw1", 3e-3, 1.0, (40, 30), False),
            ("w128_lr1e-3_cw1", 1e-3, 1.0, (40, 30), False),
            ("w128_lr3e-3_cw.5", 3e-3, 0.5, (40, 30), False),
            ("w128_warm_lr1e-3", 1e-3, 1.0, (10, 20), True)]
GATE = dict(awa=0.95, neg=0.80)
WORKERS = 4


def log(*a):
    print(*a, flush=True)


def _gen_job(args):
    src, seeds, aug, salt = args
    out = []
    for seed, n_aug in seeds:
        b = D.base(src, seed)
        rng = random.Random(seed * 7 + 1 + salt)
        for _ in range(n_aug):
            w = D.augment(b, rng, aug=aug, nfix=N)
            if w is None or len(w) - 2 < N:
                continue
            out.append((O.extract(w[0] & 1, w[2:2 + N]), D.FAMILIES.index(b["family"]), seed))
    return out


def generated(n_base, n_aug, seed0=R.R3_SEED, aug=3):
    path = os.path.join(OUT, f"gen128_{seed0}_{n_base}x{n_aug}_a{aug}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"]
    from concurrent.futures import ProcessPoolExecutor
    jobs = []
    for s in R.sources(True):
        idx = list(D.SOURCES).index(s)
        seeds = [seed0 + 1000 * idx + i for i in range(n_base)]
        for k in range(0, n_base, 50):
            jobs.append((s, [(sd, n_aug) for sd in seeds[k:k + 50]], aug, 0))
    with ProcessPoolExecutor(WORKERS) as ex:
        rows = [r for rs in ex.map(_gen_job, jobs) for r in rs]
    X = np.array([r[0] for r in rows], dtype=np.uint8)
    y = np.array([r[1] for r in rows], dtype=np.int64)
    np.savez_compressed(path, X=X, y=y)
    return X, y


def real_rows(cache128, irroot):
    X, y = [], []
    for kind, fam, rel, chans, rate, recs in cache128:
        if R.r3_split(rel) != "TRAIN" or kind == "other":
            continue
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            for w in recs[c]:
                win = O.window_of(w)
                if win:
                    X.append(O.extract(*win))
                    y.append(D.FAMILIES.index(lab))
    nir = 0
    for rel, name, d in I.entries(irroot):
        fam = I.label(d)
        if fam is None or I.split(rel) != "TRAIN":
            continue
        w = I.recording(d)
        if w is not None and O.window_of(w):
            X.append(O.extract(*O.window_of(w)))
            y.append(D.FAMILIES.index(fam))
        seq = list(d)
        while len(seq) < N + 8:
            seq += [W.IR_GAP_US] + list(d)
        wr = I.recording(seq, nmax=N)
        if wr is not None and O.window_of(wr):
            X.append(O.extract(*O.window_of(wr)))
            y.append(D.FAMILIES.index(fam))
            nir += 1
    return np.array(X, dtype=np.uint8).reshape(-1, 83), np.array(y, dtype=np.int64), nir


def _fit_job(args):
    os.environ["OMP_NUM_THREADS"] = "1"
    name, data, lr, cw, epochs, init = args
    path = os.path.join(OUT, name + ".json")
    if os.path.exists(path):
        return path
    z = np.load(os.path.join(OUT, data + ".npz"))
    ini = [np.array(v) for v in json.load(open(init))["float"]] if init else None
    p = R.fit(z["X"], z["y"], BLOCKS, (16,), lr, cw, epochs, init=ini)
    R.export(p, BLOCKS, dict(hidden=[16], lr=lr, cw_power=cw, data=data, window_runs=N)).save(path)
    return path


def mine(net, rnd=1, n_base=60, n_aug=6):
    """R.mine with 128-run windows: wrong windows of a fresh generated pool,
    12 more augmentations of each wrong one's base trial."""
    from concurrent.futures import ProcessPoolExecutor
    seed0 = R.MINE_SEED + 100_000 * rnd
    jobs = []
    for s in R.sources(True):
        idx = list(D.SOURCES).index(s)
        jobs.append((s, [(seed0 + 1000 * idx + i, n_aug) for i in range(n_base)], 3, 0))
    with ProcessPoolExecutor(WORKERS) as ex:
        res = list(ex.map(_gen_job, jobs))
    wrong, tot, err = [], 0, 0
    for (s, _, _, _), rows in zip(jobs, res):
        if not rows:
            continue
        p, _ = net.infer_np(np.array([r[0] for r in rows], dtype=np.int64))
        bad = p != np.array([r[1] for r in rows])
        tot += len(rows)
        err += int(bad.sum())
        seeds = sorted({rows[i][2] for i in np.nonzero(bad)[0]})
        if seeds:
            wrong.append((s, [(sd, 12) for sd in seeds], 3, 1 + rnd))
    with ProcessPoolExecutor(WORKERS) as ex:
        add = [r for rows in ex.map(_gen_job, wrong) for r in rows]
    return (np.array([r[0] for r in add], dtype=np.uint8).reshape(-1, 83),
            np.array([r[1] for r in add], dtype=np.int64), err / max(tot, 1))


def key(rows):
    m = rows["w128"]["val"]
    ok = m["awa"] >= GATE["awa"] and m["neg"] >= GATE["neg"]
    return (ok, m["cov"] if ok else m["awa"] + m["neg"])


def main(root, irroot):
    W.guard()
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    sets = W.load_sets(root, irroot)
    _, _, c128 = W.caches(root)
    if not os.path.exists(os.path.join(OUT, "data128.npz")):
        Xg, yg = generated(500, 65)
        Xr, yr, nir = real_rows(c128, irroot)
        log(f"generated {len(yg)} windows, TRAIN-REAL {len(yr)} ({nir} IR repeated)  ({time.time() - t0:.0f}s)")
        np.savez(os.path.join(OUT, "data128.npz"), X=np.concatenate([Xg, np.repeat(Xr, R.REAL_REPEAT, 0)]),
                 y=np.concatenate([yg, np.repeat(yr, R.REAL_REPEAT, 0)]))
    jobs = [(n, "data128", lr, cw, ep, WEIGHTS if warm else None) for n, lr, cw, ep, warm in VARIANTS]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        list(ex.map(_fit_job, jobs))
    log(f"variants trained ({time.time() - t0:.0f}s)")
    results = {"round-3 winner": (WEIGHTS, W.evaluate(IntMLP.load(WEIGHTS), sets))}
    for n, *_ in VARIANTS:
        p = os.path.join(OUT, n + ".json")
        results[n] = (p, W.evaluate(IntMLP.load(p), sets))
    best = max((k for k in results if k != "round-3 winner"), key=lambda k: key(results[k][1]))
    name = best + "_m1"
    mpath = os.path.join(OUT, name + ".json")
    if not os.path.exists(mpath):
        Xm, ym, err = mine(IntMLP.load(results[best][0]))
        log(f"mining on {best}: pool error {err:.3f}, {len(ym)} hard windows")
        z = np.load(os.path.join(OUT, "data128.npz"))
        np.savez(os.path.join(OUT, "data128_m1.npz"), X=np.concatenate([z["X"], Xm]), y=np.concatenate([z["y"], ym]))
        v = next(v for v in VARIANTS if v[0] == best)
        _fit_job((name, "data128_m1", v[1], v[2], (10, 20), results[best][0]))
    results[name] = (mpath, W.evaluate(IntMLP.load(mpath), sets))
    for k, (p, rows) in results.items():
        W.report(k, IntMLP.load(p), rows)
    win = max((k for k in results if k != "round-3 winner"), key=lambda k: key(results[k][1]))
    log(f"\nwinner on w128 VAL: {win}  t={results[win][1]['w128']['t']}")
    summary = {k: {v: dict(t=r["t"], **{m: {x: r[m][x] for x in ("awa", "cov", "neg", "n", "neg_n")}
                                         for m in ("val", "val_t16", "val1") if m in r},
                           **({"sim": r["sim"]} if "sim" in r else {}))
                   for v, r in rows.items()} for k, (p, rows) in results.items()}
    json.dump(dict(winner=win, path=results[win][0], summary=summary),
              open(os.path.join(OUT, "retrain128.json"), "w"), indent=1)
    return win, results


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
