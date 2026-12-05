"""Round 3 driver (ROUND3.md): the ablation chain on VAL, the choice, and
(with R3_FINAL=1 only) the one FRESH-TEST run.

    cd sw && python3 -m pemu.nn.round3 SIGROK_DUMPS IRDB [UBER_IRDB]

Models and results are cached under build/nn/round3 so a rerun resumes.
"""

import json
import os
import sys
import time

import numpy as np

from . import data as D
from . import evaluate as E
from . import irdb as I
from . import sigrok_dumps as S
from . import train as T
from . import train3 as R
from .model import IntMLP, WEIGHTS

SIM_SEED, SIM_BASE, SIM_AUG = 60_000_000, 40, 10          # as rounds 1-2
K = 5                                                     # snapshots per wire
MAX_BYTES = 1536
GATE = dict(awa=0.95, cov=0.70, neg=0.80, sim=0.95)
OUT = os.path.join(T.CACHE, "round3")
HP_GRID = [(b, h, lr, cw) for b, h in [(("base", "unit"), (16, 16)), (("base", "unit"), (24,)),
                                       (("base", "pair", "unit"), (16,))]
           for lr in (3e-3, 1e-3) for cw in (1.0, 0.5)]


def log(*a):
    print(*a, flush=True)


def _fit_job(args):
    os.environ["OMP_NUM_THREADS"] = "1"
    name, data_key, blocks, hidden, lr, cw, epochs, init = args
    path = os.path.join(OUT, name + ".json")
    if os.path.exists(path):
        return path
    z = np.load(os.path.join(OUT, f"data_{data_key}.npz"))
    p = R.fit(z["X"], z["y"], blocks, hidden, lr, cw, epochs,
              init=[np.array(v) for v in json.load(open(init))["float"]] if init else None)
    R.export(p, blocks, dict(hidden=list(hidden), lr=lr, cw_power=cw, data=data_key)).save(path)
    return path


def _save_data(key, X, y):
    path = os.path.join(OUT, f"data_{key}.npz")
    if not os.path.exists(path):
        np.savez(path, X=X, y=y)


