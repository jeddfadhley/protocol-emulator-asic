"""Round 6 of the on-chip recogniser (ROUND6.md): the round-5 winner
r5_irall against the same recipe with the round-6 real data (R6_DATA.md).
Shape frozen at 83-16-7, N_MIN 48, layout 2.

    cd sw
    python3 -s -E -m pemu.nn.round6 split  [R6ROOT]                    # SEL6 / TRAIN split of the new sources
    python3 -s -E -m pemu.nn.round6 train  DUMPS IRDB VEVOR [names]    # local training (<= 4 processes)
    python3 -s -E -m pemu.nn.round6 eval   DUMPS IRDB VEVOR [--weights DIR] [--emit]

SEL6 = SEL5 (round 5's selection set, unchanged) + the new sources whose
hash says SEL6 (source-disjoint from TRAIN). TRAIN6-REAL = round 5's
TRAIN-REAL with every IRDB entry (r5_irall's) + the new TRAIN sources.
FRESH-TEST, FRESH-IR and FRESH4 are never loaded.

On GitHub (CI.md): `ci_search prepare` also calls prepare_ci() (TRAIN
sources only) and a config {"r6": NAME, "name": NAME} trains one candidate.
"""

import collections
import json
import os
import pickle
import sys
import time
import zlib

import numpy as np

from . import data as D
from . import onchip as O
from . import r6data as R6
from . import round4 as R4
from . import round5 as R5
from . import train as T
from . import train3 as R
from . import varlen as V
from .model import IntMLP

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL") or os.environ.get("R4_FINAL"):
    sys.exit("round6 is a TRAIN / SEL6 study: unset R2_FINAL / R3_FINAL / R4_FINAL")

OUT = os.path.join(T.CACHE, "round6")
NMIN, K, K_TRAIN = 48, 5, R4.K_TRAIN
WORKERS = int(os.environ.get("R6_WORKERS", "4"))
INCUMBENT = V.WEIGHTS_VARLEN                     # r5_irall, t 32 / t_short 8 (ROUND5.md)
GATE = dict(R5.GATE)                             # awa .95, neg .80, neg_src .60, src_min 5, t_min 8, cov_gain .03
SPLIT_MIN = dict(neg_sources=2, neg_wires=5, pos_wires=30)

CANDIDATES = {
    "r6_irall": dict(init=None, epochs=V.EPOCHS),          # r5_irall's recipe, new data
    "r6_ft": dict(init=INCUMBENT, epochs=(10, 20)),        # r5_irall warm start, new data
}


def log(*a):
    print(*a, flush=True)


# ----- split (ROUND6.md) -----

def hsplit(src):
    return "SEL6" if zlib.crc32(f"{src}|r6".encode()) % 3 == 0 else "TRAIN"


def split(counts_table):
    """{source: SEL6 / TRAIN}: by hash; then, while the SEL6 slice has fewer
    than 2 negative sources of >= 5 wires or fewer than 30 positive wires,
    the TRAIN source next in hash order that has negatives (resp. positives)
    moves to SEL6. counts_table: r6data.counts' table."""
    sp = {s: hsplit(s) for s in R6.SOURCES}
    order = sorted((s for s in R6.SOURCES if sp[s] == "TRAIN"), key=lambda s: zlib.crc32(f"{s}|r6".encode()))

    def stats():
        neg = sum(counts_table.get(s, {}).get("UNKNOWN:wires", 0) >= SPLIT_MIN["neg_wires"] for s in sp if sp[s] == "SEL6")
        pos = sum(v for s in sp if sp[s] == "SEL6" for k, v in counts_table.get(s, {}).items()
                  if k.endswith(":wires") and not k.startswith("UNKNOWN"))
        return neg, pos
    added = []
    while True:
        neg, pos = stats()
        if neg >= SPLIT_MIN["neg_sources"] and pos >= SPLIT_MIN["pos_wires"]:
            break
        want = "UNKNOWN" if neg < SPLIT_MIN["neg_sources"] else None
        nxt = next((s for s in order if s not in added and (
            counts_table.get(s, {}).get("UNKNOWN:wires", 0) >= SPLIT_MIN["neg_wires"] if want else
            any(k.endswith(":wires") and not k.startswith("UNKNOWN") for k in counts_table.get(s, {})))), None)
        if nxt is None:
            break
        sp[nxt] = "SEL6"
        added.append(nxt)
    split.added = added
    return sp


SPLIT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "r6_split.json")


def make_split(root):
    """Compute the split from the round-6 counts (metadata + chip-window
    counts, no model) and write r6_split.json (committed with ROUND6.md)."""
    ents = R6.catalogue(root, WORKERS)
    _, tab, nf, errs = R6.counts(root, WORKERS, K_TRAIN, ents)
    sp = split(tab)
    json.dump(dict(split=sp, added=split.added, table=tab, files=nf), open(SPLIT_FILE, "w"), indent=1)
    return sp


