"""The 128-run-window check (docs/v5-stage-designs.md 3.4, owner decision 2 in
docs/v5-plan.md): the round-3 model evaluated on the windows the on-chip
recogniser stores, before firmware is written. VAL / TRAIN only (ROUND3.md
honesty rules: FRESH-TEST and FRESH-IR stay locked).

    cd sw && python3 -m pemu.nn.win128 SIGROK_DUMPS IRDB [WEIGHTS ...]

Window variants (K = 5 consecutive windows per wire, voted as declared):
  r3       round 3's VAL as run (<= 2 windows: see WIN128.md)
  full5    5 windows of up to 1,022 runs (CLKDIV auto on the window)
  w128     the chip: consecutive windows of exactly 128 runs, CLKDIV auto
           ranged on 128 runs; a window that cannot fill (capture ran out)
           is not a window; a wire with no full window abstains. Features by onchip.extract,
           inference by onchip.infer on the packed RAM image.
  cut128   the first 128 runs of each full5 window (CLKDIV of that window)
IRDB-VAL (K = 1): most raw entries are one frame of < 128 runs (median 72),
so the chip cannot fill a window from one frame. Reported: ir_ge128 (entries
with >= 128 runs, cut to 128), ir_rep (the frame repeated after a 40 ms gap
until 128 runs: a held button; an assumption, NEC repeat codes differ).
Simulation: round 3's set (uniform data, SIM_SEED, 40 x 10 per source)
regenerated with exactly 128 runs per recording.
"""

import os
import sys
import time

import numpy as np

from . import data as D
from . import evaluate as E
from . import features as F
from . import irdb as I
from . import onchip as O
from . import sigrok_dumps as S
from . import train3 as R
from .model import IntMLP, WEIGHTS

K = 5
SIM_SEED, SIM_BASE, SIM_AUG = 60_000_000, 40, 10
IR_GAP_US = 40_000


def log(*a):
    print(*a, flush=True)


def guard():
    if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL"):
        sys.exit("win128 is a VAL/TRAIN study: unset R3_FINAL / R2_FINAL")


