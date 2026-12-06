"""Round 7 of the on-chip recogniser (ROUND7.md): coverage on bursty real
traffic, the round-7 real data (R7_DATA.md, permissive sources only) and a
per-source cap. Shape stays 83-16-7 (no RAM left for a bigger net).

    cd sw
    python3 -s -E -m pemu.nn.round7 split                                # SEL7 / TRAIN split of the permissive r7 sources -> r7_split.json
    python3 -s -E -m pemu.nn.round7 counts DUMPS VEVOR                   # wires / windows per listening rule (no model)
    python3 -s -E -m pemu.nn.round7 real                                 # TRAIN7-REAL (local; the same as CI builds)
    python3 -s -E -m pemu.nn.round7 eval   DUMPS IRDB VEVOR --weights DIR [--emit]

Part A (models) is scored under the current chip rule L0; Part B (listening
rules L1..L6: vote, K, timeouts, gap handling, N_MIN) is evaluated for the
Part-A winner and is a recommendation for the firmware only (ROUND7.md).
FRESH-TEST, FRESH-IR and FRESH4 are never loaded.

On GitHub (CI.md): `ci_search prepare` also calls prepare_ci() (TRAIN
sources only) and a config {"r7": NAME, "name": NAME} trains one candidate.
"""

import collections
import json
import os
import pickle
import sys
import time
import zlib

import numpy as np

from . import captures as C
from . import data as D
from . import onchip as O
from . import r6data as R6
from . import r7data as R7
from . import round4 as R4
from . import round5 as R5
from . import round6 as R6R
from . import sigrok_dumps as S
from . import train as T
from . import train3 as R
from . import varlen as V
from . import evaluate as E
from .model import IntMLP

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL") or os.environ.get("R4_FINAL"):
    sys.exit("round7 is a TRAIN / SEL7 study: unset R2_FINAL / R3_FINAL / R4_FINAL")

OUT = os.path.join(T.CACHE, "round7")
NMIN, K, K_TRAIN, NMAX = 48, 5, R4.K_TRAIN, O.N_WIN
WORKERS = int(os.environ.get("R7_WORKERS", "4"))
INCUMBENT = V.WEIGHTS_VARLEN                     # r6_ft, t 32 / t_short 8 (ROUND6.md)
GATE = dict(R5.GATE)                             # awa .95, neg .80, neg_src .60, src_min 5, t_min 8, cov_gain .03
CAP = 300                                        # chip windows per real source in TRAIN7-REAL (before repeats)
EDGE_LIMIT = 20000                               # edges read per channel when building windows

COPYLEFT = sorted(s for s, v in R7.SOURCES.items() if v.get("copyleft"))
USED = [s for s in R7.SOURCES if s not in COPYLEFT]
FIX_FAMS = ("MANCH", "PWMBIT")

CANDIDATES = {
    "r7_ft": dict(init=INCUMBENT, epochs=(10, 20), real_repeat=20),       # r6_ft warm start, capped new data
    "r7_irall": dict(init=None, epochs=V.EPOCHS, real_repeat=20),         # fresh, r6_irall's recipe, same data
    "r7_ft_r40": dict(init=INCUMBENT, epochs=(10, 20), real_repeat=40),   # warm start, real positives x 40
}

# Capture variants (the chip's window rule) and listening rules (ROUND7.md).
CAPS = {
    "c0": dict(nmin=48, max_to=16, gap="mod"),        # the current chip (onchip.capture)
    "c64": dict(nmin=48, max_to=64, gap="mod"),       # longer listening: abandon after 64 timeouts
    "crs": dict(nmin=48, max_to=16, gap="restart"),   # a timeout with < N_MIN runs restarts the window
    "c32": dict(nmin=32, max_to=16, gap="mod"),       # N_MIN 32
    "csat": dict(nmin=48, max_to=16, gap="sat"),      # the run across a gap stored as 65,535 (joined, saturated)
}
RULES = {
    "L0": dict(cap="c0", k=5, vote="maj"),
    "L1": dict(cap="c0", k=5, vote="agree"),
    "L2": dict(cap="c0", k=7, vote="agree"),
    "L3": dict(cap="c64", k=7, vote="agree"),
    "L4": dict(cap="crs", k=7, vote="agree"),
    "L5": dict(cap="c32", k=7, vote="agree"),
    "L6": dict(cap="csat", k=7, vote="agree"),
}
KMAX = 7


def log(*a):
    print(*a, flush=True)


