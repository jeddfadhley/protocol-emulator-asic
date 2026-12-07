"""Round 5 of the on-chip recogniser (ROUND5.md, the final NN round):
negatives and selection only. Shape frozen at 83-16-7, N_MIN 48, layout 2.

    cd sw
    python3 -m pemu.nn.round5 counts DUMPS VEVOR                 # SEL5 / TRAIN composition (metadata only)
    python3 -m pemu.nn.round5 train  DUMPS IRDB VEVOR [names]    # local training (<= 4 processes)
    python3 -m pemu.nn.round5 eval   DUMPS IRDB VEVOR [--weights DIR] [--emit]

Splits: SEL5 = old VAL files + RESERVE + the negative sources assigned to
SEL5 (chooses everything); TRAIN = round 4's TRAIN + the TRAIN negative
sources; old VAL and VAL4 are reported beside. FRESH-TEST, FRESH-IR and
FRESH4 are never loaded (R3_FINAL / R4_FINAL must be unset).

On GitHub (CI.md): `ci_search prepare` also calls prepare_ci() (TRAIN
captures only) and a config {"r5": NAME, "name": NAME} trains one candidate.
"""

import collections
import glob
import json
import os
import pickle
import random
import re
import sys
import time
import zlib

import numpy as np

from . import data as D
from . import evaluate as E
from . import irdb as I
from . import onchip as O
from . import round4 as R4
from . import sigrok_dumps as S
from . import train as T
from . import train3 as R
from . import varlen as V
from . import win128 as W
from .model import IntMLP

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL") or os.environ.get("R4_FINAL"):
    sys.exit("round5 is a TRAIN / SEL5 study: unset R2_FINAL / R3_FINAL / R4_FINAL")

S.WIDE_UNITS = True                  # z80/kc85 (unitsize 5): see sigrok_dumps.WIDE_UNITS
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(T.CACHE, "round5")
NMIN, K, K_TRAIN = 48, 5, R4.K_TRAIN
R5_SEED = 73_000_000                 # NEG5 / servo / pwm_sweep training windows
SIM5_SEED = 74_000_000               # NEG5 / PER5 simulation (reported)
WORKERS = int(os.environ.get("R5_WORKERS", "4"))
INCUMBENT = R4.INCUMBENT
GATE = dict(awa=0.95, neg=0.80, neg_src=0.60, src_min=5, t_min=8, cov_gain=0.03)

# ----- negatives by source (ROUND5.md, "Data") -----
NEG_DIRS = {"z80": "z80/", "hd44780": "display/hd44780/", "gpib": "gpib/", "mcs48": "mcs48/",
            "graycode": "graycode/", "stepper_motor": "stepper_motor/", "caliper": "caliper/"}
FIXED_SPLIT = {"gpib": "SEL5", "stepper_motor": "SEL5", "caliper": "TRAIN"}
# control lines of captures already catalogued: probe names (decorations:
# a leading n or /, a trailing # or _N, a prefix such as "3_" or "SPI_")
CTRL = re.compile(r"(?i)(^|[ _/])[n/]?(cs|ss|nss|en|rst|reset|irq|int|rts|cts|dir|busy|wr|rd|strobe|stb)"
                  r"(#|_n|n)?\d?$")
CTRL_EXCLUDE = {"avr_pdi/atxmega128a1"}   # "reset" there is PDI_CLK (a labelled clock)
OLDVAL = ("VAL", "RESERVE")


def log(*a):
    print(*a, flush=True)


def neg_source(rel):
    for s, d in NEG_DIRS.items():
        if rel.startswith(d):
            return s
    return None


def hsplit(src):
    return "SEL5" if zlib.crc32(f"{src}|r5".encode()) % 3 == 0 else "TRAIN"


def _map4(sp):
    """A labelled capture's round-5 split from its round-4 one."""
    return {"TRAIN": "TRAIN", "VAL": "SEL5", "RESERVE": "SEL5", "VAL4": "VAL4"}.get(sp, sp)