def load_split():
    return json.load(open(SPLIT_FILE))["split"]


def new_entries(root, part, out=None):
    """Catalogue entries of the round-6 sources in split `part` (cached; only
    those sources' files are opened)."""
    out = out or OUT
    path = os.path.join(out, f"r6cat_{part}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    sp = load_split()
    ents = R6.catalogue(root, WORKERS, names=[s for s in R6.SOURCES if sp[s] == part])
    os.makedirs(out, exist_ok=True)
    pickle.dump(ents, open(path, "wb"))
    return ents


# ----- recordings of the new sources -----

def _file_job(args):
    root, rel, ents, windows = args
    try:
        return R6.file_recordings(root, rel, ents, windows, NMIN)
    except Exception:
        return []


def new_cache(root, part, windows, out=None):
    """Rows (src, kind, fam, rel, chans, split, rate, recs, source) as
    round5.chip_cache5, over the new sources of split `part`."""
    out = out or OUT
    path = os.path.join(out, f"chip6_{part}_{NMIN}_w{windows}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    sel = new_entries(root, part, out)
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(root, rel, es, windows) for rel, es in R6.by_file(sel).items()]
    with ProcessPoolExecutor(WORKERS) as ex:
        res = [x for r in ex.map(_file_job, jobs) for x in r]
    rows = []
    for ent, recs, rate in res:
        name, kind, fam, rel, chans, h = ent
        kind5 = "negative" if fam == "NEG" else kind
        fam5 = "UNKNOWN" if fam == "NEG" else fam
        rows.append(("r6", kind5, fam5, rel, chans, part, rate, recs, "r6:" + name if fam == "NEG" else None))
    os.makedirs(out, exist_ok=True)
    pickle.dump(rows, open(path, "wb"))
    return rows


# ----- TRAIN6-REAL -----

def real_new(root, out=None):
    """The new TRAIN sources' chip windows (<= K_TRAIN per wire) as round 5's
    real_train5 makes them: labelled wires their family, a pair's clock wire
    PERIODIC, negatives UNKNOWN (short windows x NEG_SHORT_REPEAT)."""
    X, y, rep, neg, cnt = [], [], [], [], collections.Counter()
    for src, kind, fam, rel, chans, sp, rate, recs, nsrc in new_cache(root, "TRAIN", K_TRAIN, out):
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            if recs.get(("n", c), 0) < 16:
                continue
            for w in recs.get(c, []):
                if w is None:
                    continue
                X.append(O.extract(*O.window_of(w, 1)))
                y.append(D.FAMILIES.index(lab))
                isneg = kind == "negative"
                rep.append(V.NEG_SHORT_REPEAT if isneg and len(w) - 2 < O.N_WIN else 1)
                neg.append(isneg)
                cnt[nsrc if isneg else f"r6/{lab}"] += 1
    return (np.array(X, dtype=np.uint8).reshape(-1, 83), np.array(y, dtype=np.int64), np.array(rep, dtype=np.int64),
            np.array(neg, dtype=bool), dict(sorted(cnt.items())))


def real_path(out=None):
    return os.path.join(out or OUT, f"real6_all_{NMIN}.npz")


def build_real(r5_real, root, out=None):
    """TRAIN6-REAL = round 5's real5_all (r5_irall's real data) + the new TRAIN sources."""
    path = real_path(out)
    if os.path.exists(path):
        return path
    z = np.load(r5_real)
    X, y, rep, neg, cnt = real_new(root, out)
    np.savez_compressed(path, X=np.concatenate([z["X"], X]), y=np.concatenate([z["y"], y]),
                        rep=np.concatenate([z["rep"], rep]), neg=np.concatenate([z["neg"], neg]))
    c5 = json.load(open(r5_real + ".counts.json")) if os.path.exists(r5_real + ".counts.json") else {}
    json.dump(dict(round5=c5, new=cnt, n_round5=int(len(z["y"])), n_new=int(len(y))), open(path + ".counts.json", "w"),
              indent=1)
    return path


# ----- training -----

def train_candidate(name, out_dir, data_dir=None):
    c = CANDIDATES[name]
    path = os.path.join(out_dir, name + ".json")
    if os.path.exists(path):
        return path
    os.environ["OMP_NUM_THREADS"] = "1"
    Xg, yg, gcnt = R5.generated5()
    Xr, yr, share = R5.real_mix(np.load(real_path(data_dir)))
    X, y = np.concatenate([Xg, Xr]), np.concatenate([yg, yr])
    cols = R.cols(V.BLOCKS)
    init = [np.array(v) for v in json.load(open(c["init"]))["float"]] if c["init"] else None
    t0 = time.time()
    p = T.train(X[:, cols], y, len(D.FAMILIES), epochs=c["epochs"], lr=(V.LR, V.LR / 3), seed=1, batch=512,
                hidden=(16,), cw_power=V.CW, init=init, log=lambda *a: None)
    gneg = sum(v for k, v in gcnt.items() if k in D.NEG3 + D.NEG5_TRAIN)
    extra = dict(name=name, round=6, hidden=[16], lr=V.LR, cw_power=V.CW, epochs=list(c["epochs"]),
                 warm_start="r5_irall (weights_varlen.json)" if c["init"] else None, irdb="all",
                 window_runs=[NMIN, O.N_WIN], f31="N >> 2", n_generated=int(len(yg)),
                 generated_neg_share=round(gneg / len(yg), 4), n_real=int(len(yr)), real_neg_share=round(share, 4),
                 n_train=int(len(y)), train_seconds=round(time.time() - t0))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out_dir, exist_ok=True)
    net.save(path)
    log(f"{name}: {net.shape()} {net.weight_bytes()} B, {len(y)} rows ({len(yg)} generated; real {len(yr)}, "
        f"neg share {share:.3f}), {round(time.time() - t0)} s")
    return path


