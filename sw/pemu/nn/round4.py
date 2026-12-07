"""Round 4 of the on-chip recogniser (ROUND4.md): more and more varied real
training data, a new selection set VAL4 and a sealed FRESH4, four declared
candidates, selection on VAL4 only (round 3's rule over t x t_short).
Old VAL is reported for continuity. FRESH-TEST / FRESH-IR (R3_FINAL) and
FRESH4 (R4_FINAL) are never loaded here.

    cd sw
    python3 -m pemu.nn.round4 lists  DUMPS VEVOR            # inventory + the sealed FRESH4 list
    python3 -m pemu.nn.round4 train  DUMPS IRDB VEVOR [names]  # local training (<= 4 processes)
    python3 -m pemu.nn.round4 eval   DUMPS IRDB VEVOR [--weights DIR] [--emit]

On GitHub (CI.md): `ci_search prepare` also calls prepare_ci() (TRAIN
windows only: it never opens a VAL, VAL4, FRESH, FRESH4 or old-test
capture), and a config {"r4": NAME, "name": NAME} trains one candidate.
"""

import collections
import glob
import hashlib
import json
import os
import pickle
import random
import subprocess
import sys
import time
import zlib

import numpy as np

from . import data as D
from . import features as F
from . import irdb as I
from . import onchip as O
from . import sigrok_dumps as S
from . import train as T
from . import train3 as R
from . import varlen as V
from .model import IntMLP

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL") or os.environ.get("R4_FINAL"):
    sys.exit("round4 is a TRAIN / VAL4 study: unset R2_FINAL / R3_FINAL / R4_FINAL")

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(T.CACHE, "round4")
FRESH4_LIST = os.path.join(HERE, "round4_fresh4_files.txt")
FRESH3_LIST = os.path.join(HERE, "round3_fresh_files.txt")
NMIN = 48                      # vl48_len's window minimum
K = 5                          # windows per wire, voted (VAL, VAL4)
K_TRAIN = 20                   # windows per TRAIN wire
PER_DIR4 = 6                   # VAL4 / FRESH4: files per directory (evenly spaced)
R4_SEED = 72_000_000
WORKERS = int(os.environ.get("R4_WORKERS", "4"))
INCUMBENT = os.path.join(HERE, "weights_varlen.json")      # vl48_len (VARLEN.md)

# ----- sources (ROUND4.md, "Data") -----
SOURCES4 = {
    "sigrok": dict(url="https://github.com/sigrokproject/sigrok-dumps",
                   commit="0ad13477abc959d37fc9a5acbd23901c371c9c76",
                   licence="public domain (README: 'Unless noted otherwise, all dump files are hereby "
                           "released into the public domain by their authors')"),
    "vevor": dict(url="https://github.com/danshev/VEVOR-TV-Lift-in-Apple-Home",
                  commit="5983a62122a24f0b9dbf3994c3a7ea0b1e47ca04", licence="MIT (c) 2026 Dan Shevenell"),
}
# sigrok-dumps directories no earlier round could label (numeric or other
# probe names); channels from each directory's README probe table.
NEW4_SINGLE = [
    ("usb/cdc/silabs_cp2102/*.sr", "NRZ", r"^TX$"),
    ("usb/hid/serial/*.sr", "NRZ", r"^(TX|RX)$"),
]
NEW4_PAIRS = [
    ("i2c/gigabyte_6vle-vxl_i2c/*.sr", r"^0$", r"^3$"),        # README: probe 1 SCL, 4 SDA (1-based)
    ("i2c/melexis_mlx90614/*.sr", r"^5$", r"^7$"),             # README: probe 6 SCL, 8 SDA
    ("i2c/ltc2607/*.sr", r"^0$", r"^1$"),                      # README: 0 SCL, 1 SDA
    ("spi/adxl345/*.sr", r"^0$", r"^1$"),                      # 0 CLK, 1 MOSI
    ("spi/ad7920/*.sr", r"^0$", r"^1$"),                       # 0 CLK, 1 MISO
    ("spi/ltc2422/*.sr", r"^0$", r"^1$"),                      # 0 SCK, 1 SDO
    ("dac/ad5626/*.sr", r"^0$", r"^1$"),                       # 0 SCLK, 1 SDIN
    ("sht7x/*.sr", r"^SCK$", r"^DATA$"),
    ("sle44xx/sle4442/*.sr", r"^CLK$", r"^I/O$"),
    ("avr_pdi/atxmega128a1/*.sr", r"^reset$", r"^data$"),      # PDI_CLK is on RESET
    ("nfc/st25r39xx/*.sr", r"^0_CLK$", r"^2_MOSI$"),
]
# metadata samplerates that are wrong in the file (README states the rate)
RATE_FIX = {"spi/ad7920/ad7920_fast_read.sr": 5e6, "dac/ad5626/ad5626_write_dac.sr": 5e6,
            "i2c/ltc2607/ltc2607_write_dac.sr": 500e3}
