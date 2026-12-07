"""Variable-length on-chip windows (VARLEN-PLAN.md, VARLEN.md): windows of
N_MIN..128 runs closed at 128 runs or at a 65,536-tick timeout
(onchip.capture), features by onchip.extract (bit-exact with
features.extract for every N), two thresholds (t for N = 128, t_short below).
VAL / TRAIN only (ROUND3.md honesty rules): FRESH-TEST and FRESH-IR stay
locked (R3_FINAL is never set); OLD-TEST is reported for continuity only.

    cd sw && python3 -m pemu.nn.varlen SIGROK_DUMPS IRDB            # train + report
    cd sw && python3 -m pemu.nn.varlen SIGROK_DUMPS IRDB --emit      # + artefacts

Declared variants (VARLEN.md, before any result): f[31] = N >> 2 ("len") vs
f[31] constant ("const": trained with f[31] = 32, then the f[31] weights are
folded into the biases, so the chip's N >> 2 is ignored exactly); minimum
32 vs 48 runs (2 x 2), lr 3e-3, class weights 1, epochs (40, 30), 83-16-7;
then one round of hard-example mining on the best. Selection: round 3's
rule on chip-VAL over the t x t_short grid (T_GRID3 x T_GRID3): the largest
coverage at AwA >= 0.95 and negatives >= 0.80 (voted per wire, K = 5), else
the best AwA + negatives; ties -> smaller t, then smaller t_short.
"""

import json
import os
import pickle
import random
import sys
import time

import numpy as np

from . import data as D
from . import evaluate as E
from . import features as F
from . import irdb as I
from . import onchip as O
from . import sigrok_dumps as S
from . import train as T
from . import train3 as R
from . import win128 as W
from .model import IntMLP

OUT = os.path.join(T.CACHE, "varlen")
DIR = os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(DIR, "weights128.json")
WEIGHTS_VARLEN = os.path.join(DIR, "weights_varlen.json")
K = 5
NMAX = O.N_WIN
BLOCKS = ("base", "pair", "unit")
LR, CW, EPOCHS = 3e-3, 1.0, (40, 30)
VARIANTS = [("vl32_len", 32, False), ("vl32_const", 32, True),
            ("vl48_len", 48, False), ("vl48_const", 48, True)]
GATE = dict(awa=0.95, cov=0.70, neg=0.80, sim=0.95)
N_BASE, N_AUG = 500, 65               # generated windows per source (as retrain128)
NEG_SHORT_AUG = 20                    # extra NEG3 windows of N_MIN..127 runs per base
NEG_SHORT_REPEAT = 2                  # real negative windows < 128 runs: x REAL_REPEAT x this
SIMVAR_SEED = 60_500_000
WORKERS = 4


def log(*a):
    print(*a, flush=True)


# ----- chip-faithful data sets -----