def catalogue5(dumps, vevor=None):
    """[(src, kind, fam, rel, chans, split5, source, split4)]; split5 in
    TRAIN, SEL5, VAL4 (reported), or FRESH / FRESH4 / OLDTEST (never read).
    source: the negative source (None for labelled wires)."""
    ents4 = R4.catalogue4(dumps, vevor)
    out, nsrc = [], collections.defaultdict(list)
    used = collections.defaultdict(set)              # labelled channels per file
    for e in ents4:
        src, kind, fam, rel, chans, sp = e
        if kind == "negative":
            nsrc[neg_source(rel)].append(e)
            continue
        used[(src, rel)].update(chans)
        out.append((src, kind, fam, rel, chans, _map4(sp), None, sp))
    split = {s: FIXED_SPLIT.get(s, hsplit(s)) for s in NEG_DIRS}
    # control lines (inherit the capture's split); only TRAIN / SEL5 captures
    files = sorted({(e[0], e[3], e[5]) for e in ents4 if e[1] != "negative" and e[0] == "sigrok"})
    ctrl = []
    for src, rel, sp in files:
        if _map4(sp) not in ("TRAIN", "SEL5") or os.path.dirname(rel) in CTRL_EXCLUDE:
            continue
        _, _, probes, _ = S.read_meta(os.path.join(dumps, rel))
        cs = tuple(c for c, n in sorted(probes.items()) if CTRL.search(n.strip()) and c not in used[(src, rel)])
        if cs:
            ctrl.append((src, "negative", "UNKNOWN", rel, cs, _map4(sp), "ctl:" + rel.split("/")[0], sp))

    def neg_rows():
        rows = []
        for s, es in nsrc.items():
            for src, kind, fam, rel, chans, sp in es:
                sp5 = split[s] if sp in ("TRAIN", "VAL", "RESERVE", "VAL4") else sp
                rows.append((src, kind, fam, rel, chans, sp5, s, sp))
        return rows + ctrl

    # SEL5 must hold >= 4 negative sources of >= 5 wires: else add sources in hash order
    order = sorted((s for s in NEG_DIRS if s not in FIXED_SPLIT and split[s] == "TRAIN"),
                   key=lambda s: zlib.crc32(f"{s}|r5".encode()))
    added = []
    while True:
        w = sel5_wires(neg_rows())
        if sum(n >= GATE["src_min"] for n in w.values()) >= 4 or not order:
            break
        s = order.pop(0)
        split[s] = "SEL5"
        added.append(s)
    catalogue5.added = added
    catalogue5.split = dict(split)
    return out + neg_rows()


def sel5_wires(rows):
    c = collections.Counter()
    for r in rows:
        if r[5] == "SEL5":
            c[r[6]] += len(r[4])
    return c


def counts(dumps, vevor):
    """Composition of SEL5 and TRAIN from metadata (no capture content read)."""
    ents = catalogue5(dumps, vevor)
    files, wires = collections.defaultdict(set), collections.Counter()
    for src, kind, fam, rel, chans, sp, s, sp4 in ents:
        if kind == "negative":
            key = (sp, "negative", s)
        else:
            key = (sp, src, "BUS" if kind == "pair" else fam)
        files[key].add(rel)
        wires[key] += 1 if kind == "pair" else len(chans)
    seen3 = {e[2] for e in S.catalogue(dumps) if e[0] == "negative" and R.r3_split(e[2]) == "TRAIN"}
    leak = sorted({e[3] for e in ents if e[5] == "SEL5" and e[1] == "negative" and e[3] in seen3})
    inv = dict(negative_source_split=catalogue5.split, added_for_minimum=catalogue5.added,
               files={"/".join(map(str, k)): len(v) for k, v in sorted(files.items(), key=str)},
               wires={"/".join(map(str, k)): n for k, n in sorted(wires.items(), key=str)},
               sel5_neg_sources=dict(sel5_wires([e for e in ents if e[1] == "negative"])),
               sel5_negative_files_in_round3_train=leak,
               ctrl_probes=sorted({f"{e[6]}: {e[3]} {list(e[4])}" for e in ents if e[6] and e[6].startswith("ctl:")
                                   and e[5] == "SEL5"}))
    log(json.dumps(inv, indent=1))
    os.makedirs(OUT, exist_ok=True)
    json.dump(inv, open(os.path.join(OUT, "counts5.json"), "w"), indent=1)
    return inv