VEVOR_SINGLE = [("captures/**/*.sr", "NRZ", r"^D[13]$")]       # 9600 8N1: D1 handset TX, D3 box TX
NEGATIVE_ALL = S.NEGATIVE                                       # every file, not 2 per directory

# ----- candidates (declared in ROUND4.md before any training) -----
GENS = {"g3": (3, R.R3_SEED), "g4": (4, R4_SEED), "g4b": (4, R4_SEED + 500_000)}
CANDIDATES = {
    "r4_len": dict(hidden=[16], cols=None, gens=["g3", "g4"], real_repeat=20),
    "r4_sim": dict(hidden=[16], cols=None, gens=["g3", "g4", "g4b"], real_repeat=4),
    "r4_cap": dict(hidden=[20], cols="prune64", gens=["g3", "g4"], real_repeat=20),
}
FIXED = {"w128_min32": (V.PREV, 32), "w128_min48": (V.PREV, 48)}     # weights128.json, no retrain
LR, CW, EPOCHS, SEED = V.LR, V.CW, V.EPOCHS, 1


def log(*a):
    print(*a, flush=True)


_edges = S.edges


def _edges_fixed(path, chans, **kw):
    rate, out = _edges(path, chans, **kw)
    for k, v in RATE_FIX.items():
        if path.replace(os.sep, "/").endswith(k):
            rate = v
    return rate, out


S.edges = _edges_fixed


# ----- catalogue and split -----

def fresh3_files():
    return {ln.split()[0] for ln in open(FRESH3_LIST) if ln.strip() and not ln.startswith("#")}


def _fresh3_dirs(root):
    out = set()
    for pat, *_ in S.FRESH_SINGLE + S.FRESH_PAIRS:
        out |= {os.path.dirname(p) for p in S._glob(root, pat)}
    for pat in S.FRESH_OTHER + S.FRESH_NEGATIVE:
        out |= {os.path.dirname(p) for p in S._glob(root, pat)}
    return out


def hash_split(src, rel):
    """New files: 70% TRAIN, 15% VAL4, 15% FRESH4 by crc32 of the file's path."""
    h = zlib.crc32(f"{src}:{rel}|r4".encode()) % 20
    return "TRAIN" if h < 14 else ("VAL4" if h < 17 else "FRESH4")


