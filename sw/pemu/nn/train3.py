"""Round 3 training (ROUND3.md): broader augmentation (data.py aug=3), the
NEG3 negatives as the UNKNOWN class, real recordings in training
(TRAIN-REAL: half of the old TEST directories, and official-IRDB TRAIN
brands), >= 1M generated windows, hard-example mining on generated pools,
QAT, a small hyperparameter search. Everything is chosen on VAL.

FRESH-TEST is never touched here.
"""

import os
import random
import zlib

import numpy as np

from . import data as D
from . import features as F
from . import train as T

R3_SEED = 70_000_000          # generated training pools (round 3)
MINE_SEED = 71_000_000        # mining pools (generated; never real data)
REAL_REPEAT = 20              # real training windows are rare: repeat them
ALL_COLS = 83


def r3_split(rel):
    """ROUND3.md: VAL (the old VAL dirs), TRAIN (half the old TEST dirs) or
    OLDTEST (the other half)."""
    d = os.path.dirname(rel)
    if zlib.crc32(d.encode()) % 3 == 0:
        return "VAL"
    return "TRAIN" if zlib.crc32((d + "|r3").encode()) % 2 == 0 else "OLDTEST"


def sources(neg=True):
    return D.TRAIN_SOURCES + (D.NEG3 if neg else [])


def generated(n_base, n_aug, aug=3, neg=True, seed=R3_SEED, workers=8):
    """(X [n, 83], y) generated windows, cached by train.dataset."""
    X, y, _, src = T.dataset(sources(neg), n_base, n_aug, seed, f"r3n{int(neg)}", aug=aug,
                             workers=workers)
    return X, y


def real_rows(cache, ir, part="TRAIN", seed=1):
    """Features of real TRAIN-REAL windows: every window, plus one random
    sub-window (16..all runs) of each, labelled by the catalogue; bus clock
    wires as PERIODIC, negatives as UNKNOWN; IRDB entries of that split."""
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
        sub = [w[0] ^ (a & 1), 6] + w[2 + a:2 + a + m]
        X.append(F.extract(sub, ext=True, unit=True))
        y.append(D.FAMILIES.index(fam))

    for kind, fam, rel, chans, rate, recs in cache:
        if r3_split(rel) != part or kind == "other":
            continue
        if kind == "pair":
            for w in recs[chans[0]]:
                add(w, "PERIODIC")
            continue
        for c in chans:
            for w in recs[c]:
                add(w, "UNKNOWN" if kind == "negative" else fam)
    for rel, fam, w, sp in ir:
        if sp == part:
            add(w, fam)
    return np.array(X, dtype=np.uint8).reshape(-1, ALL_COLS), np.array(y, dtype=np.int64)


def cols(blocks):
    return sum((F.BLOCKS[b] for b in blocks), [])


def fit(X, y, blocks=("base", "unit"), hidden=(16, 16), lr=3e-3, cw_power=1.0, epochs=(40, 30),
        seed=1, init=None, batch=512, log=lambda *a: None):
    c = cols(blocks)
    p = T.train(X[:, c], y, len(D.FAMILIES), epochs=epochs, lr=(lr, lr / 3), seed=seed,
                batch=batch, hidden=hidden, cw_power=cw_power, init=init, log=log)
    return p


def export(p, blocks, extra=None):
    return T.export(p, D.FAMILIES, list(blocks), extra)


def _mine_job(args):
    src, seeds, aug = args
    out = []
    for seed, k in seeds:
        b = D.base(src, seed)
        rng = random.Random(seed * 13 + 7 + k)
        for _ in range(12):
            w = D.augment(b, rng, aug=aug)
            if w is None or len(w) - 2 < F.MIN_RUNS:
                continue
            out.append((F.extract(w, ext=True, unit=True), D.FAMILIES.index(b["family"]), seed))
    return out


def mine(net, n_base=60, n_aug=6, aug=3, rnd=0, workers=8):
    """One mining round: a fresh generated pool (MINE_SEED + round), the
    windows the model gets wrong, and 12 more augmentations of each wrong
    one's base trial. Returns (X, y) to add, and the pool error rate."""
    from concurrent.futures import ProcessPoolExecutor
    seed0 = MINE_SEED + 100_000 * rnd
    srcs = sources(True)
    pool = []
    for s in srcs:
        idx = list(D.SOURCES).index(s)
        pool.append((s, [seed0 + 1000 * idx + i for i in range(n_base)]))
    # generate the pool with base seeds remembered
    jobs = [(s, [(sd, 0) for sd in seeds], aug) for s, seeds in pool]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_mine_job, jobs))
    wrong = []
    tot = err = 0
    for (s, seeds), rows in zip(pool, res):
        if not rows:
            continue
        X = np.array([r[0] for r in rows], dtype=np.int64)
        y = np.array([r[1] for r in rows])
        p, _ = net.infer_np(X)
        bad = p != y
        tot += len(y)
        err += int(bad.sum())
        bad_seeds = sorted({rows[i][2] for i in np.nonzero(bad)[0]})
        if bad_seeds:
            wrong.append((s, [(sd, 1 + rnd) for sd in bad_seeds], aug))
    with ProcessPoolExecutor(workers) as ex:
        add = [r for rows in ex.map(_mine_job, wrong) for r in rows]
    X = np.array([r[0] for r in add], dtype=np.uint8).reshape(-1, ALL_COLS)
    y = np.array([r[1] for r in add], dtype=np.int64)
    return X, y, err / max(tot, 1)