# ----- candidates (ROUND5.md; nothing else) -----
CANDIDATES = {
    "r5_neg": dict(irdb="cap3", init=None, epochs=V.EPOCHS),
    "r5_ft": dict(irdb="cap3", init=INCUMBENT, epochs=(10, 20)),
    "r5_irall": dict(irdb="all", init=None, epochs=V.EPOCHS),
}
FIXED = {"w128_min32": (V.PREV, 32)}            # weights128.json, no retrain (at N_MIN 32)
REAL_REPEAT = 20                                 # as r4_len
NEG_REAL_SHARE = 0.30                            # real negatives: 30% of the real mass
NEG_GEN_SHARE = 0.25                             # NEG3 + NEG5: 25% of the generated windows


# ----- recordings -----

def _rec_job(args):
    return R4._rec_job(args)          # in a worker importing round5 (S.WIDE_UNITS on)


def chip_cache5(rt, ents, part, windows, nmin, tag, out=None):
    """R4._rec_job over the entries of split `part` (never FRESH / FRESH4 /
    OLDTEST / VAL4 here)."""
    out = out or OUT
    path = os.path.join(out, f"chip5_{tag}_{nmin}_w{windows}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    assert part in ("TRAIN", "SEL5")
    sel = [e for e in ents if e[5] == part]
    assert not any(e[7] in ("FRESH", "FRESH4", "OLDTEST") for e in sel)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        res = list(ex.map(_rec_job, [(rt[e[0]], e[:6], windows, nmin) for e in sel], chunksize=2))
    src_of = {(e[0], e[3], e[1]): e[6] for e in sel}
    rows = [r + (src_of[(r[0], r[3], r[1])],) for r in res if r is not None]
    os.makedirs(out, exist_ok=True)
    pickle.dump(rows, open(path, "wb"))
    return rows


def real_train5(rt, ents, irroot, irdb, out=None, nmin=NMIN):
    """TRAIN-REAL for round 5: every chip window (<= K_TRAIN per wire) of the
    TRAIN captures (labelled: round 4's TRAIN; negatives: the TRAIN
    sources), and IRDB-TRAIN (first 3 raw entries per file, or every
    entry). Returns X, y, base repeat (negative windows < 128 runs: x2),
    negative flag, counts."""
    cache = chip_cache5(rt, ents, "TRAIN", K_TRAIN, nmin, "train", out)
    X, y, rep, neg, cnt = [], [], [], [], collections.Counter()
    for src, kind, fam, rel, chans, sp, rate, recs, nsrc in cache:
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            for w in recs[c]:
                if w is None:
                    continue
                X.append(O.extract(*O.window_of(w, 1)))
                y.append(D.FAMILIES.index(lab))
                isneg = kind == "negative"
                rep.append(V.NEG_SHORT_REPEAT if isneg and len(w) - 2 < O.N_WIN else 1)
                neg.append(isneg)
                cnt[f"{src}/{nsrc}" if isneg else f"{src}/{lab}"] += 1
    irw = V.ir_wires(irroot, nmin, "TRAIN") if irdb == "cap3" else R4.ir_wires_all(irroot, nmin, "TRAIN")
    for x in irw:
        for w in x["wins"]:
            if w is not None:
                X.append(w["f"])
                y.append(D.FAMILIES.index(x["fam"]))
                rep.append(1)
                neg.append(False)
                cnt[f"irdb/{x['fam']}"] += 1
    return (np.array(X, dtype=np.uint8).reshape(-1, 83), np.array(y, dtype=np.int64), np.array(rep),
            np.array(neg, dtype=bool), dict(sorted(cnt.items())))


def real_path(irdb, out=None):
    return os.path.join(out or OUT, f"real5_{irdb}_{NMIN}.npz")


def build_real(dumps, irroot, vevor, out=None):
    ents = None
    for irdb in ("cap3", "all"):
        path = real_path(irdb, out)
        if os.path.exists(path):
            continue
        ents = ents or catalogue5(dumps, vevor)
        X, y, rep, neg, cnt = real_train5(R4.roots(dumps, vevor), ents, irroot, irdb, out)
        np.savez_compressed(path, X=X, y=y, rep=rep, neg=neg)
        json.dump(cnt, open(path + ".counts.json", "w"), indent=1)


def real_mix(z):
    """Repeats: positives x REAL_REPEAT; negatives scaled so they are
    NEG_REAL_SHARE of the real mass (rounded, at least 1)."""
    rep, neg = z["rep"], z["neg"]
    pos = REAL_REPEAT * rep[~neg].sum()
    f = NEG_REAL_SHARE * pos / ((1 - NEG_REAL_SHARE) * max(1, rep[neg].sum()))
    r = np.where(neg, np.maximum(1, np.round(f * rep)), REAL_REPEAT * rep).astype(np.int64)
    share = float(r[neg].sum() / r.sum())
    return np.repeat(z["X"], r, 0), np.repeat(z["y"], r, 0), share


# ----- generated windows -----

def _gen_job(args):
    src = args[0]
    return src, R4._gen_job(args)


def gen_sources(tag, srcs, aug, seed0, n_base, short, out=None):
    """{source: X (uint8)} : n_base bases x V.N_AUG windows of N_MIN..128
    runs (and V.NEG_SHORT_AUG short ones per base for `short` sources)."""
    out = out or OUT
    path = os.path.join(out, f"gen5_{tag}_{NMIN}_{seed0}_a{aug}_{n_base}x{V.N_AUG}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return {k: z[k] for k in z.files}
    jobs = []
    for s in srcs:
        idx = list(D.SOURCES).index(s)
        seeds = [seed0 + 1000 * idx + i for i in range(n_base)]
        for k in range(0, n_base, 50):
            jobs.append((s, seeds[k:k + 50], NMIN, O.N_WIN, V.N_AUG, 0, aug))
            if s in short:
                jobs.append((s, seeds[k:k + 50], NMIN, O.N_WIN - 1, V.NEG_SHORT_AUG, 5, aug))
    from concurrent.futures import ProcessPoolExecutor
    by = collections.defaultdict(list)
    with ProcessPoolExecutor(WORKERS) as ex:
        for s, rows in ex.map(_gen_job, jobs):
            by[s] += [r[0] for r in rows]
    res = {s: np.array(v, dtype=np.uint8).reshape(-1, 83) for s, v in by.items()}
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(path, **res)
    return res


def generated5(out=None):
    """g3 + g4 (round 4's sources, aug 3 / aug 4, R3_SEED / R4_SEED; each
    source once) + servo / pwm_sweep (aug 4, R5_SEED, as many windows as
    a g3 + g4 source) as they are; NEG3 + NEG5 (trained) subsampled to
    NEG_GEN_SHARE of all generated windows, equally per source."""
    srcs = list(dict.fromkeys(R.sources(True)))
    parts = [gen_sources(g, srcs, *R4.GENS[g], V.N_BASE, D.NEG3, out) for g in ("g3", "g4")]
    p5 = gen_sources("g5", D.NEG5_TRAIN + D.PER5, 4, R5_SEED, 2 * V.N_BASE, D.NEG5_TRAIN, out)
    negs = D.NEG3 + D.NEG5_TRAIN
    Xs, ys, cnt = [], [], {}
    for s in srcs + D.PER5:
        if s in negs:
            continue
        x = np.concatenate([p[s] for p in parts if s in p]) if s not in D.PER5 else p5[s]
        Xs.append(x)
        ys.append(np.full(len(x), D.FAMILIES.index(D.SOURCES[s][1])))
        cnt[s] = len(x)
    n_pos = sum(cnt.values())
    per = int(round(NEG_GEN_SHARE / (1 - NEG_GEN_SHARE) * n_pos / len(negs)))
    rng = np.random.default_rng(R5_SEED)
    for s in negs:
        pool = np.concatenate([p[s] for p in parts]) if s in D.NEG3 else p5[s]
        x = pool[np.sort(rng.choice(len(pool), min(per, len(pool)), replace=False))]
        Xs.append(x)
        ys.append(np.full(len(x), D.FAMILIES.index("UNKNOWN")))
        cnt[s] = len(x)
    return np.concatenate(Xs), np.concatenate(ys).astype(np.int64), cnt


# ----- training -----

def train_candidate(name, out_dir, data_dir=None):
    c = CANDIDATES[name]
    path = os.path.join(out_dir, name + ".json")
    if os.path.exists(path):
        return path
    os.environ["OMP_NUM_THREADS"] = "1"
    Xg, yg, gcnt = generated5()
    Xr, yr, share = real_mix(np.load(real_path(c["irdb"], data_dir)))
    X, y = np.concatenate([Xg, Xr]), np.concatenate([yg, yr])
    cols = R.cols(V.BLOCKS)
    init = [np.array(v) for v in json.load(open(c["init"]))["float"]] if c["init"] else None
    t0 = time.time()
    p = T.train(X[:, cols], y, len(D.FAMILIES), epochs=c["epochs"], lr=(V.LR, V.LR / 3), seed=1, batch=512,
                hidden=(16,), cw_power=V.CW, init=init, log=lambda *a: None)
    gneg = sum(v for k, v in gcnt.items() if k in D.NEG3 + D.NEG5_TRAIN)
    extra = dict(name=name, round=5, hidden=[16], lr=V.LR, cw_power=V.CW, epochs=list(c["epochs"]),
                 warm_start="vl48_len (weights_varlen.json)" if c["init"] else None, irdb=c["irdb"],
                 window_runs=[NMIN, O.N_WIN], f31="N >> 2", n_generated=int(len(yg)),
                 generated_neg_share=round(gneg / len(yg), 4), generated_per_source=gcnt,
                 n_real=int(len(yr)), real_neg_share=round(share, 4), n_train=int(len(y)),
                 train_seconds=round(time.time() - t0))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out_dir, exist_ok=True)
    net.save(path)
    log(f"{name}: {net.shape()} {net.weight_bytes()} B, {len(y)} rows ({len(yg)} generated, neg share "
        f"{gneg / len(yg):.3f}; real {len(yr)}, neg share {share:.3f}), {round(time.time() - t0)} s")
    return path


def train_local(dumps, irroot, vevor, names=None):
    build_real(dumps, irroot, vevor)
    generated5()
    names = names or list(CANDIDATES)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(WORKERS, len(names))) as ex:
        return list(ex.map(train_candidate, names, [os.path.join(OUT, "weights")] * len(names)))