def catalogue4(root, vevor=None):
    """[(src, kind, fam, rel, chans, split)] for every labelled wire set.
    split: TRAIN (old TRAIN-REAL dirs, all files; new by hash), VAL (old VAL
    files, as rounds 2-3), OLDTEST (files round 3 scored as OLD-TEST: not
    used), RESERVE (unseen files in old VAL dirs: not used), FRESH (round-3
    FRESH-TEST files and directories: locked), VAL4, FRESH4 (new files, by
    the file's hash; ROUND4.md states why not by directory)."""
    used = {e[2] for e in S.catalogue(root)}
    olddirs = {os.path.dirname(p) for p in used}
    f3, f3d = fresh3_files(), _fresh3_dirs(root)
    ents = S.catalogue(root, (S.SINGLE + NEW4_SINGLE, S.PAIRS + NEW4_PAIRS, [], []), 10 ** 6)
    for pat in NEGATIVE_ALL:
        for p in sorted(S._glob(root, pat)):
            try:
                _, _, probes, _ = S.read_meta(os.path.join(root, p))
            except Exception:
                continue
            ents.append(("negative", "UNKNOWN", p, tuple(sorted(probes) or [0])))
    out = []
    for kind, fam, rel, chans in ents:
        d = os.path.dirname(rel)
        if rel in f3 or d in f3d:
            sp = "FRESH"
        elif rel in used:
            sp = R.r3_split(rel)
        elif d in olddirs and R.r3_split(rel) in ("TRAIN", "VAL"):
            sp = "TRAIN" if R.r3_split(rel) == "TRAIN" else "RESERVE"
        else:
            sp = hash_split("sigrok", rel)
        out.append(("sigrok", kind, fam, rel, chans, sp))
    if vevor:
        for kind, fam, rel, chans in S.catalogue(vevor, (VEVOR_SINGLE, [], [], []), 10 ** 6):
            out.append(("vevor", kind, fam, rel, chans, hash_split("vevor", rel)))
    return _cap(out)


def _cap(ents):
    """VAL4 / FRESH4: at most PER_DIR4 files per directory (S._pick)."""
    keep = {}
    for sp in ("VAL4", "FRESH4"):
        files = sorted({(e[0], e[3]) for e in ents if e[5] == sp})
        by = collections.defaultdict(list)
        for src, rel in files:
            by[src].append(rel)
        keep[sp] = {(src, r) for src, rels in by.items() for r in S._pick(rels, PER_DIR4)}
    return [e for e in ents if e[5] not in keep or (e[0], e[3]) in keep[e[5]]]


def fresh4_catalogue(ents):
    if os.environ.get("R4_FINAL") != "1":
        raise PermissionError("FRESH4 is sealed until round 4's final run (R4_FINAL=1)")
    return [e for e in ents if e[5] == "FRESH4"]


def roots(dumps, vevor):
    return {"sigrok": dumps, "vevor": vevor}


def lists(dumps, vevor):
    """Inventory (counts by split, source, family) and the sealed FRESH4 file
    list with SHA-256[:16]. No capture content is read beyond metadata
    (and the hashes)."""
    ents = catalogue4(dumps, vevor)
    rt = roots(dumps, vevor)
    files = collections.defaultdict(set)
    wires = collections.Counter()
    for src, kind, fam, rel, chans, sp in ents:
        files[(sp, src)].add(rel)
        n = 1 if kind == "pair" else len(chans)
        wires[(sp, src, "BUS" if kind == "pair" else fam)] += n
    f4 = sorted({(e[0], e[3]) for e in ents if e[5] == "FRESH4"})
    with open(FRESH4_LIST, "w") as f:
        f.write("# FRESH4 (round 4, sealed): source, file, sha256[:16]\n")
        for src, rel in f4:
            h = hashlib.sha256(open(os.path.join(rt[src], rel), "rb").read()).hexdigest()[:16]
            f.write(f"{src} {rel}  {h}\n")
    inv = dict(files={f"{a}/{b}": len(v) for (a, b), v in sorted(files.items())},
               wires={f"{a}/{b}/{c}": n for (a, b, c), n in sorted(wires.items())},
               val4_dirs=sorted({f"{e[0]}:{os.path.dirname(e[3])}" for e in ents if e[5] == "VAL4"}))
    log(json.dumps(inv, indent=1))
    return inv


# ----- recordings -----