# ----- split -----

def crc(s):
    return zlib.crc32(f"{s}|r7".encode())


def hsplit(s):
    return "SEL7" if crc(s) % 3 == 0 else "TRAIN"


def split(tab):
    """{source: SEL7 / TRAIN} over the permissive sources: by hash; then for
    MANCH and PWMBIT (families with >= 2 sources), if one side has none of
    the family's sources, the family's source with the smallest crc moves
    there; then SEL7 must hold a negative source of >= 5 wires (else the
    TRAIN source with negatives next in crc order moves)."""
    sp = {s: hsplit(s) for s in USED}
    moved = []
    for fam in FIX_FAMS:
        srcs = sorted((s for s in USED if tab.get(s, {}).get(fam + ":wires", 0) > 0), key=crc)
        if len(srcs) < 2:
            continue
        for side in ("TRAIN", "SEL7"):
            if not any(sp[s] == side for s in srcs):
                mv = srcs[0]
                sp[mv] = side
                moved.append((fam, mv, side))
    while not any(sp[s] == "SEL7" and tab.get(s, {}).get("UNKNOWN:wires", 0) >= 5 for s in USED):
        cand = sorted((s for s in USED if sp[s] == "TRAIN" and tab.get(s, {}).get("UNKNOWN:wires", 0) >= 5), key=crc)
        if not cand:
            break
        sp[cand[0]] = "SEL7"
        moved.append(("UNKNOWN", cand[0], "SEL7"))
    return sp, moved


SPLIT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "r7_split.json")


def catalogue7(root=R7.ROOT_DEFAULT, names=None):
    path = os.path.join(OUT, "r7cat.pkl")
    if names is None and os.path.exists(path):
        return pickle.load(open(path, "rb"))
    ents = R7.catalogue(root, WORKERS, names=names or USED)
    assert not any(e[0] in COPYLEFT for e in ents)
    if names is None:
        os.makedirs(OUT, exist_ok=True)
        pickle.dump(ents, open(path, "wb"))
    return ents


def make_split(root=R7.ROOT_DEFAULT):
    ents = catalogue7(root)
    _, tab, nf, errs = R7.counts(root, WORKERS, K_TRAIN, ents)
    sp, moved = split(tab)
    json.dump(dict(split=sp, moved=moved, copyleft_left_out=COPYLEFT, cap=CAP, table=tab, files=nf,
                   errors=errs), open(SPLIT_FILE, "w"), indent=1)
    return sp, moved, tab


def load_split():
    return json.load(open(SPLIT_FILE))["split"]


# ----- capture variants -----

def capture7(level0, ticks, nmin, windows, nmax=NMAX, max_to=16, gap="mod", min_gap=6):
    """onchip.capture with the round-7 variants: max_to timeouts before a
    window is abandoned; a timeout with fewer than nmin runs stored either
    stores the run across the gap mod 2^16 ("mod", the chip today),
    restarts the window at the next edge ("restart"), or stores 65,535
    ("sat"). c0 = onchip.capture exactly (tested)."""
    kept = []
    for x in ticks:
        if kept and x - kept[-1] < min_gap:
            kept.pop()
            continue
        kept.append(x)
    out, i = [], 0
    while len(out) < windows and i < len(kept):
        runs, to, j, gone, st = [], 0, i, False, i
        while len(runs) < nmax and j + 1 < len(kept):
            d = kept[j + 1] - kept[j]
            if d >= O.TIMEOUT:
                if len(runs) >= nmin:
                    break
                to += d >> 16
                if to >= max_to:
                    gone = True
                    break
                if gap == "restart":
                    runs, st = [], j + 1
                    j += 1
                    continue
                if gap == "sat":
                    runs.append(0xFFFF)
                    j += 1
                    continue
            runs.append(d & 0xFFFF)
            j += 1
        if gone:
            out.append(None)
        elif len(runs) >= nmin:
            out.append((kept[st], kept[j], [level0 ^ (st & 1) ^ 1, 6] + runs))
        else:
            break
        i = j + 1
    return out


class _Cap:
    def __init__(self, rate, edges):
        self.rate, self.edges = rate, edges