def chip_cache(root, nmin):
    """[(kind, fam, rel, chans, rate, recs)] for the round 1-2 catalogue, gap-cut
    windows as the chip captures them (S.recordings(nmin=...)), CLKDIV auto."""
    path = os.path.join(OUT, f"chip_auto_{nmin}_{S.PER_DIR}_w{K}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    out = []
    for entry in S.catalogue(root):
        try:
            recs, rate = S.recordings(root, entry, nmax=NMAX, windows=K, clkdiv="auto", nmin=nmin)
        except Exception:
            continue
        out.append(entry + (rate, recs))
    os.makedirs(OUT, exist_ok=True)
    pickle.dump(out, open(path, "wb"))
    return out


def wires(cache, part):
    """Per wire of split `part` (train3.r3_split): kind, fam, rel and its
    windows [dict(f, n, deg, df, nb) or None (abandoned)]. A wire is scored if
    its capture holds >= 16 runs (as win128: the same wires as round 3)."""
    out = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "other" or R.r3_split(rel) != part:
            continue
        cs = chans[:1] if kind == "pair" else chans
        for c in cs:
            if recs.get(("n", c), 0) < F.MIN_RUNS:
                continue
            ws = []
            for i, w in enumerate(recs[c]):
                if w is None:
                    ws.append(None)
                    continue
                d = dict(f=O.extract(*O.window_of(w, 1)), n=len(w) - 2, deg=E.degenerate(w))
                if kind == "pair":
                    dw = recs[chans[1]][i]
                    d["nb"] = len(dw) - 2
                    d["df"] = F.extract(dw, ext=True, unit=True)
                ws.append(d)
            if kind == "pair":
                out.append(dict(kind="pair", fam="BUS", rel=rel, wins=ws))
                out.append(dict(kind="clock", fam="PERIODIC", rel=rel, wins=ws))
            else:
                out.append(dict(kind=kind, fam=fam, rel=rel, wins=ws))
    return out


def ir_ticks(d):
    """Edge times (ticks, CLKDIV auto as irdb.recording) of one raw entry."""
    t = np.cumsum([0] + list(d)).astype(np.float64)
    clocks = t * S.CLK_HZ / 1e6
    dd = np.diff(clocks)
    div = next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                if np.sum(dd / (v + 1) > 65535) <= len(dd) // 32), 1023)
    return S.to_ticks(t, 1e6, div).tolist()


def ir_wires(irroot, nmin, part):
    """IRDB single frames (K = 1): each labelled raw entry captured as the chip
    would (marks low, idle high: level 1 before the first edge); the first
    window, or abstain if the frame has fewer than nmin runs."""
    out = []
    for rel, name, d in I.entries(irroot):
        fam = I.label(d)
        if fam is None or I.split(rel) != part or I.recording(d) is None:
            continue
        ws = O.capture(1, ir_ticks(d), nmin, 1, NMAX)
        win = []
        for w in ws:
            win.append(None if w is None else dict(f=O.extract(*O.window_of(w[2], 1)), n=len(w[2]) - 2,
                                                   deg=False))
        out.append(dict(kind="ir", fam=fam, rel=rel, wins=win))
    return out


def _sim_job(args):
    src, seeds, lo, hi, n_aug = args
    X, y = [], []
    for seed in seeds:
        b = D.base(src, seed, "uniform")
        rng = random.Random(seed * 7 + 1)
        for _ in range(n_aug):
            n = rng.randint(lo, hi)
            w = D.augment(b, rng, nmax=n, nmin=n)
            if w is None or len(w) - 2 < n:
                continue
            X.append(O.extract(w[0] & 1, w[2:2 + n]))
            y.append(D.FAMILIES.index(b["family"]))
    return X, y


def sim_var(nmin):
    """Round 3's simulation sources, N uniform in nmin..128 (reported, not a gate)."""
    path = os.path.join(OUT, f"simvar_{nmin}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"]
    srcs = [s for s in D.SINGLE if s not in D.NEG3]
    jobs = [(s, [SIMVAR_SEED + 1000 * list(D.SOURCES).index(s) + i for i in range(W.SIM_BASE)], nmin, NMAX,
             W.SIM_AUG) for s in srcs]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        res = list(ex.map(_sim_job, jobs))
    X = np.array([x for r in res for x in r[0]], dtype=np.int64)
    y = np.array([v for r in res for v in r[1]])
    np.savez(path, X=X, y=y)
    return X, y


def load_sets(root, irroot, nmin):
    path = os.path.join(OUT, f"sets_{nmin}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    t0 = time.time()
    c = chip_cache(root, nmin)
    sets = dict(val=wires(c, "VAL"), old=wires(c, "OLDTEST"), irval=ir_wires(irroot, nmin, "VAL"))
    p128 = os.path.join(OUT, "sim128.npz")
    if not os.path.exists(p128):
        X, y = W.sim128([s for s in D.SINGLE if s not in D.NEG3], W.SIM_BASE, W.SIM_AUG, W.SIM_SEED)
        np.savez(p128, X=X, y=y)
    z = np.load(p128)
    sets["sim128"] = (z["X"], z["y"])
    sets["simvar"] = sim_var(nmin)
    v = sets["val"]
    nw = [w for x in v for w in x["wins"]]
    log(f"[nmin {nmin}] VAL wires {sum(x['kind'] != 'negative' for x in v)} + negatives "
        f"{sum(x['kind'] == 'negative' for x in v)}; windows {len(nw)} (128 runs: "
        f"{sum(w is not None and w['n'] == NMAX for w in nw)}, shorter: "
        f"{sum(w is not None and w['n'] < NMAX for w in nw)}, abandoned: {sum(w is None for w in nw)}); "
        f"wires with no window: {sum(not x['wins'] for x in v)}; IRDB-VAL {len(sets['irval'])} entries "
        f"({sum(bool(x['wins']) and x['wins'][0] is not None for x in sets['irval'])} with a window)  "
        f"({time.time() - t0:.0f}s)")
    pickle.dump(sets, open(path, "wb"))
    return sets


# ----- predictions and scoring over (t, t_short) -----

def preds(net, wl):
    """Per wire: [(pred, margin, degenerate, n)] per window; an abandoned
    window or a wire with no window: an abstention."""
    rows = [w for x in wl for w in x["wins"] if w is not None]
    if rows:
        c, m = net.infer_np(np.array([w["f"] for w in rows], dtype=np.int64))
        drows = [w for w in rows if "df" in w]
        if drows:
            dc, dm = net.infer_np(np.array([w["df"] for w in drows], dtype=np.int64))
    k = kd = 0
    out = []
    for x in wl:
        ps = []
        for w in x["wins"]:
            if w is None:
                ps.append(("UNKNOWN", 0, False, 0))
                continue
            name, mg = net.classes[c[k]], int(m[k])
            k += 1
            if x["kind"] in ("pair", "clock") and "df" in w:
                nb_, ndn, mgd = w["nb"], net.classes[dc[kd]], int(dm[kd])
                kd += 1
                if x["kind"] == "pair":
                    if name == "PERIODIC" and nb_ >= 4:
                        ps.append(("BUS", mg, False, w["n"]))
                    elif ndn == "PERIODIC" and w["n"] >= 4:
                        ps.append(("BUS", mgd, False, w["n"]))
                    else:
                        ps.append(("+".join(sorted({name, ndn})), min(mg, mgd), False, w["n"]))
                    continue
            ps.append((name, mg, w["deg"], w["n"]))
        out.append(dict(kind=x["kind"], fam=x["fam"], rel=x["rel"], p=ps or [("UNKNOWN", 0, False, 0)]))
    return out


def score(wp, t, ts, single=False):
    """E.score_wires with t for full windows and ts for shorter ones."""
    q = [dict(w, p=[(p, 1 if mg >= (t if n >= NMAX else ts) else -1, d) for p, mg, d, n in w["p"]]) for w in wp]
    return E.score_wires(q, 0, single)


def choose(wp, same=False):
    """Round 3's rule over T_GRID3 x T_GRID3 (same=True: t_short = t)."""
    best = None
    for t in E.T_GRID3:
        for ts in ([t] if same else E.T_GRID3):
            m = score(wp, t, ts)
            ok = m["awa"] >= GATE["awa"] and m["neg"] >= GATE["neg"]
            key = (ok, m["cov"] if ok else m["awa"] + m["neg"], -t, -ts)
            if best is None or key > best[0]:
                best = (key, t, ts, m)
    return best[1], best[2], best[3]


def evaluate(net, sets):
    pv = preds(net, sets["val"])
    t, ts, m = choose(pv)
    t1, _, m1 = choose(pv, same=True)
    r = dict(t=t, ts=ts, val=m, val_same=dict(t=t1, **m1), val1=score(pv, t, ts, single=True),
             old=score(preds(net, sets["old"]), t, ts), ir=score(preds(net, sets["irval"]), t, ts))
    for k in ("sim128", "simvar"):
        X, y = sets[k]
        r[k] = float(np.mean(net.infer_np(X)[0] == y))
    return r


def fmt(m):
    return f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"


def report(name, net, r):
    log(f"{name:22s} {net.weight_bytes():5d} B | t {r['t']:3d} ts {r['ts']:3d} | VAL {fmt(r['val'])} | "
        f"t_short=t (t {r['val_same']['t']}): {fmt(r['val_same'])} | 1-window {fmt(r['val1'])} | "
        f"IRDB-VAL {r['ir']['awa']:.3f} / {r['ir']['cov']:.3f} | sim128 {r['sim128']:.3f} simvar "
        f"{r['simvar']:.3f} | OLD-TEST {fmt(r['old'])}")


def key(r):
    m = r["val"]
    ok = m["awa"] >= GATE["awa"] and m["neg"] >= GATE["neg"]
    return (ok, m["cov"] if ok else m["awa"] + m["neg"])


# ----- training data -----

def _gen_job(args):
    src, seeds, lo, hi, n_aug, salt = args
    out = []
    for seed in seeds:
        b = D.base(src, seed)
        rng = random.Random(seed * 7 + 1 + salt)
        for _ in range(n_aug):
            n = rng.randint(lo, hi)
            w = D.augment(b, rng, aug=3, nfix=n)
            if w is None or len(w) - 2 < lo:
                continue
            out.append((O.extract(w[0] & 1, w[2:2 + n]), D.FAMILIES.index(b["family"]), seed))
    return out


def _pool(jobs):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        return list(ex.map(_gen_job, jobs))


def generated(nmin, seed0=R.R3_SEED):
    """N_BASE x N_AUG windows per source, N uniform in nmin..128, plus
    NEG_SHORT_AUG short (nmin..127) windows per NEG3 base."""
    path = os.path.join(OUT, f"gen_{nmin}_{seed0}_{N_BASE}x{N_AUG}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"]
    jobs = []
    for s in R.sources(True):
        idx = list(D.SOURCES).index(s)
        seeds = [seed0 + 1000 * idx + i for i in range(N_BASE)]
        for k in range(0, N_BASE, 50):
            jobs.append((s, seeds[k:k + 50], nmin, NMAX, N_AUG, 0))
            if s in D.NEG3:
                jobs.append((s, seeds[k:k + 50], nmin, NMAX - 1, NEG_SHORT_AUG, 5))
    rows = [r for rs in _pool(jobs) for r in rs]
    X = np.array([r[0] for r in rows], dtype=np.uint8)
    y = np.array([r[1] for r in rows], dtype=np.int64)
    np.savez_compressed(path, X=X, y=y)
    return X, y


def real_rows(cache, irroot, nmin):
    """TRAIN-REAL: every chip window of the TRAIN directories (bus clocks as
    PERIODIC, negatives as UNKNOWN; negative windows < 128 runs oversampled)
    and the first chip window of each IRDB-TRAIN entry; x REAL_REPEAT."""
    X, y, rep = [], [], []
    for kind, fam, rel, chans, rate, recs in cache:
        if R.r3_split(rel) != "TRAIN" or kind == "other":
            continue
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            for w in recs[c]:
                if w is None:
                    continue
                X.append(O.extract(*O.window_of(w, 1)))
                y.append(D.FAMILIES.index(lab))
                rep.append(R.REAL_REPEAT * (NEG_SHORT_REPEAT if kind == "negative" and len(w) - 2 < NMAX else 1))
    nir = 0
    for x in ir_wires(irroot, nmin, "TRAIN"):
        for w in x["wins"]:
            if w is not None:
                X.append(w["f"])
                y.append(D.FAMILIES.index(x["fam"]))
                rep.append(R.REAL_REPEAT)
                nir += 1
    X = np.array(X, dtype=np.uint8).reshape(-1, 83)
    y = np.array(y, dtype=np.int64)
    rep = np.array(rep)
    return np.repeat(X, rep, 0), np.repeat(y, rep, 0), len(y), nir


def fold_const(net):
    """f[31] trained as the constant 32: fold its weights into the biases
    (exact in integers), so whatever the chip writes into f[31] is ignored."""
    d = net.to_dict()
    W1, b1 = d["layers"][0]["W"], d["layers"][0]["b"]
    for n in range(len(W1)):
        b1[n] += W1[n][31] * 32
        W1[n][31] = 0
    d["f31"] = "constant (folded into the biases)"
    return IntMLP(d)


def _fit_job(args):
    os.environ["OMP_NUM_THREADS"] = "1"
    name, data, const, lr, cw, epochs, init = args
    path = os.path.join(OUT, name + ".json")
    if os.path.exists(path):
        return path
    z = np.load(os.path.join(OUT, data + ".npz"))
    X = z["X"].copy()
    if const:
        X[:, 31] = 32
    ini = [np.array(v) for v in json.load(open(init))["float"]] if init else None
    p = R.fit(X, z["y"], BLOCKS, (16,), lr, cw, epochs, init=ini)
    net = R.export(p, BLOCKS, dict(hidden=[16], lr=lr, cw_power=cw, data=data, window_runs=[int(data[4:6]), NMAX],
                                   f31="constant" if const else "N >> 2"))
    if const:
        net = fold_const(net)
    net.save(path)
    return path


def dataset(root, irroot, nmin, t0):
    name = f"data{nmin}"
    if not os.path.exists(os.path.join(OUT, name + ".npz")):
        Xg, yg = generated(nmin)
        Xr, yr, nr, nir = real_rows(chip_cache(root, nmin), irroot, nmin)
        log(f"[nmin {nmin}] generated {len(yg)} windows; TRAIN-REAL {nr} windows ({nir} IRDB frames), "
            f"{len(yr)} after repeats  ({time.time() - t0:.0f}s)")
        np.savez(os.path.join(OUT, name + ".npz"), X=np.concatenate([Xg, Xr]), y=np.concatenate([yg, yr]))
    return name


def mine(net, nmin, n_base=60, n_aug=6, rnd=1):
    """One mining round: a fresh generated pool (MINE_SEED, N uniform in
    nmin..128), the windows the model gets wrong, 12 more augmentations of
    each wrong one's base trial."""
    seed0 = R.MINE_SEED + 100_000 * rnd
    jobs = [(s, [seed0 + 1000 * list(D.SOURCES).index(s) + i for i in range(n_base)], nmin, NMAX, n_aug, 0)
            for s in R.sources(True)]
    res = _pool(jobs)
    wrong, tot, err = [], 0, 0
    for j, rows in zip(jobs, res):
        if not rows:
            continue
        p, _ = net.infer_np(np.array([r[0] for r in rows], dtype=np.int64))
        bad = p != np.array([r[1] for r in rows])
        tot += len(rows)
        err += int(bad.sum())
        seeds = sorted({rows[i][2] for i in np.nonzero(bad)[0]})
        if seeds:
            wrong.append((j[0], seeds, nmin, NMAX, 12, 1 + rnd))
    add = [r for rows in _pool(wrong) for r in rows]
    return (np.array([r[0] for r in add], dtype=np.uint8).reshape(-1, 83),
            np.array([r[1] for r in add], dtype=np.int64), err / max(tot, 1))


def main(root, irroot, emit=False):
    W.guard()
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    sets = {n: load_sets(root, irroot, n) for n in sorted({v[1] for v in VARIANTS})}
    data = {n: dataset(root, irroot, n, t0) for n in sets}
    jobs = [(name, data[nmin], const, LR, CW, EPOCHS, None) for name, nmin, const in VARIANTS]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        list(ex.map(_fit_job, jobs))
    log(f"variants trained ({time.time() - t0:.0f}s)")
    results = {}
    prev = IntMLP.load(PREV)
    for nmin in sets:
        results[f"weights128 (no retrain), min {nmin}"] = (PREV, nmin, evaluate(prev, sets[nmin]))
    for name, nmin, const in VARIANTS:
        p = os.path.join(OUT, name + ".json")
        results[name] = (p, nmin, evaluate(IntMLP.load(p), sets[nmin]))
    cands = [v[0] for v in VARIANTS]
    best = max(cands, key=lambda k: key(results[k][2]))
    _, bmin, bconst = next(v for v in VARIANTS if v[0] == best)
    name = best + "_m1"
    mpath = os.path.join(OUT, name + ".json")
    if not os.path.exists(mpath):
        Xm, ym, err = mine(IntMLP.load(results[best][0]), bmin)
        log(f"mining on {best}: pool error {err:.3f}, {len(ym)} hard windows")
        z = np.load(os.path.join(OUT, data[bmin] + ".npz"))
        np.savez(os.path.join(OUT, data[bmin] + "_m1.npz"), X=np.concatenate([z["X"], Xm]),
                 y=np.concatenate([z["y"], ym]))
        # warm start from the best's float weights (fold_const only changed the int8 copy)
        _fit_job((name, data[bmin] + "_m1", bconst, LR, CW, (10, 20), results[best][0]))
    results[name] = (mpath, bmin, evaluate(IntMLP.load(mpath), sets[bmin]))
    cands.append(name)
    log("")
    for k, (p, nmin, r) in results.items():
        report(k, IntMLP.load(p), r)
    win = max(cands, key=lambda k: key(results[k][2]))
    wp, wmin, wr = results[win]
    log(f"\nwinner on chip-VAL: {win} (min {wmin} runs)  t={wr['t']} t_short={wr['ts']}")
    pf = wr["val"]["per"]
    log("  per family (n, answered, correct): " + ", ".join(f"{f} {v}" for f, v in sorted(pf.items())))

    def slim(r):
        out = dict(t=r["t"], ts=r["ts"], sim128=r["sim128"], simvar=r["simvar"])
        for m in ("val", "val_same", "val1", "old", "ir"):
            out[m] = {x: r[m][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall") if x in r[m]}
            out[m]["per"] = {f: list(v) for f, v in r[m]["per"].items()}
        out["val_same"]["t"] = r["val_same"]["t"]
        return out
    json.dump(dict(winner=win, path=wp, nmin=wmin, summary={k: dict(nmin=n, path=p, **slim(r))
                                                            for k, (p, n, r) in results.items()}),
              open(os.path.join(OUT, "varlen.json"), "w"), indent=1)
    if emit:
        net = IntMLP.load(wp)
        assert wmin == O.N_MIN, f"set onchip.N_MIN = {wmin} first"
        net.meta.update(name=win, window_runs=[wmin, NMAX], threshold=wr["t"], threshold_short=wr["ts"])
        net.save(WEIGHTS_VARLEN)
        ram = O.emit(net, wr["t"], wr["ts"], K, extra=dict(model=win, weights="weights_varlen.json",
                                                           previous="weights128.json (layout 1, t = 12)"))
        O.vectors(ram)
        log(f"artefacts written: {O.ART_HEX}, {O.ART_BIN}, {O.ART_JSON}, {O.ART_VECTORS}, {WEIGHTS_VARLEN}")
    return win, results


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], emit="--emit" in sys.argv[3:])
