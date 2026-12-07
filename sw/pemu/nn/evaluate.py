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


# ----- round 2: abstention, degenerate recordings, the rule-based fitters -----

def degenerate(words, frac=0.9):
    """Strictly periodic timing (ROUND2.md): >= 90% of runs j >= 2 equal the
    run two before them within 2/8 octave. Such a recording cannot show its
    family; PERIODIC also counts as right for it."""
    r = words[2:]
    if len(r) < F.MIN_RUNS:
        return False
    same = sum(abs(F.lg8(r[j]) - F.lg8(r[j - 2])) <= 2 for j in range(2, len(r)))
    return same >= frac * (len(r) - 2)


RULE_FAMILY = {"UART": "NRZ", "DMX512": "NRZ", "S.BUS": "NRZ", "LIN": "NRZ",
               "NEC IR": "PULSE", "SENT": "PULSE", "IrDA SIR": "PULSE",
               "DShot": "PWMBIT", "WS2812": "PWMBIT", "1-Wire": "ONEWIRE",
               "PWM": "PERIODIC", "Servo PWM": "PERIODIC",
               "Manchester": "MANCH", "Manchester (Ethernet-style framing)": "MANCH",
               "I2C": "BUS", "SPI": "BUS", "PS/2": "BUS", "Wiegand": "BUS"}

RULE_RUNS = 127          # the fitters were built for v4's 127-edge window


def rule_family(words, words_b=None):
    """autodetect's rule-based answer as a family (None = unknown), on the
    first RULE_RUNS runs (two wires: 63 each, as v4)."""
    from .. import autodetect as ad
    try:
        if words_b is None:
            det = ad.classify(ad.Recording.from_words(words[:RULE_RUNS + 2]))
        else:
            n = 63 + 2
            ra = ad.Recording.from_words(words[:n])
            rb = ad.Recording.from_words(words_b[:n]) if len(words_b) > 2 else \
                ad.Recording(0, [], 0)
            det = ad.classify2(ra, rb)
    except Exception:
        return None
    p = det.protocol
    if p.startswith("PRBS"):
        return "NRZ"
    return RULE_FAMILY.get(p)


def _rule_job(item):
    key, wa, wb = item
    return key, rule_family(wa, wb)


def rules_cache(cache, workers=4, cache_dir=None, tag="auto"):
    """{(relpath, channels, window): family or None} for every recording of
    real_cache() (single wires and pairs)."""
    import pickle
    from concurrent.futures import ProcessPoolExecutor
    from .train import CACHE
    path = os.path.join(cache_dir or CACHE, f"rules_{tag}_{S.PER_DIR}_{S.WINDOWS}.pkl")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    items = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "pair":
            ca, da = recs[chans[0]], recs[chans[1]]
            for k in range(len(ca)):
                d = da[k] if k < len(da) else [0, 6]
                items.append(((rel, chans, k), ca[k], d))
                items.append(((rel, chans[:1], k), ca[k], None))
        else:
            for c in chans:
                for k, w in enumerate(recs[c]):
                    items.append(((rel, (c,), k), w, None))
    with ProcessPoolExecutor(workers) as ex:
        out = dict(ex.map(_rule_job, items, chunksize=4))
    with open(path, "wb") as f:
        pickle.dump(out, f)
    return out


def rows2(net, cache, rules=None):
    """Round-2 rows: dict(kind, fam, rel, pred, margin, degen, rule) per
    scored or negative recording (net=None: rules only)."""
    out = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "other":
            continue
        if kind == "pair":
            ca, da = recs[chans[0]], recs[chans[1]]
            for k in range(len(ca)):
                c = ca[k]
                d = da[k] if k < len(da) else [0, 6]
                if len(c) - 2 < F.MIN_RUNS:
                    continue
                if net:
                    got, _, mg = classify_pair(net, c, d)
                    ck, cm = net.infer(net.features(c))
                    cp = net.classes[ck]
                else:
                    got = mg = cp = cm = None
                out.append(dict(kind="pair", fam="BUS", rel=rel, pred=got, margin=mg, degen=False,
                                rule=rules.get((rel, chans, k)) if rules else None))
                out.append(dict(kind="clock", fam="PERIODIC", rel=rel, pred=cp, margin=cm,
                                degen=False, rule=rules.get((rel, chans[:1], k)) if rules else None))
            continue
        for c in chans:
            for k, w in enumerate(recs[c]):
                if len(w) - 2 < F.MIN_RUNS:
                    continue
                if net:
                    p, mg = net.infer(net.features(w))
                    p = net.classes[p]
                else:
                    p = mg = None
                out.append(dict(kind=kind, fam=fam, rel=rel, pred=p, margin=mg, degen=degenerate(w),
                                rule=rules.get((rel, (c,), k)) if rules else None))
    return out


def decide(r, t, tc=None, hybrid=False, rules_only=False):
    """The answer for a row (None = abstain)."""
    if rules_only:
        return r["rule"]
    p, mg = r["pred"], r["margin"]
    if p is None or p == "UNKNOWN":
        return None
    if hybrid and r["rule"] is not None:
        if r["rule"] != p:
            return None
        return p if mg >= (t if tc is None else tc) else None
    return p if mg >= t else None


