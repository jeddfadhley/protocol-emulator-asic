"""The classifier's data gate: simulated and real-capture evaluation.

The seeds, counts and settings are declared in sw/tests/test_nn.py (before
the study was run); `python3 sw/tests/test_nn.py` runs the full study and
prints the tables. Everything here is the integer model (IntMLP.infer_np,
checked equal to IntMLP.infer by the tests).
"""

import collections
import math
import os
import random

import numpy as np

from . import data as D
from . import features as F
from . import sigrok_dumps as S
from .model import IntMLP, classify_pair


def confusion(true, pred, labels_t, labels_p):
    M = np.zeros((len(labels_t), len(labels_p)), dtype=int)
    for t, p in zip(true, pred):
        M[labels_t.index(t), labels_p.index(p)] += 1
    return M


def table(M, labels_t, labels_p, title=""):
    w = max(7, max(len(x) for x in labels_p) + 1)
    out = [title, " " * 9 + "".join(f"{p[:w - 1]:>{w}}" for p in labels_p) + f"{'acc':>{w}}"]
    for i, t in enumerate(labels_t):
        n = M[i].sum()
        j = labels_p.index(t) if t in labels_p else None
        acc = f"{M[i, j] / n:.3f}" if n and j is not None else "-"
        out.append(f"{t[:8]:8s} " + "".join(f"{v:>{w}}" for v in M[i]) + f"{acc:>{w}}")
    return "\n".join(out)


# ----- simulated -----

def sim_rows(sources, n_base, n_aug, seed0, nmax=1022, mode=None):
    rows = []
    for s in sources:
        rows += D.sample_set([s], n_base, n_aug, seed0, nmax=nmax, mode=mode)
    return rows


def simulated(net, rows):
    """Per-source and overall family accuracy on sim_rows()."""
    sources = list(dict.fromkeys(r[3] for r in rows))
    X = np.array([r[0] for r in rows], dtype=np.int64)
    y = np.array([r[1] for r in rows])
    src = np.array([r[3] for r in rows])
    p, mg = net.infer_np(X)
    per = {s: float(np.mean(p[src == s] == y[src == s])) for s in sources}
    true = [D.FAMILIES[i] for i in y]
    pred = [net.classes[i] for i in p]
    return dict(acc=float(np.mean(p == y)), n=len(y), per_source=per,
                confusion=confusion(true, pred, D.FAMILIES, net.classes), X=X, y=y, src=src,
                margin=mg, pred=p)


def simulated_fine(net, n_base, n_aug, seed0, nmax=1022):
    rows = D.sample_set(D.FINE_SOURCES, n_base, n_aug, seed0, nmax=nmax)
    X = np.array([r[0] for r in rows], dtype=np.int64)
    y = np.array([net.classes.index(r[2]) for r in rows])
    p, _ = net.infer_np(X)
    true = [net.classes[i] for i in y]
    pred = [net.classes[i] for i in p]
    per = {c: float(np.mean(p[y == k] == k)) for k, c in enumerate(net.classes) if np.any(y == k)}
    return dict(acc=float(np.mean(p == y)), n=len(y), per_class=per,
                confusion=confusion(true, pred, net.classes, net.classes))


def simulated_pairs(net, n_base, seed0, margin_min=0):
    """Two-wire buses (I2C, SPI, PS/2): BUS expected; UART beside an idle
    wire: not BUS."""
    res = collections.Counter()
    for src in ["i2c_scl", "spi_sck", "ps2_clk"]:
        for i in range(n_base):
            b = D.base(src, seed0 + 1000 * list(D.SOURCES).index(src) + i)
            rng = random.Random(seed0 + i)
            n = rng.choice([127, 1022])
            # both wires stretched together: one rate, one start
            ca, cb = _pair_words(b, rng, n)
            if ca is None or cb is None:
                continue
            got = classify_pair(net, ca, cb, margin_min)[0]
            res[(src, got == "BUS")] += 1
    return res