def chip_recs(cap, kind, chans, windows, cv):
    """captures.chip_recordings with capture7 and no edge cut beyond EDGE_LIMIT."""
    rate, out, pair = cap.rate, {}, kind == "pair"
    for ci, c in enumerate(chans):
        if pair and ci == 1:
            continue
        lvl0, samples = cap.edges.get(c, (None, []))
        samples = list(np.asarray(samples)[:EDGE_LIMIT])
        if lvl0 is None or len(samples) < 3:
            out[c], out[("n", c)] = [], 0
            continue
        div = S._autodiv(samples, rate, NMAX)
        ticks = S.to_ticks(samples, rate, div).tolist()
        ws = capture7(lvl0, ticks, cv["nmin"], windows, NMAX, cv["max_to"], cv["gap"])
        out[c] = [w if w is None else w[2] for w in ws]
        out[("n", c)] = len(S.record(lvl0, ticks[:windows * (NMAX + 2) + 64], max_runs=1 << 30) or [0, 0]) - 2
        if pair:
            d = chans[1]
            l1, s1 = cap.edges.get(d, (None, []))
            t1all = S.to_ticks(s1, rate, div).tolist() if l1 is not None else []
            dw = []
            for w in ws:
                if w is None or l1 is None:
                    dw.append(None if w is None else [0, 6])
                    continue
                idx = [k for k, x in enumerate(t1all) if w[0] <= x <= w[1]]
                if len(idx) < 2:
                    dw.append([0, 6])
                    continue
                dw.append(S.record(l1 ^ (idx[0] & 1), [t1all[k] for k in idx], max_runs=1 << 30) or [0, 6])
            out[d] = dw
    return out


def _file_job(args):
    """One file: (reader, root, rel, ents, windows, cv) -> [(ent, recs, rate)]."""
    reader, root, rel, ents, windows, cv = args
    need = sorted({c for e in ents for c in e[4]})
    try:
        if reader == "sigrok":
            rate, ed = S.edges(os.path.join(root, rel), need, max_edges=EDGE_LIMIT)
            if not rate:
                return []
            cap = _Cap(rate, {c: tuple(v) for c, v in ed.items()})
        else:
            cap = C.read(os.path.join(root, rel), max_edges=EDGE_LIMIT, chans=need)
        return [(e, chip_recs(cap, "pair" if e[1] == "pair" else "single", list(e[4]), windows, cv), cap.rate)
                for e in ents]
    except Exception as ex:
        return [("ERROR", rel, repr(ex)[:120])]


def _run_jobs(jobs):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(WORKERS) as ex:
        res = [x for r in ex.map(_file_job, jobs, chunksize=1) for x in r]
    err = [x for x in res if x[0] == "ERROR"]
    if err:
        log(f"  {len(err)} unreadable files (no windows, as earlier rounds): " + "; ".join(f"{a} {b}" for _, a, b in err[:5]))
    return [x for x in res if x[0] != "ERROR"]


# ----- selection sets -----