def main(root, irroot, uber=None):
    os.makedirs(OUT, exist_ok=True)
    os.environ["OMP_NUM_THREADS"] = "1"
    from concurrent.futures import ProcessPoolExecutor
    t0 = time.time()
    S.PER_DIR, S.WINDOWS = 4, K
    cache = E.real_cache(root, "auto")
    ir, _ = I.dataset(irroot)
    real_X, real_y = R.real_rows(cache, ir, "TRAIN")
    log(f"TRAIN-REAL windows (with sub-windows): {len(real_y)}  ({time.time() - t0:.0f}s)")
    wl = E.wires(cache, K)
    val_w = [w for w in wl if R.r3_split(w["rel"]) == "VAL"]
    old_w = [w for w in wl if R.r3_split(w["rel"]) == "OLDTEST"]
    ir_val = [dict(kind="ir", fam=f, rel=r, wins=[w], data=None) for r, f, w, sp in ir if sp == "VAL"]
    sim_src = [s for s in D.SINGLE if s not in D.NEG3]
    sim = E.sim_rows(sim_src, SIM_BASE, SIM_AUG, SIM_SEED, mode="uniform")
    Xs = np.array([r[0] for r in sim], dtype=np.int64)
    ys = np.array([r[1] for r in sim])
    neg3 = E.sim_rows(D.NEG3, SIM_BASE, SIM_AUG, SIM_SEED + 5_000_000)
    Xn = np.array([r[0] for r in neg3], dtype=np.int64)
    log(f"VAL wires {len(val_w)}, IRDB-VAL {len(ir_val)}, OLD-TEST wires {len(old_w)}, sim {len(ys)}")

    # ----- data for the chain -----
    rr = (np.repeat(real_X, R.REAL_REPEAT, 0), np.repeat(real_y, R.REAL_REPEAT, 0))
    if not os.path.exists(os.path.join(OUT, "data_S4.npz")):
        Xa, ya = R.generated(200, 40, aug=3, neg=False)
        _save_data("S1", Xa, ya)
        Xb, yb = R.generated(200, 40, aug=3, neg=True)
        _save_data("S2", Xb, yb)
        _save_data("S3", np.concatenate([Xb, rr[0]]), np.concatenate([yb, rr[1]]))
        del Xa, ya, Xb, yb
        Xc, yc = R.generated(500, 65, aug=3, neg=True)
        _save_data("S4", np.concatenate([Xc, rr[0]]), np.concatenate([yc, rr[1]]))
        del Xc, yc
    log(f"data ready ({time.time() - t0:.0f}s)")
    base = (("base", "unit"), (16, 16), 3e-3, 1.0, (40, 30))
    jobs = [(f"S{i}", f"S{i}") + base + (None,) for i in (1, 2, 3, 4)]
    with ProcessPoolExecutor(4) as ex:
        list(ex.map(_fit_job, jobs))
    log(f"S1-S4 trained ({time.time() - t0:.0f}s)")

    # ----- hard-example mining (2 rounds, generated pools only) -----
    prev = "S4"
    for rnd in (1, 2):
        name = f"S5m{rnd}"
        if not os.path.exists(os.path.join(OUT, name + ".json")):
            net = IntMLP.load(os.path.join(OUT, prev + ".json"))
            Xm, ym, err = R.mine(net, rnd=rnd)
            log(f"mining round {rnd}: pool error {err:.3f}, {len(ym)} hard windows added")
            z = np.load(os.path.join(OUT, f"data_{prev if rnd == 1 else 'S5m1'}.npz")) if rnd == 2 \
                else np.load(os.path.join(OUT, "data_S4.npz"))
            _save_data(name, np.concatenate([z["X"], Xm]), np.concatenate([z["y"], ym]))
            _fit_job((name, name) + base[:4] + ((10, 20),) + (os.path.join(OUT, prev + ".json"),))
        prev = name
    log(f"mining done ({time.time() - t0:.0f}s)")

    # ----- hyperparameter search on the mined data -----
    hp = [(f"S6_{'+'.join(b)}_{'-'.join(map(str, h))}_lr{lr}_cw{cw}", "S5m2", b, h, lr, cw, (40, 30), None)
          for b, h, lr, cw in HP_GRID]
    with ProcessPoolExecutor(6) as ex:
        list(ex.map(_fit_job, hp))
    log(f"search done ({time.time() - t0:.0f}s)")

    # ----- evaluate every variant on VAL (and OLD-TEST, sim) -----
    variants = [("S0 round-2 winner", WEIGHTS),
                ("S1 +aug3 (208k)", "S1"), ("S2 +NEG3/UNKNOWN", "S2"), ("S3 +TRAIN-REAL", "S3"),
                ("S4 +1M generated", "S4"), ("S5 +mining x1", "S5m1"), ("S5 +mining x2", "S5m2")] + \
        [("S6 " + j[0][3:], j[0]) for j in hp]
    rows = []
    for label, key in variants:
        path = key if os.path.isabs(key) else os.path.join(OUT, key + ".json")
        net = IntMLP.load(path)
        vp = E.wire_preds(net, val_w)
        t, mv = E.choose3(vp)
        ts, ms = E.choose3(vp, single=True)
        ip = E.wire_preds(net, ir_val)
        mi = E.score_wires(ip, t)
        mo = E.score_wires(E.wire_preds(net, old_w), t)
        sim_acc = float(np.mean(net.infer_np(Xs)[0] == ys))
        neg_sim = float(np.mean(np.array(net.classes)[net.infer_np(Xn)[0]] == "UNKNOWN")) \
            if "UNKNOWN" in net.classes else 0.0
        rows.append(dict(label=label, path=path, bytes=net.weight_bytes(), macs=net.macs(), t=t, val=mv,
                         ts=ts, val1=ms, ir=mi, old=mo, sim=sim_acc, neg3=neg_sim))
    log("\nround 3 ablations (VAL chooses; voted per wire, K <= 5; single = one window)")
    log(f"{'variant':44s}{'B':>5s}{'MACs':>5s}{'sim':>6s}{'neg3':>5s}{'t':>4s} | {'VAL AwA':>7s}{'cov':>5s}"
        f"{'neg':>5s} | {'1win AwA':>8s}{'cov':>5s}{'neg':>5s} | {'IRval AwA':>9s}{'cov':>5s} | "
        f"{'OLD AwA':>7s}{'cov':>5s}{'neg':>5s}")
    for r in rows:
        v, s1, i, o = r["val"], r["val1"], r["ir"], r["old"]
        log(f"{r['label'][:44]:44s}{r['bytes']:5d}{r['macs']:5d}{r['sim']:6.3f}{r['neg3']:5.2f}{r['t']:4d} | "
            f"{v['awa']:7.3f}{v['cov']:5.2f}{v['neg']:5.2f} | {s1['awa']:8.3f}{s1['cov']:5.2f}{s1['neg']:5.2f} | "
            f"{i['awa']:9.3f}{i['cov']:5.2f} | {o['awa']:7.3f}{o['cov']:5.2f}{o['neg']:5.2f}")
    log(f"VAL: {rows[0]['val']['n']} wires + {rows[0]['val']['neg_n']} negative wires; "
        f"OLD-TEST {rows[0]['old']['n']} + {rows[0]['old']['neg_n']}")
    ok = [r for r in rows if r["bytes"] <= MAX_BYTES]
    good = lambda r: r["val"]["awa"] >= GATE["awa"] and r["val"]["neg"] >= GATE["neg"]
    win = max(ok, key=lambda r: (good(r), r["val"]["cov"] if good(r) else r["val"]["awa"] + r["val"]["neg"],
                                 -r["macs"]))
    log(f"\nwinner (VAL): {win['label']}  t={win['t']}")
    json.dump({k: v for k, v in win.items() if k in ("label", "path", "t")},
              open(os.path.join(OUT, "winner.json"), "w"))
    if os.environ.get("R3_FINAL") != "1":
        log("FRESH-TEST not loaded (set R3_FINAL=1 for the one final run)")
        return
    final(root, irroot, uber, win, Xs, ys)