def _rec_job(args):
    root, ent, windows, nmin = args
    src, kind, fam, rel, chans, sp = ent
    try:
        recs, rate = S.recordings(root, (kind, fam, rel, chans), nmax=O.N_WIN, windows=windows,
                                  clkdiv="auto", nmin=nmin)
    except Exception:
        return None
    return ent + (rate, recs)


def chip_cache4(rt, ents, parts, windows, nmin, tag):
    path = os.path.join(OUT, f"chip4_{tag}_{nmin}_w{windows}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    sel = [e for e in ents if e[5] in parts]
    assert not any(e[5] in ("FRESH", "FRESH4", "OLDTEST", "RESERVE") for e in sel)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        res = list(ex.map(_rec_job, [(rt[e[0]], e, windows, nmin) for e in sel], chunksize=2))
    out = [r for r in res if r is not None]
    os.makedirs(OUT, exist_ok=True)
    pickle.dump(out, open(path, "wb"))
    return out


def wires4(cache, k=K):
    """As varlen.wires over (src, kind, fam, rel, chans, split, rate, recs)."""
    six = [(kind, fam, f"{src}:{rel}", chans, rate, {c: (v[:k] if isinstance(v, list) else v)
                                                    for c, v in recs.items()})
           for src, kind, fam, rel, chans, sp, rate, recs in cache]
    old = R.r3_split
    try:
        R.r3_split = lambda rel: "X"
        return V.wires(six, "X")
    finally:
        R.r3_split = old


def ir_wires_all(irroot, nmin, part, per_file=10 ** 6):
    """varlen.ir_wires over every raw entry of each file (not the first 3)."""
    out = []
    for rel, name, d in I.entries(irroot, per_file=per_file):
        fam = I.label(d)
        if fam is None or I.split(rel) != part or I.recording(d) is None:
            continue
        ws = O.capture(1, V.ir_ticks(d), nmin, 1, O.N_WIN)
        out.append(dict(kind="ir", fam=fam, rel=rel, wins=[None if w is None else dict(
            f=O.extract(*O.window_of(w[2], 1)), n=len(w[2]) - 2, deg=False) for w in ws]))
    return out


def real_train(rt, ents, irroot, nmin=NMIN):
    """TRAIN4-REAL: every chip window (<= K_TRAIN per wire) of every TRAIN
    file (bus clocks PERIODIC, negatives UNKNOWN), and the first chip window
    of every IRDB-TRAIN raw entry. Returns X, y, the base repeat per row
    (negative windows < 128 runs: x NEG_SHORT_REPEAT) and counts."""
    cache = chip_cache4(rt, ents, ("TRAIN",), K_TRAIN, nmin, "train")
    X, y, rep, cnt = [], [], [], collections.Counter()
    for src, kind, fam, rel, chans, sp, rate, recs in cache:
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            for w in recs[c]:
                if w is None:
                    continue
                X.append(O.extract(*O.window_of(w, 1)))
                y.append(D.FAMILIES.index(lab))
                rep.append(V.NEG_SHORT_REPEAT if kind == "negative" and len(w) - 2 < O.N_WIN else 1)
                cnt[(src, lab)] += 1
    for x in ir_wires_all(irroot, nmin, "TRAIN"):
        for w in x["wins"]:
            if w is not None:
                X.append(w["f"])
                y.append(D.FAMILIES.index(x["fam"]))
                rep.append(1)
                cnt[("irdb", x["fam"])] += 1
    return (np.array(X, dtype=np.uint8).reshape(-1, 83), np.array(y, dtype=np.int64), np.array(rep),
            {f"{a}/{b}": n for (a, b), n in sorted(cnt.items())})


# ----- generated windows -----

def _gen_job(args):
    src, seeds, lo, hi, n_aug, salt, aug = args
    out = []
    for seed in seeds:
        b = D.base(src, seed)
        rng = random.Random(seed * 7 + 1 + salt)
        for _ in range(n_aug):
            n = rng.randint(lo, hi)
            w = D.augment(b, rng, aug=aug, nfix=n)
            if w is None or len(w) - 2 < lo:
                continue
            out.append((O.extract(w[0] & 1, w[2:2 + n]), D.FAMILIES.index(b["family"])))
    return out


def generated(g, nmin=NMIN):
    """varlen.generated (g3 is the same set) with the augmentation level and seed of GENS[g]."""
    aug, seed0 = GENS[g]
    path = os.path.join(OUT, f"gen4_{g}_{nmin}_{seed0}_a{aug}_{V.N_BASE}x{V.N_AUG}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"]
    jobs = []
    for s in R.sources(True):
        idx = list(D.SOURCES).index(s)
        seeds = [seed0 + 1000 * idx + i for i in range(V.N_BASE)]
        for k in range(0, V.N_BASE, 50):
            jobs.append((s, seeds[k:k + 50], nmin, O.N_WIN, V.N_AUG, 0, aug))
            if s in D.NEG3:
                jobs.append((s, seeds[k:k + 50], nmin, O.N_WIN - 1, V.NEG_SHORT_AUG, 5, aug))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        rows = [r for rs in ex.map(_gen_job, jobs) for r in rs]
    X = np.array([r[0] for r in rows], dtype=np.uint8)
    y = np.array([r[1] for r in rows], dtype=np.int64)
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(path, X=X, y=y)
    return X, y


# ----- training -----

def prune64():
    """The 64 inputs with the largest sum |W1| in the pre-round-4 vl48_len
    (weights_varlen.json, trained on round-3 TRAIN data only): fixed before
    any round-4 training."""
    net = IntMLP.load(INCUMBENT)
    W = np.abs(np.array(net.layers[0][0]))
    score = W.sum(axis=0)
    top = sorted(np.argsort(-score, kind="stable")[:64].tolist())
    return [net.cols[i] for i in top]


def train_candidate(name, Xr, yr, rep, out_dir):
    c = CANDIDATES[name]
    path = os.path.join(out_dir, name + ".json")
    if os.path.exists(path):
        return path
    os.environ["OMP_NUM_THREADS"] = "1"
    parts = [generated(g) for g in c["gens"]]
    n_gen = sum(len(p[1]) for p in parts)
    r = rep * c["real_repeat"]
    X = np.concatenate([p[0] for p in parts] + [np.repeat(Xr, r, 0)])
    y = np.concatenate([p[1] for p in parts] + [np.repeat(yr, r, 0)])
    cols = prune64() if c["cols"] == "prune64" else R.cols(V.BLOCKS)
    t0 = time.time()
    p = T.train(X[:, cols], y, len(D.FAMILIES), epochs=EPOCHS, lr=(LR, LR / 3), seed=SEED, batch=512,
                hidden=tuple(c["hidden"]), cw_power=CW, log=lambda *a: None)
    extra = dict(name=name, round=4, hidden=c["hidden"], lr=LR, cw_power=CW, gens=c["gens"],
                 real_repeat=c["real_repeat"], window_runs=[NMIN, O.N_WIN], f31="N >> 2",
                 n_generated=int(n_gen), n_real=int(len(yr)), n_train=int(len(y)),
                 train_seconds=round(time.time() - t0))
    if c["cols"]:
        extra.update(cols=cols, features=len(cols))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out_dir, exist_ok=True)
    net.save(path)
    log(f"{name}: {net.shape()} {net.weight_bytes()} B, {len(y)} rows ({n_gen} generated), "
        f"{round(time.time() - t0)} s")
    return path