def sel_rows(dumps, vevor, capname, windows=KMAX):
    """Rows (src, kind, fam, rel, chans, part, rate, recs, negsource) of SEL7:
    SEL5 (sigrok old VAL + RESERVE + SEL5 negative sources), the round-6 SEL6
    slice and the round-7 SEL7 slice, under capture variant capname."""
    path = os.path.join(OUT, f"sel7rows_{capname}_w{windows}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    cv = CAPS[capname]
    rows = []
    # SEL5 (sigrok + vevor roots)
    ents5 = [e for e in R5.catalogue5(dumps, vevor) if e[5] == "SEL5"]
    assert not any(e[7] in ("FRESH", "FRESH4", "OLDTEST") for e in ents5)
    rt = R4.roots(dumps, vevor)
    g = collections.OrderedDict()
    for e in ents5:
        g.setdefault((e[0], e[3]), []).append(e)
    jobs = [("sigrok", rt[src], rel, [x[:6] + (x[6],) for x in es], windows, cv) for (src, rel), es in g.items()]
    for e, recs, rate in _run_jobs(jobs):
        src, kind, fam, rel, chans, sp, nsrc = e
        rows.append(("sel5", kind, fam, f"{src}:{rel}", chans, "SEL5", rate, recs, nsrc))
    # round-6 SEL6 slice
    ents6 = R6R.new_entries(R6.ROOT_DEFAULT, "SEL6", os.path.join(T.CACHE, "round6"))
    jobs = [("cap", R6.ROOT_DEFAULT, rel, es, windows, cv) for rel, es in R6.by_file(ents6).items()]
    for e, recs, rate in _run_jobs(jobs):
        name, kind, fam, rel, chans, h = e
        neg = fam == "NEG"
        rows.append(("sel6", "negative" if neg else kind, "UNKNOWN" if neg else fam, f"r6:{rel}", chans, "SEL6", rate,
                     recs, "r6:" + name if neg else None))
    # round-7 SEL7 slice (permissive sources only)
    sp = load_split()
    ents7 = [e for e in catalogue7() if sp.get(e[0]) == "SEL7"]
    jobs = [("cap", R7.ROOT_DEFAULT, rel, es, windows, cv) for rel, es in R6.by_file(ents7).items()]
    for e, recs, rate in _run_jobs(jobs):
        name, kind, fam, rel, chans, h = e
        neg = fam == "NEG"
        rows.append(("sel7", "negative" if neg else kind, "UNKNOWN" if neg else fam, f"r7:{rel}", chans, "SEL7", rate,
                     recs, "r7:" + name if neg else None))
    os.makedirs(OUT, exist_ok=True)
    pickle.dump(rows, open(path, "wb"))
    return rows


def wires7(rows, k):
    """Scored wires (as round 5: >= 16 runs) with their first k windows; part and source kept."""
    out = []
    for part in ("sel5", "sel6", "sel7"):
        rr = [r for r in rows if r[0] == part]
        src = {r[3]: r[8] for r in rr if r[1] == "negative"}
        ws = R4.wires4([("x",) + r[1:8] for r in rr], k)
        for x in ws:
            x["rel"] = x["rel"].split(":", 1)[1]
            x["source"] = src.get(x["rel"]) if x["kind"] == "negative" else None
            x["part"] = part
        out += ws
    return out


def sets7(dumps, vevor, capname):
    path = os.path.join(OUT, f"sets7_{capname}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    s = wires7(sel_rows(dumps, vevor, capname), KMAX)
    pickle.dump(s, open(path, "wb"))
    return s


def window_counts(wl, k):
    st = collections.Counter()
    for x in wl:
        ws = x["wins"][:k]
        st["wires"] += 1
        st["negative wires" if x["kind"] == "negative" else "scored wires"] += 1
        st["no window"] += not ws
        st["windows"] += len(ws)
        st["128 runs"] += sum(w is not None and w["n"] == NMAX for w in ws)
        st["shorter"] += sum(w is not None and w["n"] < NMAX for w in ws)
        st["abandoned"] += sum(w is None for w in ws)
    return dict(st)


# ----- scoring -----

def vote7(answers, how):
    c = collections.Counter(a for a in answers if a is not None)
    if how == "maj":
        if c:
            best, n = c.most_common(1)[0]
            if n * 2 > len(answers):
                return best
        return None
    # "agree": >= 2 agreeing answers (1 if the wire gave one window), no other class answered
    if len(c) != 1:
        return None
    best, n = c.most_common(1)[0]
    return best if n >= (1 if len(answers) == 1 else 2) else None


def preds7(net, wl, k):
    wk = [dict(x, wins=x["wins"][:k]) for x in wl]
    ps = V.preds(net, wk)
    for p, x in zip(ps, wk):
        p["source"], p["part"] = x.get("source"), x.get("part")
    return ps


def score7(wp, t, ts, how):
    """round5.score5 with the vote rule `how`."""
    units, per, negsrc = [], collections.defaultdict(lambda: [0, 0, 0]), collections.defaultdict(lambda: [0, 0])
    for x in wp:
        ans = [E._window_answer(p, mg, t if n >= NMAX else ts) for p, mg, d, n in x["p"]]
        a = vote7(ans, how)
        dg = sum(d for _, _, d, _ in x["p"]) * 2 > len(x["p"])
        if x["kind"] == "negative":
            negsrc[x["source"]][0] += 1
            negsrc[x["source"]][1] += a is None or (dg and a == "PERIODIC")
            continue
        okk = a is not None and (a == x["fam"] or (dg and a == "PERIODIC"))
        units.append((x["fam"], a, okk))
        per[x["fam"]][0] += 1
        per[x["fam"]][1] += a is not None
        per[x["fam"]][2] += okk
    n = len(units)
    ans = sum(u[1] is not None for u in units)
    ok = sum(u[2] for u in units)
    nn = sum(v[0] for v in negsrc.values())
    return dict(n=n, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0, overall=ok / n if n else 0.0,
                neg=sum(v[1] for v in negsrc.values()) / nn if nn else 0.0, neg_n=nn,
                neg_src={s: (v[0], v[1], v[1] / v[0]) for s, v in sorted(negsrc.items())},
                per={f: tuple(v) for f, v in sorted(per.items())})


def choose7(wp, how):
    """ROUND7.md (= round 5's rule): t, t_short in T_GRID3, both >= 8; the
    largest coverage with AwA >= .95, pooled negatives >= .80 and >= .60 in
    every source of >= 5 wires; else the best AwA + negatives; ties -> larger t."""
    best = None
    for t in E.T_GRID3:
        for ts in E.T_GRID3:
            if t < GATE["t_min"] or ts < GATE["t_min"]:
                continue
            m = score7(wp, t, ts, how)
            ok = R5.ok5(m)
            key = (ok, m["cov"] if ok else m["awa"] + m["neg"], t, ts)
            if best is None or key > best[0]:
                best = (key, t, ts, m)
    return best[1], best[2], best[3]


# ----- TRAIN7-REAL -----

def _src_of_dir():
    m = {}
    for n in R6.SOURCES:
        for d in R6.src_dirs(n):
            m[d] = n
    return m


def _windows_of_rows(rows, src_name, tag):
    """(X, y, rep, neg, source) per chip window, as round6.real_new."""
    out = []
    for r in rows:
        src, kind, fam, rel, chans, sp, rate, recs = r[:8]
        name = src_name(rel)
        lab = "PERIODIC" if kind == "pair" else ("UNKNOWN" if kind == "negative" else fam)
        for c in (chans[:1] if kind == "pair" else chans):
            if recs.get(("n", c), 0) < 16:
                continue
            for w in recs.get(c, []):
                if w is None:
                    continue
                isneg = kind == "negative"
                out.append((O.extract(*O.window_of(w, 1)), D.FAMILIES.index(lab),
                            V.NEG_SHORT_REPEAT if isneg and len(w) - 2 < NMAX else 1, isneg, f"{tag}:{name}", lab))
    return out


def cap_windows(win):
    """At most CAP windows per source: a source over the cap keeps CAP
    windows chosen by a generator seeded with crc32(source), in order."""
    by = collections.defaultdict(list)
    for i, w in enumerate(win):
        by[w[4]].append(i)
    keep = []
    for s, idx in sorted(by.items()):
        if len(idx) > CAP:
            rng = np.random.default_rng(zlib.crc32(s.encode()))
            idx = [idx[j] for j in np.sort(rng.choice(len(idx), CAP, replace=False))]
        keep += idx
    return [win[i] for i in sorted(keep)]


def r7_train_rows(root, out=None):
    out = out or OUT
    path = os.path.join(out, f"chip7_TRAIN_{NMIN}_w{K_TRAIN}.pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    sp = load_split()
    ents = [e for e in R7.catalogue(root, WORKERS, names=[s for s in USED if sp[s] == "TRAIN"])]
    jobs = [("cap", root, rel, es, K_TRAIN, CAPS["c0"]) for rel, es in R6.by_file(ents).items()]
    rows = []
    for e, recs, rate in _run_jobs(jobs):
        name, kind, fam, rel, chans, h = e
        neg = fam == "NEG"
        rows.append(("r7", "negative" if neg else kind, "UNKNOWN" if neg else fam, rel, chans, "TRAIN", rate, recs,
                     name))
    os.makedirs(out, exist_ok=True)
    pickle.dump(rows, open(path, "wb"))
    return rows


def real_path(out=None):
    return os.path.join(out or OUT, f"real7_cap{CAP}_{NMIN}.npz")


def build_real(r5_real, r6_rows, r7_root, out=None):
    """TRAIN7-REAL = round 5's real5_all (unchanged; IRDB uncapped) + the
    round-6 TRAIN sources + the round-7 permissive TRAIN sources, each new
    source capped at CAP chip windows."""
    path = real_path(out)
    if os.path.exists(path):
        return path
    d6 = _src_of_dir()
    w6 = _windows_of_rows(r6_rows, lambda rel: d6[rel.split(os.sep)[0]], "r6")
    w7 = _windows_of_rows(r7_train_rows(r7_root, out), _r7name, "r7")
    before = collections.Counter(w[4] for w in w6 + w7)
    win = cap_windows(w6 + w7)
    z = np.load(r5_real)
    X = np.array([w[0] for w in win], dtype=np.uint8).reshape(-1, 83)
    y = np.array([w[1] for w in win], dtype=np.int64)
    rep = np.array([w[2] for w in win], dtype=np.int64)
    neg = np.array([w[3] for w in win], dtype=bool)
    np.savez_compressed(path, X=np.concatenate([z["X"], X]), y=np.concatenate([z["y"], y]),
                        rep=np.concatenate([z["rep"], rep]), neg=np.concatenate([z["neg"], neg]))
    fam = collections.Counter(f"{w[4]}/{w[5]}" for w in win)
    json.dump(dict(n_round5=int(len(z["y"])), n_new=int(len(y)), cap=CAP,
                   before_cap=dict(sorted(before.items())), after_cap=dict(sorted(collections.Counter(w[4] for w in win).items())),
                   by_source_family=dict(sorted(fam.items())),
                   new_by_family=dict(sorted(collections.Counter(w[5] for w in win).items()))),
              open(path + ".counts.json", "w"), indent=1)
    return path


def _r7name(rel):
    d = rel.split(os.sep)[0]
    for n in R7.SOURCES:
        if d in R7.src_dirs(n):
            return n
    return d


def real_mix(z, real_repeat):
    """round5.real_mix with the positive repeat as a parameter."""
    rep, neg = z["rep"], z["neg"]
    pos = real_repeat * rep[~neg].sum()
    f = R5.NEG_REAL_SHARE * pos / ((1 - R5.NEG_REAL_SHARE) * max(1, rep[neg].sum()))
    r = np.where(neg, np.maximum(1, np.round(f * rep)), real_repeat * rep).astype(np.int64)
    share = float(r[neg].sum() / r.sum())
    return np.repeat(z["X"], r, 0), np.repeat(z["y"], r, 0), share


# ----- training -----

def train_candidate(name, out_dir, data_dir=None):
    c = CANDIDATES[name]
    path = os.path.join(out_dir, name + ".json")
    if os.path.exists(path):
        return path
    os.environ["OMP_NUM_THREADS"] = "1"
    Xg, yg, gcnt = R5.generated5()
    Xr, yr, share = real_mix(np.load(real_path(data_dir)), c["real_repeat"])
    X, y = np.concatenate([Xg, Xr]), np.concatenate([yg, yr])
    cols = R.cols(V.BLOCKS)
    init = [np.array(v) for v in json.load(open(c["init"]))["float"]] if c["init"] else None
    t0 = time.time()
    p = T.train(X[:, cols], y, len(D.FAMILIES), epochs=c["epochs"], lr=(V.LR, V.LR / 3), seed=1, batch=512,
                hidden=(16,), cw_power=V.CW, init=init, log=lambda *a: None)
    gneg = sum(v for k, v in gcnt.items() if k in D.NEG3 + D.NEG5_TRAIN)
    extra = dict(name=name, round=7, hidden=[16], lr=V.LR, cw_power=V.CW, epochs=list(c["epochs"]),
                 warm_start="r6_ft (weights_varlen.json)" if c["init"] else None, irdb="all", cap=CAP,
                 real_repeat=c["real_repeat"], window_runs=[NMIN, O.N_WIN], f31="N >> 2", n_generated=int(len(yg)),
                 generated_neg_share=round(gneg / len(yg), 4), n_real=int(len(yr)), real_neg_share=round(share, 4),
                 n_train=int(len(y)), train_seconds=round(time.time() - t0))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out_dir, exist_ok=True)
    net.save(path)
    log(f"{name}: {net.shape()} {net.weight_bytes()} B, {len(y)} rows ({len(yg)} generated; real {len(yr)}, "
        f"neg share {share:.3f}), {round(time.time() - t0)} s")
    return path


# ----- CI hooks (ci_search.py) -----

def prepare_ci(sigrok, irroot, out, r5_dir):
    """TRAIN7-REAL for the shards: the round-6 TRAIN files (r6_files.json)
    and the round-7 permissive TRAIN files (r7_files.json), SHA-256 checked;
    never a SEL6 / SEL7 or copyleft source."""
    import tempfile
    r6root = os.path.join(tempfile.gettempdir(), "r6_data")
    r7root = os.path.join(tempfile.gettempdir(), "r7_data")
    sp6, sp7 = R6R.load_split(), load_split()
    R6.fetch(r6root, names=[s for s in R6.SOURCES if sp6[s] == "TRAIN"])
    tr7 = [s for s in USED if sp7[s] == "TRAIN"]
    assert not set(tr7) & set(COPYLEFT)
    R7.fetch(r7root, names=tr7)
    os.makedirs(out, exist_ok=True)
    r6rows = R6R.new_cache(r6root, "TRAIN", K_TRAIN, out)
    build_real(R5.real_path("all", r5_dir), r6rows, r7root, out)
    for f in os.listdir(out):
        if f.startswith(("chip6_", "r6cat_", "chip7_")):
            os.remove(os.path.join(out, f))
    log("round 7 TRAIN7-REAL:", open(real_path(out) + ".counts.json").read())


def ci_train(name, data_dir, out, workers=None):
    global WORKERS
    WORKERS = workers or WORKERS
    R5.WORKERS = WORKERS
    t0 = time.time()
    path = train_candidate(name, os.path.join(out, "weights"), os.path.join(data_dir, "r7"))
    net = IntMLP.load(path)
    c = CANDIDATES[name]
    return dict(name=name, config=dict(r7=name, init=os.path.basename(c["init"] or "") or None,
                                       epochs=list(c["epochs"]), real_repeat=c["real_repeat"]), ok=True,
                r7=True, bytes=net.weight_bytes(), macs=net.macs(), shape=net.shape(),
                seconds=round(time.time() - t0), weights=os.path.relpath(path, out))


# ----- evaluation -----

def evaluate_model(net, sets, rule):
    rr = RULES[rule]
    wp = preds7(net, sets[rr["cap"]], rr["k"])
    t, ts, m = choose7(wp, rr["vote"])
    parts = {p: score7([x for x in wp if x["part"] == p], t, ts, rr["vote"]) for p in ("sel5", "sel6", "sel7")}
    return dict(t=t, ts=ts, sel=m, ok=R5.ok5(m), parts=parts)


def evaluate_all(dumps, irroot, vevor, wdir, emit=False):
    sets = {c: sets7(dumps, vevor, c) for c in CAPS}
    for c, wl in sets.items():
        log(f"windows {c}: K5 {window_counts(wl, 5)} | K7 {window_counts(wl, 7)}")
    s5 = R5.sets5(dumps, irroot, vevor, NMIN)                   # old VAL, VAL4, IRDB-VAL (reported)
    sm = R5.sims()
    paths = {"r6_ft": INCUMBENT}
    for n in CANDIDATES:
        paths[n] = os.path.join(wdir, n + ".json")
    nets = {k: IntMLP.load(p) for k, p in paths.items() if os.path.exists(p)}
    for k in paths:
        if k not in nets:
            log(f"missing {paths[k]}")
    f = lambda m: f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"
    resA = {}
    for k, net in nets.items():
        r = evaluate_model(net, sets, "L0")
        r["old"] = V.score(V.preds(net, s5["old"]), r["t"], r["ts"])
        r["val4"] = V.score(V.preds(net, s5["val4"]), r["t"], r["ts"])
        r["ir"] = V.score(V.preds(net, s5["irval"]), r["t"], r["ts"])
        r["sim"] = R5.sim_report(net, sm)
        r["bytes"] = net.weight_bytes()
        resA[k] = r
        m = r["sel"]
        log(f"A {k:10s} t {r['t']:3d} ts {r['ts']:3d} | SEL7 {f(m)} ok {r['ok']} (n {m['n']}+{m['neg_n']}) | "
            + " | ".join(f"{p} {f(r['parts'][p])}" for p in ("sel5", "sel6", "sel7")) + " | neg "
            + ", ".join(f"{s} {v[1]}/{v[0]}" for s, v in m["neg_src"].items())
            + f" | old VAL {f(r['old'])} | VAL4 {f(r['val4'])} | IRDB-VAL {r['ir']['awa']:.3f}/{r['ir']['cov']:.3f}"
            f" | sim {r['sim']['all']:.3f} (trained {r['sim']['trained']:.3f}, held-out {r['sim']['held']:.3f})")
        log("   per family (n, answered, correct): " + ", ".join(f"{a} {v}" for a, v in m["per"].items()))
    inc = resA["r6_ft"]
    cands = [k for k in CANDIDATES if k in resA and resA[k]["bytes"] <= 1536]
    best = max(cands, key=lambda k: (resA[k]["ok"], resA[k]["sel"]["cov"])) if cands else None
    br = resA[best] if best else None
    replace = bool(br and br["ok"] and br["sel"]["cov"] >= inc["sel"]["cov"] + GATE["cov_gain"])
    win = best if replace else "r6_ft"
    log(f"\nPart A: best retrained {best} (SEL7 cov {br['sel']['cov'] if br else 0:.3f}, ok {br and br['ok']}); incumbent r6_ft "
        f"SEL7 cov {inc['sel']['cov']:.3f} (ok {inc['ok']}); winner {win}")
    # Part B: listening rules for the Part-A winner (and the incumbent, reported)
    resB = {}
    for k in dict.fromkeys([win, "r6_ft"]):
        for rule in RULES:
            r = evaluate_model(nets[k], sets, rule)
            resB[(k, rule)] = r
            m = r["sel"]
            log(f"B {k:10s} {rule} {RULES[rule]} t {r['t']:3d} ts {r['ts']:3d} | SEL7 {f(m)} ok {r['ok']} | "
                + " | ".join(f"{p} {f(r['parts'][p])}" for p in ("sel5", "sel6", "sel7")) + " | neg "
                + ", ".join(f"{s} {v[1]}/{v[0]}" for s, v in m["neg_src"].items()))
            log("   per family (n, answered, correct): " + ", ".join(f"{a} {v}" for a, v in m["per"].items()))
    l0 = resB[(win, "L0")]
    okr = [r for r in RULES if r != "L0" and resB[(win, r)]["ok"]]
    brule = max(okr, key=lambda r: (resB[(win, r)]["sel"]["cov"], -list(RULES).index(r))) if okr else None
    rec = bool(brule and resB[(win, brule)]["sel"]["cov"] >= l0["sel"]["cov"] + GATE["cov_gain"])
    log(f"Part B ({win}): best rule {brule} cov {resB[(win, brule)]['sel']['cov'] if brule else None} vs L0 "
        f"{l0['sel']['cov']:.3f}: recommended {rec}")

    def slim(r):
        o = {k: r[k] for k in ("t", "ts", "ok") if k in r}
        for mm in ("sel", "old", "val4", "ir"):
            if mm in r:
                o[mm] = {x: r[mm][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall", "neg_src", "per")
                         if x in r[mm]}
        o["parts"] = r["parts"]
        if "sim" in r:
            o["sim"] = r["sim"]
        return o
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(winner=win, best_retrained=best, replace=replace, rule=brule, rule_recommended=rec,
                   windows={c: dict(k5=window_counts(wl, 5), k7=window_counts(wl, 7)) for c, wl in sets.items()},
                   partA={k: dict(path=paths[k], **slim(r)) for k, r in resA.items()},
                   partB={f"{k}/{rl}": slim(r) for (k, rl), r in resB.items()}),
              open(os.path.join(OUT, "round7.json"), "w"), indent=1, default=str)
    if emit and replace:
        net = nets[win]
        assert net.shape() == [83, 16, 7]
        import shutil
        shutil.copy(INCUMBENT, os.path.join(V.DIR, "weights_r6_ft.json"))
        wr = resA[win]
        net.meta.update(name=win, window_runs=[NMIN, O.N_WIN], threshold=wr["t"], threshold_short=wr["ts"],
                        selected_on="SEL7 under L0 (ROUND7.md)")
        net.save(V.WEIGHTS_VARLEN)
        ram = O.emit(net, wr["t"], wr["ts"], K, extra=dict(model=win, weights="weights_varlen.json",
                                                           previous="r6_ft, t 32 / t_short 8 (ROUND6.md)"))
        O.vectors(ram)
        log("artefacts written")
    elif emit:
        log("incumbent kept: artefacts unchanged (ROUND7.md)")
    return win, replace, brule, rec


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "split":
        sp, moved, tab = make_split()
        log(json.dumps(dict(split=sp, moved=moved), indent=1))
    elif cmd == "counts":
        for c in CAPS:
            wl = sets7(a[0], a[1], c)
            for p in ("sel5", "sel6", "sel7"):
                q = [x for x in wl if x["part"] == p]
                log(f"{c} {p}: K5 {window_counts(q, 5)} | K7 {window_counts(q, 7)}")
    elif cmd == "real":
        p = build_real(R5.real_path("all", os.path.join(T.CACHE, "round5")),
                       pickle.load(open(os.path.join(T.CACHE, "round6", f"chip6_TRAIN_{NMIN}_w{K_TRAIN}.pkl"), "rb")),
                       R7.ROOT_DEFAULT)
        log(open(p + ".counts.json").read())
    elif cmd == "eval":
        wd = a[a.index("--weights") + 1] if "--weights" in a else os.path.join(OUT, "weights")
        evaluate_all(a[0], a[1], a[2], wd, emit="--emit" in a)