def final(root, irroot, uber, win, Xs, ys):
    net = IntMLP.load(win["path"])
    t = win["t"]
    fc = S.fresh_catalogue(root)
    S.WINDOWS = K
    recs = []
    for entry in fc:
        try:
            r, rate = S.recordings(root, entry, nmax=1022, windows=K, clkdiv="auto")
        except Exception:
            continue
        recs.append(entry + (rate, r))
    fw = E.wires(recs, K)
    fp = E.wire_preds(net, fw)
    mf, m1 = E.score_wires(fp, t), E.score_wires(fp, t, single=True)
    log(f"\nFRESH-TEST sigrok ({len(fw)} wires): voted AwA {mf['awa']:.3f} cov {mf['cov']:.3f} "
        f"overall {mf['overall']:.3f} neg {mf['neg']:.3f} (n={mf['n']}, neg wires {mf['neg_n']}); "
        f"single window AwA {m1['awa']:.3f} cov {m1['cov']:.3f} neg {m1['neg']:.3f}")
    log("  per family (n, answered, correct): " + ", ".join(f"{f} {v}" for f, v in sorted(mf["per"].items())))
    cols = [c for c in D.FAMILIES + ["BUS", "abstain"] if any(k[1] == c for k in mf["conf"])]
    log("  confusion (rows truth):\n" + " " * 9 + "".join(f"{c[:8]:>9s}" for c in cols))
    for f in sorted({k[0] for k in mf["conf"]}):
        log(f"  {f[:7]:7s}" + "".join(f"{mf['conf'][(f, c)]:9d}" for c in cols))
    mi = None
    if uber:
        fi, _ = I.fresh_dataset(uber, irroot)
        ip = E.wire_preds(net, [dict(kind="ir", fam=f, rel=r, wins=[w], data=None) for r, f, w, _ in fi])
        mi = E.score_wires(ip, t)
        log(f"FRESH-IR ({len(fi)} entries): AwA {mi['awa']:.3f} cov {mi['cov']:.3f} per family "
            + ", ".join(f"{f} {v}" for f, v in sorted(mi["per"].items())))
    sim = float(np.mean(net.infer_np(Xs)[0] == ys))
    g = [mf["awa"] >= GATE["awa"], mf["cov"] >= GATE["cov"], mf["neg"] >= GATE["neg"], sim >= GATE["sim"],
         net.weight_bytes() <= MAX_BYTES]
    if mi:
        g.append(mi["awa"] >= GATE["awa"] and mi["cov"] >= GATE["cov"])
    log(f"\nROUND-3 GATE ({win['label']}, t={t}): AwA {mf['awa']:.3f} cov {mf['cov']:.3f} neg {mf['neg']:.3f} "
        f"sim {sim:.3f} bytes {net.weight_bytes()}" + (f" FRESH-IR {mi['awa']:.3f}/{mi['cov']:.3f}" if mi else "")
        + f" -> {['FAIL', 'PASS'][all(g)]} {g}")
    out = IntMLP.load(win["path"])
    out.meta.update(threshold=t, snapshots=K, round=3)
    out.save(WEIGHTS)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