def _train_job(args):
    name, real_path, out_dir = args
    z = np.load(real_path)
    return train_candidate(name, z["X"], z["y"], z["rep"], out_dir)


def build_real(dumps, irroot, vevor):
    path = os.path.join(OUT, f"real4_{NMIN}.npz")
    if not os.path.exists(path):
        ents = catalogue4(dumps, vevor)
        X, y, rep, cnt = real_train(roots(dumps, vevor), ents, irroot)
        np.savez_compressed(path, X=X, y=y, rep=rep)
        json.dump(cnt, open(path + ".counts.json", "w"), indent=1)
    return path


def train_local(dumps, irroot, vevor, names=None):
    real = build_real(dumps, irroot, vevor)
    names = names or list(CANDIDATES)
    for c in names:                       # the generated sets first (each uses WORKERS processes)
        for g in CANDIDATES[c]["gens"]:
            generated(g)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(WORKERS, len(names))) as ex:
        return list(ex.map(_train_job, [(n, real, os.path.join(OUT, "weights")) for n in names]))


# ----- CI hooks (ci_search.py) -----

def fetch(url, commit, dest):
    if os.path.isdir(dest):
        return dest
    subprocess.run(["git", "init", "-q", dest], check=True)
    subprocess.run(["git", "-C", dest, "remote", "add", "origin", url], check=True)
    subprocess.run(["git", "-C", dest, "fetch", "-q", "--depth", "1", "origin", commit], check=True)
    subprocess.run(["git", "-C", dest, "checkout", "-q", "FETCH_HEAD"], check=True)
    return dest