def score(rows, t=0, tc=None, hybrid=False, rules_only=False):
    """AwA, coverage, overall, negatives rejected, per-family and confusion
    (ROUND2.md metrics)."""
    sc = [r for r in rows if r["kind"] in ("single", "clock", "pair")]
    neg = [r for r in rows if r["kind"] == "negative"]
    ans = ok = 0
    per = collections.defaultdict(lambda: [0, 0, 0])      # n, answered, correct
    conf = collections.Counter()
    for r in sc:
        a = decide(r, t, tc, hybrid, rules_only)
        good = a is not None and (a == r["fam"] or (r["degen"] and a == "PERIODIC"))
        per[r["fam"]][0] += 1
        if a is not None:
            ans += 1
            ok += good
            per[r["fam"]][1] += 1
            per[r["fam"]][2] += good
        conf[(r["fam"], a or "abstain")] += 1
    rej = sum(decide(r, t, tc, hybrid, rules_only) is None for r in neg)
    n = len(sc)
    return dict(n=n, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0,
                overall=ok / n if n else 0.0, neg=rej / len(neg) if neg else 0.0, neg_n=len(neg),
                per={f: tuple(v) for f, v in per.items()}, conf=conf,
                degen=collections.Counter(r["fam"] for r in sc if r["degen"]))


T_GRID = [0, 8, 16, 24, 32, 48, 64, 96, 128]


def choose(rows, hybrid=False, target=0.95, neg_min=None):
    """(t, tc) with the largest coverage at AwA >= target (and, if neg_min,
    negatives rejected >= neg_min); else the best AwA (+ rejection)."""
    best = None
    for t in T_GRID:
        for tc in (T_GRID if hybrid else [None]):
            if hybrid and tc > t:
                continue
            m = score(rows, t, tc, hybrid)
            ok = m["awa"] >= target and (neg_min is None or m["neg"] >= neg_min)
            key = (ok, m["cov"] if ok else m["awa"] + (m["neg"] if neg_min else 0), -t)
            if best is None or key > best[0]:
                best = (key, t, tc, m)
    return best[1], best[2], best[3]


# ----- round 3: wires, multi-snapshot voting -----

def wires(cache, k=5):
    """[dict(kind, fam, rel, wins, data)] one per wire (pairs: per clock
    wire, with the data wire's windows in `data`), up to k windows each."""
    out = []
    for kind, fam, rel, chans, rate, recs in cache:
        if kind == "other":
            continue
        if kind == "pair":
            c = [w for w in recs[chans[0]][:k] if len(w) - 2 >= F.MIN_RUNS]
            if c:
                d = recs[chans[1]][:k]
                out.append(dict(kind="pair", fam="BUS", rel=rel, wins=c,
                                data=[d[i] if i < len(d) else [0, 6] for i in range(len(c))]))
                out.append(dict(kind="clock", fam="PERIODIC", rel=rel, wins=c, data=None))
            continue
        for ch in chans:
            ws = [w for w in recs[ch][:k] if len(w) - 2 >= F.MIN_RUNS]
            if ws:
                out.append(dict(kind=kind, fam=fam, rel=rel, wins=ws, data=None))
    return out


def wire_preds(net, wl):
    """Per wire: [(pred, margin, degenerate)] per window."""
    out = []
    for wr in wl:
        ps = []
        for i, w in enumerate(wr["wins"]):
            if wr["kind"] == "pair":
                got, _, mg = classify_pair(net, w, wr["data"][i])
                ps.append((got, mg, False))
            else:
                c, mg = net.infer(net.features(w))
                ps.append((net.classes[c], mg, degenerate(w)))
        out.append(dict(kind=wr["kind"], fam=wr["fam"], rel=wr["rel"], p=ps))
    return out


def _window_answer(p, mg, t):
    return p if p not in (None, "UNKNOWN") and mg >= t else None


def vote(ps, t):
    """The declared multi-snapshot rule: the class with votes > K/2."""
    a = [_window_answer(p, mg, t) for p, mg, _ in ps]
    c = collections.Counter(x for x in a if x is not None)
    if c:
        best, n = c.most_common(1)[0]
        if n > len(a) / 2:
            return best
    return None


def score_wires(wp, t, single=False):
    """AwA, coverage, overall, negatives rejected over wires (voted) or over
    windows (single=True)."""
    units = []
    for w in wp:
        if single:
            units += [(w["kind"], w["fam"], _window_answer(p, mg, t), d) for p, mg, d in w["p"]]
        else:
            dg = sum(d for _, _, d in w["p"]) * 2 > len(w["p"])
            units.append((w["kind"], w["fam"], vote(w["p"], t), dg))
    sc = [u for u in units if u[0] in ("single", "clock", "pair", "ir")]
    neg = [u for u in units if u[0] == "negative"]
    ans = sum(u[2] is not None for u in sc)
    ok = sum(u[2] is not None and (u[2] == u[1] or (u[3] and u[2] == "PERIODIC")) for u in sc)
    per = collections.defaultdict(lambda: [0, 0, 0])
    conf = collections.Counter()
    for u in sc:
        per[u[1]][0] += 1
        per[u[1]][1] += u[2] is not None
        per[u[1]][2] += u[2] is not None and (u[2] == u[1] or (u[3] and u[2] == "PERIODIC"))
        conf[(u[1], u[2] or "abstain")] += 1
    n = len(sc)
    return dict(n=n, awa=ok / ans if ans else 0.0, cov=ans / n if n else 0.0,
                overall=ok / n if n else 0.0, neg=sum(u[2] is None for u in neg) / len(neg) if neg else 0.0,
                neg_n=len(neg), per={f: tuple(v) for f, v in per.items()}, conf=conf)


T_GRID3 = [0, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128]


def choose3(wp, target=0.95, neg_min=0.80, single=False):
    """ROUND3.md: the largest coverage with AwA >= target and negatives >=
    neg_min; else the best AwA + negatives."""
    best = None
    for t in T_GRID3:
        m = score_wires(wp, t, single)
        ok = m["awa"] >= target and m["neg"] >= neg_min
        key = (ok, m["cov"] if ok else m["awa"] + m["neg"], -t)
        if best is None or key > best[0]:
            best = (key, t, m)
    return best[1], best[2]