# ----- CI hooks (ci_search.py) -----

def prepare_ci(sigrok, irroot, out):
    """TRAIN-REAL for the shards (out/real5_*.npz + counts). Reads only TRAIN captures."""
    v = R4.SOURCES4["vevor"]
    import tempfile
    vevor = R4.fetch(v["url"] + ".git", v["commit"], os.path.join(tempfile.gettempdir(), "r4_vevor"))
    os.makedirs(out, exist_ok=True)
    build_real(sigrok, irroot, vevor, out)
    for f in glob.glob(os.path.join(out, "chip5_*.pkl")):
        os.remove(f)
    for irdb in ("cap3", "all"):
        log(f"round 5 TRAIN-REAL ({irdb}):", open(real_path(irdb, out) + ".counts.json").read())


def ci_train(name, data_dir, out, workers=None):
    global WORKERS
    WORKERS = workers or WORKERS
    t0 = time.time()
    path = train_candidate(name, os.path.join(out, "weights"), os.path.join(data_dir, "r5"))
    net = IntMLP.load(path)
    return dict(name=name, config=dict(r5=name, **{k: os.path.basename(v) if k == "init" and v else str(v)
                                             for k, v in CANDIDATES[name].items()}), ok=True,
                r5=True, bytes=net.weight_bytes(), macs=net.macs(), shape=net.shape(),
                seconds=round(time.time() - t0), weights=os.path.relpath(path, out))