def prepare_ci(sigrok, irroot, out):
    """TRAIN4-REAL for the shards: out/real4_48.npz (+ counts). Reads only TRAIN captures."""
    os.makedirs(out, exist_ok=True)
    v = SOURCES4["vevor"]
    import tempfile
    vevor = fetch(v["url"] + ".git", v["commit"], os.path.join(tempfile.gettempdir(), "r4_vevor"))
    global OUT
    OUT = out
    p = build_real(sigrok, irroot, vevor)
    for f in glob.glob(os.path.join(out, "chip4_*.pkl")):
        os.remove(f)
    log("round 4 TRAIN-REAL:", open(p + ".counts.json").read())


def ci_train(name, data_dir, out, workers=None):
    global WORKERS
    WORKERS = workers or WORKERS
    z = np.load(os.path.join(data_dir, "r4", f"real4_{NMIN}.npz"))
    t0 = time.time()
    path = train_candidate(name, z["X"], z["y"], z["rep"], os.path.join(out, "weights"))
    net = IntMLP.load(path)
    return dict(name=name, config=dict(r4=name, **CANDIDATES[name]), ok=True, r4=True,
                bytes=net.weight_bytes(), macs=net.macs(), shape=net.shape(),
                seconds=round(time.time() - t0), weights=os.path.relpath(path, out))


# ----- evaluation and selection (local) -----