def train_local(dumps, irroot, vevor, root, names=None):
    R5.build_real(dumps, irroot, vevor)
    build_real(R5.real_path("all"), root)
    R5.generated5()
    names = names or list(CANDIDATES)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(WORKERS, len(names))) as ex:
        return list(ex.map(train_candidate, names, [os.path.join(OUT, "weights")] * len(names)))


# ----- CI hooks (ci_search.py) -----

def prepare_ci(sigrok, irroot, out, r5_dir):
    """TRAIN6-REAL for the shards: fetch the round-6 files (r6_files.json,
    SHA-256 checked), record the TRAIN sources only, add round 5's real5_all."""
    import tempfile
    root = os.path.join(tempfile.gettempdir(), "r6_data")
    sp = load_split()
    R6.fetch(root, names=[s for s in R6.SOURCES if sp[s] == "TRAIN"])    # TRAIN sources only
    os.makedirs(out, exist_ok=True)
    build_real(R5.real_path("all", r5_dir), root, out)
    for f in os.listdir(out):
        if f.startswith("chip6_") or f.startswith("r6cat_"):
            os.remove(os.path.join(out, f))
    log("round 6 TRAIN6-REAL:", open(real_path(out) + ".counts.json").read())


def ci_train(name, data_dir, out, workers=None):
    global WORKERS
    WORKERS = workers or WORKERS
    R5.WORKERS = WORKERS
    t0 = time.time()
    path = train_candidate(name, os.path.join(out, "weights"), os.path.join(data_dir, "r6"))
    net = IntMLP.load(path)
    return dict(name=name, config=dict(r6=name, init=os.path.basename(CANDIDATES[name]["init"] or "") or None,
                                       epochs=list(CANDIDATES[name]["epochs"])), ok=True,
                r6=True, bytes=net.weight_bytes(), macs=net.macs(), shape=net.shape(),
                seconds=round(time.time() - t0), weights=os.path.relpath(path, out))


# ----- evaluation and selection (local, SEL6 only) -----