# ----- evaluation and selection (local, SEL5 only) -----

def sets5(dumps, irroot, vevor, nmin):
    path = os.path.join(OUT, f"sets5_{nmin}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    ents = catalogue5(dumps, vevor)
    c5 = chip_cache5(R4.roots(dumps, vevor), ents, "SEL5", K, nmin, "sel5")
    src = {f"{r[0]}:{r[3]}": r[8] for r in c5 if r[1] == "negative"}
    sel = R4.wires4([r[:8] for r in c5])
    for x in sel:
        x["source"] = src.get(x["rel"]) if x["kind"] == "negative" else None
    s4 = R4.sets4(dumps, irroot, vevor, nmin)          # VAL4 (round 4), old VAL, IRDB-VAL, sim (cached)
    s = dict(sel=sel, val4=s4["val"], old=s4["old"], irval=s4["irval"])
    nw = [w for x in sel for w in x["wins"]]
    log(f"[nmin {nmin}] SEL5 wires {sum(x['kind'] != 'negative' for x in sel)} + negatives "
        f"{sum(x['kind'] == 'negative' for x in sel)} "
        f"{dict(collections.Counter(x['source'] for x in sel if x['kind'] == 'negative'))}; windows {len(nw)} "
        f"(128 runs: {sum(w is not None and w['n'] == O.N_WIN for w in nw)}, shorter: "
        f"{sum(w is not None and w['n'] < O.N_WIN for w in nw)}, abandoned: {sum(w is None for w in nw)})")
    pickle.dump(s, open(path, "wb"))
    return s


def sims():
    """Simulation (128 runs, round 3's set: SIM_SEED, 40 x 10, uniform data)
    per source, and the NEG5 / PER5 generators (SIM5_SEED), reported."""
    path = os.path.join(OUT, "sim5.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    base = [s for s in D.SINGLE if s not in D.NEG3]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        a = list(ex.map(W.sim128, [[s] for s in base], [W.SIM_BASE] * len(base), [W.SIM_AUG] * len(base),
                        [W.SIM_SEED] * len(base)))
        new = D.NEG5 + D.PER5
        b = list(ex.map(W.sim128, [[s] for s in new], [W.SIM_BASE] * len(new), [W.SIM_AUG] * len(new),
                        [SIM5_SEED] * len(new)))
    out = dict(base={s: r for s, r in zip(base, a)}, new={s: r for s, r in zip(new, b)})
    pickle.dump(out, open(path, "wb"))
    return out