def real_cache(root, nmax, windows=K):
    """As evaluate.real_cache, but with `windows` really passed on:
    S.recordings' default (windows=WINDOWS) is bound when the module loads,
    so setting S.WINDOWS = 5 left round 3's VAL/OLD-TEST caches (and the CI
    search) at <= 2 windows per wire; round3.final passed windows=K."""
    import pickle
    from .train import CACHE
    path = os.path.join(CACHE, "win128", f"real_auto_{nmax}_{S.PER_DIR}_w{windows}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    out = []
    for entry in S.catalogue(root):
        try:
            recs, rate = S.recordings(root, entry, nmax=nmax, windows=windows, clkdiv="auto")
        except Exception:
            continue
        out.append(entry + (rate, recs))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pickle.dump(out, open(path, "wb"))
    return out


def caches(root):
    """(round 3 as run: <= 2 windows of <= 1,022 runs; K = 5 windows of <= 1,022
    runs; K = 5 windows of 128 runs)."""
    S.PER_DIR, S.WINDOWS = 4, K
    return E.real_cache(root, "auto"), real_cache(root, 1022), real_cache(root, O.N_WIN)


def val_wires(cache, part="VAL"):
    return [w for w in E.wires(cache, K) if R.r3_split(w["rel"]) == part]


def cut(wl, n=O.N_WIN):
    """The first n runs of each window (pairs: the data wire too)."""
    out = []
    for w in wl:
        d = dict(w)
        d["wins"] = [x[:2 + n] for x in w["wins"]]
        if w.get("data"):
            d["data"] = [x[:2 + n] for x in w["data"]]
        out.append(d)
    return out


def chip_preds(net, ram, wl):
    """wire_preds for the chip: windows of exactly 128 runs through
    onchip.extract / onchip.infer. A window that cannot fill (the capture ran
    out: the firmware times out) is not a window, as round 3's "fewer if the
    capture runs out"; a wire with no full window abstains.
    Pairs: the clock wire is the chip window; the data wire needs >= 4 runs."""
    out = []
    for wr in wl:
        ps = []
        for i, w in enumerate(wr["wins"]):
            win = O.window_of(w)
            if win is None:
                continue
            c, mg, _ = O.infer(ram, O.extract(*win))
            name = net.classes[c]
            if wr["kind"] == "pair":
                db = wr["data"][i]
                if name == "PERIODIC" and len(db) - 2 >= 4:
                    ps.append(("BUS", mg, False))
                else:
                    got, _, mg2 = E.classify_pair(net, w[:2 + O.N_WIN], db)
                    ps.append((got, mg2, False))
            else:
                ps.append((name, mg, E.degenerate(w)))
        out.append(dict(kind=wr["kind"], fam=wr["fam"], rel=wr["rel"], p=ps or [("UNKNOWN", 0, False)]))
    return out


def ir_sets(irroot):
    ir, _ = I.dataset(irroot)
    full = [dict(kind="ir", fam=f, rel=r, wins=[w], data=None) for r, f, w, sp in ir if sp == "VAL"]
    ge, rep = [], []
    for rel, name, d in I.entries(irroot):
        fam = I.label(d)
        if fam is None or I.split(rel) != "VAL":
            continue
        w = I.recording(d)
        if w is None:
            continue
        if len(w) - 2 >= O.N_WIN:
            ge.append(dict(kind="ir", fam=fam, rel=rel, wins=[w[:2 + O.N_WIN]], data=None))
        seq = list(d)
        while len(seq) < O.N_WIN + 8:
            seq += [IR_GAP_US] + list(d)
        wr = I.recording(seq, nmax=O.N_WIN)
        if wr is not None and len(wr) - 2 >= O.N_WIN:
            rep.append(dict(kind="ir", fam=fam, rel=rel, wins=[wr], data=None))
    return full, ge, rep


def sim128(sources, n_base, n_aug, seed0, mode="uniform", n=O.N_WIN):
    """Round 3's simulation set, every recording exactly n runs."""
    import random
    X, y = [], []
    for src in sources:
        idx = list(D.SOURCES).index(src)
        for i in range(n_base):
            seed = seed0 + 1000 * idx + i
            b = D.base(src, seed, mode)
            rng = random.Random(seed * 7 + 1)
            for _ in range(n_aug):
                w = D.augment(b, rng, nmax=n, nmin=n)
                if w is None or len(w) - 2 < n:
                    continue
                X.append(O.extract(w[0] & 1, w[2:2 + n]))
                y.append(D.FAMILIES.index(b["family"]))
    return np.array(X, dtype=np.int64), np.array(y)


def fmt(m):
    return f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"


def load_sets(root, irroot):
    t0 = time.time()
    r3, full, w128 = caches(root)
    sets = dict(r3=val_wires(r3), full5=val_wires(full), w128=val_wires(w128),
                old_full5=val_wires(full, "OLDTEST"), old_w128=val_wires(w128, "OLDTEST"))
    v = sets["w128"]
    nfill = sum(O.window_of(w) is not None for x in v for w in x["wins"])
    log(f"VAL wires {len(v)}; windows: r3 {sum(len(x['wins']) for x in sets['r3'])}, full5 "
        f"{sum(len(x['wins']) for x in sets['full5'])}, w128 {sum(len(x['wins']) for x in v)} "
        f"({nfill} fill 128 runs; wires with none: "
        f"{sum(all(O.window_of(w) is None for w in x['wins']) for x in v)})  ({time.time() - t0:.0f}s)")
    sets["irf"], sets["irge"], sets["irrep"] = ir_sets(irroot)
    log(f"IRDB-VAL: {len(sets['irf'])} entries; >= 128 runs: {len(sets['irge'])}; "
        f"repeated to 128: {len(sets['irrep'])}")
    sim_src = [s for s in D.SINGLE if s not in D.NEG3]
    simf = E.sim_rows(sim_src, SIM_BASE, SIM_AUG, SIM_SEED, mode="uniform")
    sets["simf"] = (np.array([r[0] for r in simf], dtype=np.int64), np.array([r[1] for r in simf]))
    sets["sim128"] = sim128(sim_src, SIM_BASE, SIM_AUG, SIM_SEED)
    log(f"sim: full {len(sets['simf'][1])}, 128 {len(sets['sim128'][1])}  ({time.time() - t0:.0f}s)")
    return sets


def evaluate(net, sets, t_fixed=16):
    """Rows per window variant (see the module doc)."""
    ram = O.pack(net, t_fixed)
    rows = {}
    for key, preds in (("r3", lambda: E.wire_preds(net, sets["r3"])),
                       ("full5", lambda: E.wire_preds(net, sets["full5"])),
                       ("w128", lambda: chip_preds(net, ram, sets["w128"])),
                       ("cut128", lambda: E.wire_preds(net, cut(sets["full5"])))):
        p = preds()
        t, m = E.choose3(p)
        rows[key] = dict(t=t, val=m, val_t16=E.score_wires(p, t_fixed),
                         val1=E.score_wires(p, t_fixed, single=True))
    po = {"full5": E.wire_preds(net, sets["old_full5"]), "w128": chip_preds(net, ram, sets["old_w128"])}
    for key in po:
        rows[key]["old"] = E.score_wires(po[key], rows[key]["t"])
    rows["full5"]["ir"] = E.score_wires(E.wire_preds(net, sets["irf"]), rows["full5"]["t"])
    tw = rows["w128"]["t"]
    rows["w128"]["ir_ge128"] = E.score_wires(chip_preds(net, ram, sets["irge"]), tw)
    rows["w128"]["ir_rep"] = E.score_wires(chip_preds(net, ram, sets["irrep"]), tw)
    rows["cut128"]["ir"] = E.score_wires(E.wire_preds(net, cut(sets["irf"])), rows["cut128"]["t"])
    X, y = sets["simf"]
    rows["full5"]["sim"] = float(np.mean(net.infer_np(X)[0] == y))
    X, y = sets["sim128"]
    rows["w128"]["sim"] = float(np.mean(net.infer_np(X)[0] == y))
    return rows


def report(name, net, rows):
    log(f"\n{name}  ({net.weight_bytes()} B, {net.macs()} MACs)")
    log(f"{'windows':8s} {'t*':>3s} | {'VAL AwA/cov/neg at t*':24s} | {'VAL at t=16':24s} | "
        f"{'1 window at t=16':24s} | {'OLD-TEST at t*':24s} | IR AwA/cov at t* | sim")
    for key, r in rows.items():
        ir = " ".join(f"{k}:{r[k]['awa']:.3f}/{r[k]['cov']:.3f}" for k in ("ir", "ir_ge128", "ir_rep") if k in r)
        log(f"{key:8s} {r['t']:3d} | {fmt(r['val']):24s} | {fmt(r['val_t16']):24s} | "
            f"{fmt(r['val1']):24s} | {fmt(r['old']) if 'old' in r else '-':24s} | {ir or '-'} | "
            f"{r['sim'] if 'sim' in r else float('nan'):.3f}")
    pf = rows["w128"]["val"]["per"]
    log("  w128 per family at t* (n, answered, correct): " + ", ".join(f"{f} {v}" for f, v in sorted(pf.items())))


def study(root, irroot, paths, t_fixed=16):
    guard()
    sets = load_sets(root, irroot)
    res = {}
    for path in paths:
        net = IntMLP.load(path)
        res[path] = evaluate(net, sets, t_fixed)
        report(os.path.basename(path), net, res[path])
    return res


if __name__ == "__main__":
    study(sys.argv[1], sys.argv[2], sys.argv[3:] or [WEIGHTS])