def sets6(dumps, irroot, vevor, root):
    path = os.path.join(OUT, f"sets6_{NMIN}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    s5 = R5.sets5(dumps, irroot, vevor, NMIN)            # SEL5, VAL4, old VAL, IRDB-VAL (cached by round 5)
    rows = new_cache(root, "SEL6", K)
    src = {f"r6:{r[3]}": r[8] for r in rows if r[1] == "negative"}
    new = R4.wires4([r[:8] for r in rows])
    for x in new:
        x["source"] = src.get(x["rel"]) if x["kind"] == "negative" else None
    s = dict(sel5=s5["sel"], new=new, val4=s5["val4"], old=s5["old"], irval=s5["irval"])
    log(f"SEL6 = SEL5 {sum(x['kind'] != 'negative' for x in s5['sel'])} + {sum(x['kind'] == 'negative' for x in s5['sel'])} neg"
        f"; new {sum(x['kind'] != 'negative' for x in new)} + {sum(x['kind'] == 'negative' for x in new)} neg "
        f"{dict(collections.Counter(x['source'] for x in new if x['kind'] == 'negative'))}")
    pickle.dump(s, open(path, "wb"))
    return s


def evaluate6(net, sets, sm):
    p5, pn = R5.preds5(net, sets["sel5"]), R5.preds5(net, sets["new"])
    t, ts, m = R5.choose5(p5 + pn)
    return dict(t=t, ts=ts, sel=m, ok=R5.ok5(m), sel5=R5.score5(p5, t, ts), new=R5.score5(pn, t, ts),
                old=V.score(V.preds(net, sets["old"]), t, ts), val4=V.score(V.preds(net, sets["val4"]), t, ts),
                ir=V.score(V.preds(net, sets["irval"]), t, ts), sim=R5.sim_report(net, sm))


def evaluate_all(dumps, irroot, vevor, root, wdir, emit=False):
    sets = sets6(dumps, irroot, vevor, root)
    sm = R5.sims()
    rows = {"r5_irall": INCUMBENT}
    for n in CANDIDATES:
        rows[n] = os.path.join(wdir, n + ".json")
    res = {}
    for k, p in rows.items():
        if not os.path.exists(p):
            log(f"missing {p}")
            continue
        res[k] = (p, evaluate6(IntMLP.load(p), sets, sm))
    f = lambda m: f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"
    for k, (p, r) in res.items():
        m = r["sel"]
        log(f"{k:9s} t {r['t']:3d} ts {r['ts']:3d} | SEL6 {f(m)} ok {r['ok']} (n {m['n']}+{m['neg_n']}) | SEL5 part "
            f"{f(r['sel5'])} | new part {f(r['new'])} | per source " +
            ", ".join(f"{s} {v[1]}/{v[0]}" for s, v in m["neg_src"].items()) +
            f" | old VAL {f(r['old'])} | VAL4 {f(r['val4'])} | IRDB-VAL {r['ir']['awa']:.3f}/{r['ir']['cov']:.3f} "
            f"| sim {r['sim']['all']:.3f} (trained {r['sim']['trained']:.3f}, held-out {r['sim']['held']:.3f})")
    inc = res["r5_irall"][1]
    cands = [k for k in CANDIDATES if k in res and IntMLP.load(res[k][0]).weight_bytes() <= 1536]
    best = max(cands, key=lambda k: (res[k][1]["ok"], res[k][1]["sel"]["cov"])) if cands else None
    br = res[best][1] if best else None
    replace = bool(br and br["ok"] and br["sel"]["cov"] >= inc["sel"]["cov"] + GATE["cov_gain"])
    win = best if replace else "r5_irall"
    wp, wr = res[win]
    log(f"\nbest retrained: {best} (SEL6 cov {br['sel']['cov']:.3f}, ok {br['ok']}); incumbent SEL6 cov "
        f"{inc['sel']['cov']:.3f} (ok {inc['ok']}); winner: {win} t={wr['t']} t_short={wr['ts']}")
    log("  per family (n, answered, correct): " + ", ".join(f"{k} {v}" for k, v in sorted(wr["sel"]["per"].items())))

    def slim(r):
        o = dict(t=r["t"], ts=r["ts"], ok=r["ok"], sim=r["sim"])
        for mm in ("sel", "sel5", "new", "old", "val4", "ir"):
            o[mm] = {x: r[mm][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall", "neg_src") if x in r[mm]}
            o[mm]["per"] = {a: list(v) for a, v in r[mm]["per"].items()}
        return o
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(winner=win, best_retrained=best, replace=replace,
                   summary={k: dict(path=p, **slim(r)) for k, (p, r) in res.items()}),
              open(os.path.join(OUT, "round6.json"), "w"), indent=1)
    changed = False
    if emit and replace:
        net = IntMLP.load(wp)
        assert net.shape() == [83, 16, 7]
        import shutil
        shutil.copy(INCUMBENT, os.path.join(V.DIR, "weights_r5_irall.json"))
        net.meta.update(name=win, window_runs=[NMIN, O.N_WIN], threshold=wr["t"], threshold_short=wr["ts"],
                        selected_on="SEL6 (ROUND6.md)")
        net.save(V.WEIGHTS_VARLEN)
        ram = O.emit(net, wr["t"], wr["ts"], K, extra=dict(model=win, weights="weights_varlen.json",
                                                           previous="r5_irall, t 32 / t_short 8 (ROUND5.md)"))
        O.vectors(ram)
        changed = True
        log("artefacts written")
    elif emit:
        log("incumbent kept: artefacts unchanged (ROUND6.md)")
    return win, res, replace, changed


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "split":
        sp = make_split(a[0] if a else R6.ROOT_DEFAULT)
        log(json.dumps(dict(split=sp, added=split.added), indent=1))
    elif cmd == "train":
        train_local(a[0], a[1], a[2], R6.ROOT_DEFAULT, a[3:] or None)
    elif cmd == "eval":
        wd = a[a.index("--weights") + 1] if "--weights" in a else os.path.join(OUT, "weights")
        evaluate_all(a[0], a[1], a[2], R6.ROOT_DEFAULT, wd, emit="--emit" in a)