def preds5(net, wl):
    ps = V.preds(net, wl)
    for p, x in zip(ps, wl):
        p["source"] = x.get("source")
    return ps


def score5(wp, t, ts):
    """SEL5 metrics at (t, t_short): AwA / coverage over the scored wires,
    negatives rejected pooled and per source. A negative wire whose windows
    are mostly degenerate (periodic) counts as rejected if it answers
    PERIODIC too (ROUND5.md)."""
    q = [dict(w, p=[(p, 1 if mg >= (t if n >= O.N_WIN else ts) else -1, d) for p, mg, d, n in w["p"]]) for w in wp]
    m = E.score_wires([x for x in q if x["kind"] != "negative"], 0)
    per = collections.defaultdict(lambda: [0, 0])
    for x in q:
        if x["kind"] != "negative":
            continue
        a = E.vote(x["p"], 0)
        dg = sum(d for _, _, d in x["p"]) * 2 > len(x["p"])
        per[x["source"]][0] += 1
        per[x["source"]][1] += a is None or (dg and a == "PERIODIC")
    n = sum(v[0] for v in per.values())
    m["neg"] = sum(v[1] for v in per.values()) / n if n else 0.0
    m["neg_n"] = n
    m["neg_src"] = {s: (v[0], v[1], v[1] / v[0]) for s, v in sorted(per.items())}
    return m