def _pair_words(b, rng, n):
    """Both wires of a two-wire trial on one timeline (phases 1, 2, 1, ...),
    stretched to one random rate, recorded to n runs each."""
    target = math.exp(rng.uniform(math.log(7), math.log(30000)))
    s = target / b["unit"]
    phases_b = [(ts, end) for (_, ts, end) in b["other"]]
    ta, tb, t0 = [], [], 0
    for i in range(200):
        (ea, enda), (eb, endb) = b["phases"][i % 2], phases_b[i % 2]
        ta += [t0 + x for x in (ea[:-1] if len(ea) % 2 else ea)]
        tb += [t0 + x for x in (eb[:-1] if len(eb) % 2 else eb)]
        t0 += max(enda, endb) * rng.uniform(1.0, 1.1)
        if len(ta) > n + 2:
            break
    return (S.record(b["idle"], [int(round(x * s)) for x in ta], max_runs=n),
            S.record(b["other_idle"], [int(round(x * s)) for x in tb], max_runs=n))


# ----- real captures -----

def real_cache(root, clkdiv="auto", nmax=1022, cache_dir=None, log=None):
    """[(kind, family, relpath, channels, rate, {channel: [words, ...]})] for
    the whole catalogue (cached: reading the captures is the slow part)."""
    import pickle
    from .train import CACHE
    path = os.path.join(cache_dir or CACHE, f"real_{clkdiv}_{nmax}_{S.PER_DIR}_{S.WINDOWS}.pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    out = []
    for entry in S.catalogue(root):
        try:
            recs, rate = S.recordings(root, entry, nmax=nmax, clkdiv=clkdiv)
        except Exception as e:                       # unreadable capture
            if log:
                log(f"skip {entry[2]}: {e}")
            continue
        out.append(entry + (rate, recs))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(out, f)
    return out


def real(net, cache, margin_min=0):
    """Classify every recording of real_cache(). Rows:
    (kind, family, relpath, channels, rate, pred, margin, runs)."""
    out = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "pair":
            ca, da = recs[chans[0]], recs[chans[1]]
            for k in range(len(ca)):
                c = ca[k]
                d = da[k] if k < len(da) else [0, 6]
                if len(c) - 2 < F.MIN_RUNS:
                    continue
                got, _, mg = classify_pair(net, c, d, margin_min)
                out.append(("pair", "BUS", rel, chans, rate, got, mg, len(c) - 2))
                c_cls, c_mg = net.infer(net.features(c))
                out.append(("clock", "PERIODIC", rel, chans[:1], rate, net.classes[c_cls], c_mg,
                            len(c) - 2))
            continue
        for c in chans:
            for w in recs[c]:
                if len(w) - 2 < F.MIN_RUNS:
                    continue
                k, mg = net.infer(net.features(w))
                pred = net.classes[k]
                if margin_min and mg < margin_min:
                    pred = "UNKNOWN"
                out.append((kind, fam, rel, (c,), rate, pred, mg, len(w) - 2))
    return out


def calibration(rows, edges=(0, 8, 16, 32, 64, 256)):
    """Accuracy of scored real recordings by margin band: is the margin a
    confidence?"""
    sc = [r for r in rows if r[0] in ("single", "clock")]
    out = []
    for lo, hi in zip(edges, edges[1:]):
        sel = [r for r in sc if lo <= r[6] < hi]
        if sel:
            out.append((lo, hi, len(sel), float(np.mean([r[1] == r[5] for r in sel]))))
    return out


def summarise_real(rows, classes, margin_min):
    scored = [r for r in rows if r[0] in ("single", "clock", "pair")]
    fams = [f for f in D.FAMILIES if f != "UNKNOWN"] + ["BUS"]
    labels_p = list(classes) + ["BUS", "other"]
    true = [r[1] for r in scored]
    pred = [r[5] if r[5] in labels_p else "other" for r in scored]
    M = confusion(true, pred, fams, labels_p)
    acc = float(np.mean([t == p for t, p in zip(true, pred)])) if scored else 0.0
    per = {f: (float(np.mean([p == f for t, p in zip(true, pred) if t == f])),
               sum(1 for t in true if t == f)) for f in fams if f in true}
    macro = float(np.mean([a for a, _ in per.values()])) if per else 0.0
    neg = [r for r in rows if r[0] == "negative"]
    neg_ok = [r[5] == "UNKNOWN" or r[6] < margin_min for r in neg]
    other = collections.defaultdict(collections.Counter)
    for r in rows:
        if r[0] == "other":
            other[r[1]][r[5] + ("?" if r[6] < margin_min else "")] += 1
    return dict(acc=acc, macro=macro, n=len(scored), per=per, confusion=M, fams=fams,
                labels_p=labels_p, neg_n=len(neg), neg_ok=float(np.mean(neg_ok)) if neg else 0.0,
                other=other)