def sets4(dumps, irroot, vevor, nmin):
    path = os.path.join(OUT, f"sets4_{nmin}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    ents = catalogue4(dumps, vevor)
    c4 = chip_cache4(roots(dumps, vevor), ents, ("VAL4",), K, nmin, "val4")
    old = V.load_sets(dumps, irroot, nmin)            # round-3 VAL, IRDB-VAL, sim (VARLEN.md)
    s = dict(val=wires4(c4), old=old["val"], irval=old["irval"], sim128=old["sim128"], simvar=old["simvar"])
    v = s["val"]
    nw = [w for x in v for w in x["wins"]]
    log(f"[nmin {nmin}] VAL4 wires {sum(x['kind'] != 'negative' for x in v)} + negatives "
        f"{sum(x['kind'] == 'negative' for x in v)}; windows {len(nw)} (128 runs: "
        f"{sum(w is not None and w['n'] == O.N_WIN for w in nw)}, shorter: "
        f"{sum(w is not None and w['n'] < O.N_WIN for w in nw)}, abandoned: {sum(w is None for w in nw)}); "
        f"wires with no window: {sum(not x['wins'] for x in v)}")
    pickle.dump(s, open(path, "wb"))
    return s


def evaluate_all(dumps, irroot, vevor, wdir, emit=False):
    sets = {n: sets4(dumps, irroot, vevor, n) for n in (32, 48)}
    rows = {"vl48_len (incumbent)": (INCUMBENT, 48)}
    rows.update(FIXED)
    for n in CANDIDATES:
        rows[n] = (os.path.join(wdir, n + ".json"), NMIN)
    res = {}
    for k, (p, nmin) in rows.items():
        if not os.path.exists(p):
            log(f"missing {p}")
            continue
        res[k] = (p, nmin, V.evaluate(IntMLP.load(p), sets[nmin]))
    log("")
    for k, (p, nmin, r) in res.items():
        net = IntMLP.load(p)
        m, o = r["val"], r["old"]
        log(f"{k:22s} {str(net.shape()):14s} {net.weight_bytes():5d} B min {nmin} | t {r['t']:3d} ts {r['ts']:3d} | "
            f"VAL4 {V.fmt(m)} (n {m['n']}+{m['neg_n']}) | 1-win {V.fmt(r['val1'])} | old VAL {V.fmt(o)} | "
            f"IRDB-VAL {r['ir']['awa']:.3f}/{r['ir']['cov']:.3f} | sim128 {r['sim128']:.3f} simvar {r['simvar']:.3f}")
    cands = [k for k in res if k != "vl48_len (incumbent)" and IntMLP.load(res[k][0]).weight_bytes() <= 1536]
    win = max(cands, key=lambda k: V.key(res[k][2]))
    wp, wmin, wr = res[win]
    inc = res["vl48_len (incumbent)"][2]
    ok = lambda m: m["awa"] >= V.GATE["awa"] and m["neg"] >= V.GATE["neg"]
    beats = ok(wr["val"]) and wr["val"]["cov"] > (inc["val"]["cov"] if ok(inc["val"]) else -1)
    log(f"\nwinner on VAL4: {win} (min {wmin})  t={wr['t']} t_short={wr['ts']}; beats vl48_len on VAL4: {beats}")
    log("  per family (n, answered, correct): " + ", ".join(f"{f} {v}" for f, v in sorted(wr["val"]["per"].items())))

    def slim(r):
        o = dict(t=r["t"], ts=r["ts"], sim128=r["sim128"], simvar=r["simvar"])
        for m in ("val", "val_same", "val1", "old", "ir"):
            o[m] = {x: r[m][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall") if x in r[m]}
            o[m]["per"] = {f: list(v) for f, v in r[m]["per"].items()}
        return o
    json.dump(dict(winner=win, beats_incumbent=beats, summary={k: dict(nmin=n, path=p, **slim(r))
                                                               for k, (p, n, r) in res.items()}),
              open(os.path.join(OUT, "round4.json"), "w"), indent=1)
    if emit and beats:
        net = IntMLP.load(wp)
        if net.shape() != [83, 16, 7]:
            log("winner is not 83-16-7: the RAM layout (onchip.emit) would change; artefacts NOT written")
            return win, res, beats
        if wmin != O.N_MIN:
            log(f"set onchip.N_MIN = {wmin} first; artefacts NOT written")
            return win, res, beats
        net.meta.update(name=win, window_runs=[wmin, O.N_WIN], threshold=wr["t"], threshold_short=wr["ts"])
        net.save(V.WEIGHTS_VARLEN)
        ram = O.emit(net, wr["t"], wr["ts"], K, extra=dict(model=win, weights="weights_varlen.json",
                                                           previous="vl48_len (VARLEN.md)"))
        O.vectors(ram)
        log("artefacts written")
    return win, res, beats


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "lists":
        lists(a[0], a[1])
    elif cmd == "train":
        train_local(a[0], a[1], a[2], a[3:] or None)
    elif cmd == "eval":
        wd = a[a.index("--weights") + 1] if "--weights" in a else os.path.join(OUT, "weights")
        evaluate_all(a[0], a[1], a[2], wd, emit="--emit" in a)