def ok5(m):
    return (m["awa"] >= GATE["awa"] and m["neg"] >= GATE["neg"] and
            all(r >= GATE["neg_src"] for n, _, r in m["neg_src"].values() if n >= GATE["src_min"]))


def choose5(wp):
    """ROUND5.md: t, t_short in T_GRID3, both >= 8; the largest SEL5
    coverage with AwA >= .95, pooled negatives >= .80 and >= .60 in every
    source of >= 5 wires; else the best AwA + negatives; ties -> larger t
    (then larger t_short)."""
    best = None
    for t in E.T_GRID3:
        for ts in E.T_GRID3:
            if t < GATE["t_min"] or ts < GATE["t_min"]:
                continue
            m = score5(wp, t, ts)
            ok = ok5(m)
            key = (ok, m["cov"] if ok else m["awa"] + m["neg"], t, ts)
            if best is None or key > best[0]:
                best = (key, t, ts, m)
    return best[1], best[2], best[3]


def sim_report(net, sm):
    err, acc = {}, {}
    tr = he = 0
    ntr = nhe = 0
    for s, (X, y) in sm["base"].items():
        ok = net.infer_np(X)[0] == y
        acc[s] = float(ok.mean())
        err[s] = int((~ok).sum())
        if s in D.HELD_OUT:
            he += ok.sum()
            nhe += len(y)
        else:
            tr += ok.sum()
            ntr += len(y)
    new = {s: float(np.mean(net.infer_np(X)[0] == y)) for s, (X, y) in sm["new"].items()}
    return dict(all=float((tr + he) / (ntr + nhe)), trained=float(tr / ntr), held=float(he / nhe),
                per_source=acc, errors=err, new=new)


def evaluate5(net, sets, sm):
    pv = preds5(net, sets["sel"])
    t, ts, m = choose5(pv)
    return dict(t=t, ts=ts, sel=m, ok=ok5(m),
                old=V.score(V.preds(net, sets["old"]), t, ts),
                val4=V.score(V.preds(net, sets["val4"]), t, ts),
                ir=V.score(V.preds(net, sets["irval"]), t, ts), sim=sim_report(net, sm))


def evaluate_all(dumps, irroot, vevor, wdir, emit=False):
    sets = {n: sets5(dumps, irroot, vevor, n) for n in (32, 48)}
    sm = sims()
    rows = {"vl48_len": (INCUMBENT, 48)}
    rows.update(FIXED)
    for n in CANDIDATES:
        rows[n] = (os.path.join(wdir, n + ".json"), NMIN)
    res = {}
    for k, (p, nmin) in rows.items():
        if not os.path.exists(p):
            log(f"missing {p}")
            continue
        res[k] = (p, nmin, evaluate5(IntMLP.load(p), sets[nmin], sm))
    f = lambda m: f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"
    log("")
    for k, (p, nmin, r) in res.items():
        m = r["sel"]
        log(f"{k:12s} min {nmin} t {r['t']:3d} ts {r['ts']:3d} | SEL5 {f(m)} ok {r['ok']} (n {m['n']}+{m['neg_n']}) "
            f"| per source " + ", ".join(f"{s} {v[1]}/{v[0]}" for s, v in m["neg_src"].items()) +
            f" | old VAL {f(r['old'])} | VAL4 {f(r['val4'])} | IRDB-VAL {r['ir']['awa']:.3f}/{r['ir']['cov']:.3f} "
            f"| sim {r['sim']['all']:.3f} (trained {r['sim']['trained']:.3f}, held-out {r['sim']['held']:.3f}) "
            f"| NEG5/PER5 " + ", ".join(f"{s} {v:.2f}" for s, v in r["sim"]["new"].items()))
    inc = res["vl48_len"][2]
    retrained = [k for k in CANDIDATES if k in res and IntMLP.load(res[k][0]).weight_bytes() <= 1536]
    best = max(retrained, key=lambda k: (res[k][2]["ok"], res[k][2]["sel"]["cov"])) if retrained else None
    br = res[best][2] if best else None
    replace = bool(br and br["ok"] and (not inc["ok"] or br["sel"]["cov"] >= inc["sel"]["cov"] + GATE["cov_gain"]))
    win = best if replace else "vl48_len"
    wp, wmin, wr = res[win]
    log(f"\nbest retrained: {best} (SEL5 cov {br['sel']['cov']:.3f}, ok {br['ok']}); incumbent SEL5 cov "
        f"{inc['sel']['cov']:.3f} (ok {inc['ok']}); winner: {win}  t={wr['t']} t_short={wr['ts']}")
    log("  per family (n, answered, correct): " + ", ".join(f"{k} {v}" for k, v in sorted(wr["sel"]["per"].items())))

    def slim(r):
        o = dict(t=r["t"], ts=r["ts"], ok=r["ok"], sim=r["sim"])
        for mm in ("sel", "old", "val4", "ir"):
            o[mm] = {x: r[mm][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall", "neg_src") if x in r[mm]}
            o[mm]["per"] = {a: list(v) for a, v in r[mm]["per"].items()}
        return o
    json.dump(dict(winner=win, best_retrained=best, replace=replace,
                   summary={k: dict(nmin=n, path=p, **slim(r)) for k, (p, n, r) in res.items()}),
              open(os.path.join(OUT, "round5.json"), "w"), indent=1)
    changed = False
    if emit:
        net = IntMLP.load(wp)
        cur = IntMLP.load(INCUMBENT).meta
        if not replace and (cur.get("threshold"), cur.get("threshold_short")) == (wr["t"], wr["ts"]):
            log("incumbent kept at its current thresholds: artefacts unchanged")
        else:
            assert net.shape() == [83, 16, 7] and wmin == O.N_MIN
            net.meta.update(name=win, window_runs=[wmin, O.N_WIN], threshold=wr["t"], threshold_short=wr["ts"],
                            selected_on="SEL5 (ROUND5.md)")
            net.save(V.WEIGHTS_VARLEN)
            ram = O.emit(net, wr["t"], wr["ts"], K, extra=dict(model=win, weights="weights_varlen.json",
                                                               previous="vl48_len, t 16 / t_short 8 (VARLEN.md)"))
            O.vectors(ram)
            changed = True
            log("artefacts written" + ("" if replace else " (incumbent weights; PARAMS thresholds only)"))
    return win, res, replace, changed


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "counts":
        counts(a[0], a[1])
    elif cmd == "train":
        train_local(a[0], a[1], a[2], a[3:] or None)
    elif cmd == "eval":
        wd = a[a.index("--weights") + 1] if "--weights" in a else os.path.join(OUT, "weights")
        evaluate_all(a[0], a[1], a[2], wd, emit="--emit" in a)
