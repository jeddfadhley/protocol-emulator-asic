"""Round 8 of the on-chip recogniser (ROUND8.md): knowledge distillation from
large GPU-trained teachers into the chip's fixed 83-16-7 student.

    cd sw
    # on the home PC's GPU (pemu-builds nn-gpu.yaml runs this in a PyTorch CUDA container):
    python -m pemu.nn.round8 gpu SIGROK IRDB OUT [--smoke]
    # locally: selection on SEL7 under the vote rules L0 and L1
    python3 -s -E -m pemu.nn.round8 eval DUMPS IRDB VEVOR --weights DIR --teachers DIR [--emit]

Teachers: TA (a wide MLP on the 83 chip features) and TB (a 1-D CNN on the
window's raw runs + the 83 features), each 4 networks cross-fitted over
row blocks, so every training row's soft target comes from a network that
never saw it. Students: 83-16-7 QAT (train.forward / train.export, as
rounds 5-7) with loss alpha T^2 KL + (1 - alpha) CE. Students are scored
only through the integer path (IntMLP.infer_np on onchip.extract features)
and checked window by window against onchip.infer on the packed RAM image.
FRESH-TEST, FRESH-IR and FRESH4 are never loaded.
"""

import collections
import json
import math
import os
import pickle
import random
import sys
import time

import numpy as np

from . import data as D
from . import features as F
from . import onchip as O
from . import round4 as R4
from . import round5 as R5
from . import round7 as R7R
from . import train as T
from . import train3 as R
from . import varlen as V
from . import win128 as W
from .model import IntMLP

if os.environ.get("R3_FINAL") or os.environ.get("R2_FINAL") or os.environ.get("R4_FINAL"):
    sys.exit("round8 is a TRAIN / SEL7 study: unset R2_FINAL / R3_FINAL / R4_FINAL")

OUT = os.path.join(T.CACHE, "round8")
INCUMBENT = V.WEIGHTS_VARLEN                       # r6_ft, t 32 / t_short 8
NMAX = O.N_WIN
TEMP, ALPHA = 4.0, 0.7
FOLDS, BLOCK = 4, 512
TEACHER = dict(epochs=10, lr=1e-3, wd=1e-4, batch=2048, dropout=0.1, seed=1)
CANDIDATES = {
    "d8_a": dict(teacher="A", init=INCUMBENT, epochs=(10, 20)),
    "d8_b": dict(teacher="B", init=INCUMBENT, epochs=(10, 20)),
    "d8_b_fresh": dict(teacher="B", init=None, epochs=V.EPOCHS),
}
RULES8 = ("L0", "L1")
WORKERS = int(os.environ.get("R8_WORKERS", "4"))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ----- raw runs behind every feature vector -----

RAW = {}


def fkey(f):
    return np.asarray(f, dtype=np.int64).astype(np.uint8).tobytes()


def patch_raw():
    """Record (L, runs) for every feature vector computed in this process
    (onchip.extract and features.extract). A vector seen twice keeps the
    first window's runs."""
    if getattr(O.extract, "_r8", False):
        return
    oe, fe = O.extract, F.extract

    def oex(L, r):
        f = oe(L, r)
        RAW.setdefault(fkey(f), (int(L) & 1, [int(x) & 0xFFFF for x in r[:NMAX]]))
        return f

    def fex(words, *a, **k):
        f = fe(words, *a, **k)
        if words is not None and len(words) >= 2:
            RAW.setdefault(fkey(f), (int(words[0]) & 1, [int(x) & 0xFFFF for x in words[2:2 + NMAX]]))
        return f
    oex._r8 = fex._r8 = True
    O.extract, F.extract = oex, fex


def pack_raw(items):
    """[(L, runs)] -> (L uint8 [n], n uint8 [n], runs uint16 [n, 128])."""
    n = len(items)
    Ls = np.zeros(n, np.uint8)
    ns = np.zeros(n, np.uint8)
    rr = np.zeros((n, NMAX), np.uint16)
    for i, (L, r) in enumerate(items):
        Ls[i], ns[i] = L, len(r)
        rr[i, :len(r)] = r
    return Ls, ns, rr


def raw_of(X):
    """Raw runs of feature rows X (uint8 [n, 83]) from RAW; all must be known."""
    miss = 0
    items = []
    for x in X:
        v = RAW.get(x.astype(np.uint8).tobytes())
        if v is None:
            miss += 1
            v = (0, [])
        items.append(v)
    return pack_raw(items), miss


# ----- generated windows with their raw runs (mirrors round5.generated5) -----

def _gen_job_raw(args):
    """round4._gen_job, also returning each window's (L, runs)."""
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
            runs = w[2:2 + n]
            out.append((O.extract(w[0] & 1, runs), w[0] & 1, list(runs)))
    return src, out


def gen_sources_raw(srcs, aug, seed0, n_base, short):
    jobs = []
    for s in srcs:
        idx = list(D.SOURCES).index(s)
        seeds = [seed0 + 1000 * idx + i for i in range(n_base)]
        for k in range(0, n_base, 50):
            jobs.append((s, seeds[k:k + 50], R5.NMIN, O.N_WIN, V.N_AUG, 0, aug))
            if s in short:
                jobs.append((s, seeds[k:k + 50], R5.NMIN, O.N_WIN - 1, V.NEG_SHORT_AUG, 5, aug))
    from concurrent.futures import ProcessPoolExecutor
    by = collections.defaultdict(list)
    with ProcessPoolExecutor(WORKERS) as ex:
        for s, rows in ex.map(_gen_job_raw, jobs):
            by[s] += rows
    res = {}
    for s, v in by.items():
        X = np.array([r[0] for r in v], dtype=np.uint8).reshape(-1, 83)
        res[s] = (X,) + pack_raw([(r[1], r[2]) for r in v])
    return res


def _take(parts, s, idx=None):
    a = [np.concatenate([p[s][k] for p in parts if s in p]) for k in range(4)]
    return a if idx is None else [x[idx] for x in a]


def generated5_raw(path):
    """(X, y, L, n, runs) exactly as round5.generated5 orders its rows."""
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"], z["L"], z["n"], z["runs"]
    srcs = list(dict.fromkeys(R.sources(True)))
    parts = [gen_sources_raw(srcs, *R4.GENS[g], V.N_BASE, D.NEG3) for g in ("g3", "g4")]
    p5 = gen_sources_raw(D.NEG5_TRAIN + D.PER5, 4, R5.R5_SEED, 2 * V.N_BASE, D.NEG5_TRAIN)
    negs = D.NEG3 + D.NEG5_TRAIN
    cols, ys, n_pos = [], [], 0
    for s in srcs + D.PER5:
        if s in negs:
            continue
        a = _take(parts, s) if s not in D.PER5 else list(p5[s])
        cols.append(a)
        ys.append(np.full(len(a[0]), D.FAMILIES.index(D.SOURCES[s][1])))
        n_pos += len(a[0])
    per = int(round(R5.NEG_GEN_SHARE / (1 - R5.NEG_GEN_SHARE) * n_pos / len(negs)))
    rng = np.random.default_rng(R5.R5_SEED)
    for s in negs:
        pool = _take(parts, s) if s in D.NEG3 else list(p5[s])
        idx = np.sort(rng.choice(len(pool[0]), min(per, len(pool[0])), replace=False))
        cols.append([x[idx] for x in pool])
        ys.append(np.full(len(idx), D.FAMILIES.index("UNKNOWN")))
    X, L, n, runs = (np.concatenate([c[k] for c in cols]) for k in range(4))
    y = np.concatenate(ys).astype(np.int64)
    np.savez(path, X=X, y=y, L=L, n=n, runs=runs)
    return X, y, L, n, runs


# ----- the training set (round 7's r7_ft rows) -----

def prepare(sigrok, irroot, cache):
    """TRAIN7-REAL (round 7's TRAIN sources only) with each real row's raw
    runs, and the generated rows with theirs; checked equal to round 7's."""
    os.makedirs(cache, exist_ok=True)
    r5d, r7d = os.path.join(cache, "r5"), os.path.join(cache, "r7")
    rawp = os.path.join(cache, "real7_raw.npz")
    t0 = time.time()
    if not os.path.exists(rawp):
        import shutil
        from . import round6 as R6R
        for dd in (r5d, r7d):                  # rebuilt with RAW recording
            shutil.rmtree(dd, ignore_errors=True)
        patch_raw()
        R5.WORKERS = R7R.WORKERS = R6R.WORKERS = WORKERS
        R5.prepare_ci(sigrok, irroot, r5d)
        R7R.prepare_ci(sigrok, irroot, r7d, r5d)
        z = np.load(R7R.real_path(r7d))
        (L, n, runs), miss = raw_of(z["X"])
        assert miss == 0, f"{miss} real rows without raw runs"
        np.savez(rawp, L=L, n=n, runs=runs)
    z, zr = np.load(R7R.real_path(r7d)), np.load(rawp)
    tp = time.time() - t0
    t1 = time.time()
    Xg, yg, Lg, ng, rg = generated5_raw(os.path.join(cache, "gen5_raw.npz"))
    Xc, yc, _ = R5.generated5(os.path.join(cache, "gen5"))
    assert np.array_equal(Xg, Xc) and np.array_equal(yg, yc), "raw generator differs from round5.generated5"
    log(f"prepare: real {len(z['y'])} rows ({tp:.0f} s), generated {len(yg)} rows ({time.time() - t1:.0f} s); "
        "generated identical to round5.generated5")
    return dict(Xg=Xg, yg=yg, Lg=Lg, ng=ng, rg=rg, zr=z, rr=zr)


def real_repeats(z, real_repeat=20):
    """round7.real_mix's repeat per real row."""
    rep, neg = z["rep"], z["neg"]
    pos = real_repeat * rep[~neg].sum()
    f = R5.NEG_REAL_SHARE * pos / ((1 - R5.NEG_REAL_SHARE) * max(1, rep[neg].sum()))
    return np.where(neg, np.maximum(1, np.round(f * rep)), real_repeat * rep).astype(np.int64)


def rows(d):
    """Unique rows (generated then real), their repeats and folds."""
    z, zr = d["zr"], d["rr"]
    X = np.concatenate([d["Xg"], z["X"]])
    y = np.concatenate([d["yg"], z["y"]])
    L = np.concatenate([d["Lg"], zr["L"]])
    n = np.concatenate([d["ng"], zr["n"]])
    runs = np.concatenate([d["rg"], zr["runs"]])
    rep = np.concatenate([np.ones(len(d["yg"]), np.int64), real_repeats(z)])
    real = np.concatenate([np.zeros(len(d["yg"]), bool), np.ones(len(z["y"]), bool)])
    fold = (np.arange(len(y)) // BLOCK) % FOLDS
    # the student's matrix as round 7 builds it: generated, then real rows repeated
    Xs, ys = R7R.real_mix(z, 20)[:2]
    assert np.array_equal(np.repeat(X, rep, 0)[len(d["yg"]):], Xs) and np.array_equal(np.repeat(y, rep)[len(d["yg"]):], ys)
    return dict(X=X, y=y, L=L, n=n, runs=runs, rep=rep, real=real, fold=fold)


# ----- teachers (numpy forward, used locally; torch training below) -----

def seq_channels(L, n, runs):
    """[B, 4, 128] float32: log2(run + 1) / 16, (that - window median) / 4,
    line level, valid flag."""
    lg = np.log2(runs.astype(np.float32) + 1)
    valid = np.arange(NMAX)[None, :] < n[:, None]
    med = np.array([np.sort(lg[i, :k])[(k - 1) // 2] if k else 0.0 for i, k in enumerate(n)], np.float32)  # lower median, as torch
    lvl = (L[:, None].astype(np.int64) ^ (np.arange(NMAX)[None, :] & 1)).astype(np.float32)
    v = valid.astype(np.float32)
    return np.stack([lg / 16 * v, (lg - med[:, None]) / 4 * v, lvl * v, v], 1)


def _conv_np(x, w, b, dil):
    """'same' 1-D convolution, x [B, C, N], w [O, C, K]."""
    K = w.shape[2]
    pad = dil * (K // 2)
    xp = np.pad(x, ((0, 0), (0, 0), (pad, pad)))
    out = np.zeros((x.shape[0], w.shape[0], x.shape[2]), np.float32)
    for k in range(K):
        out += np.einsum("oc,bcn->bon", w[:, :, k], xp[:, :, k * dil:k * dil + x.shape[2]])
    return out + b[None, :, None]


DILS = (1, 2, 4, 8)


def teacher_logits_np(p, kind, X, L=None, n=None, runs=None):
    """Mean logits of the fold networks (p: dict of numpy arrays)."""
    xf = (X.astype(np.float32) - p["mu"]) / p["sd"]
    if kind == "B":
        s = seq_channels(L, n, runs)
        mask = s[:, 3:4]
        cnt = np.maximum(1.0, mask.sum(2))
    zs = []
    for f in range(int(p["folds"])):
        g = lambda k: p[f"f{f}.{k}"]
        if kind == "A":
            h = xf
            for i in range(3):
                h = np.maximum(0, h @ g(f"l{i}.weight").T + g(f"l{i}.bias"))
            zs.append(h @ g("l3.weight").T + g("l3.bias"))
        else:
            h = s
            for i, d in enumerate(DILS):
                h = np.maximum(0, _conv_np(h, g(f"c{i}.weight"), g(f"c{i}.bias"), d)) * mask
            h = np.concatenate([h.sum(2) / cnt, h.max(2), xf], 1)
            for i in range(2):
                h = np.maximum(0, h @ g(f"l{i}.weight").T + g(f"l{i}.bias"))
            zs.append(h @ g("l2.weight").T + g("l2.bias"))
    return np.mean(zs, 0)


class TeacherNet:
    """A teacher used where the evaluation code expects an IntMLP: class and
    margin (1/8 logit units, as the student's) per feature row. TB finds each
    row's raw runs in RAW."""

    def __init__(self, path, kind):
        z = np.load(path)
        self.p = {k: z[k] for k in z.files}
        self.kind = kind
        self.classes = list(D.FAMILIES)

    def logits(self, X):
        X = np.asarray(X, dtype=np.int64)
        if self.kind == "A":
            return teacher_logits_np(self.p, "A", X)
        (L, n, runs), miss = raw_of(X)
        assert miss == 0, f"{miss} rows without raw runs"
        return np.concatenate([teacher_logits_np(self.p, "B", X[i:i + 512], L[i:i + 512], n[i:i + 512],
                                                 runs[i:i + 512]) for i in range(0, len(X), 512)])

    def infer_np(self, X):
        Z = self.logits(X)
        r = np.arange(len(Z))
        top1 = np.argmax(Z, 1)
        Zs = Z.copy()
        Zs[r, top1] = -np.inf
        return top1, np.minimum(255, np.floor(8 * (Z[r, top1] - Zs.max(1)))).astype(np.int64)


# ----- teachers: torch training on the GPU -----

def _torch_nets(kind, dropout):
    import torch.nn as nn

    class TA(nn.Module):
        def __init__(self):
            super().__init__()
            self.l0, self.l1, self.l2, self.l3 = nn.Linear(83, 512), nn.Linear(512, 512), nn.Linear(512, 256), \
                nn.Linear(256, 7)
            self.dp = nn.Dropout(dropout)

        def forward(self, xf, s=None):
            h = xf
            for l in (self.l0, self.l1, self.l2):
                h = self.dp(l(h).relu())
            return self.l3(h)

    class TB(nn.Module):
        def __init__(self):
            super().__init__()
            self.c0 = nn.Conv1d(4, 64, 5, padding=2, dilation=1)
            self.c1 = nn.Conv1d(64, 64, 5, padding=4, dilation=2)
            self.c2 = nn.Conv1d(64, 64, 5, padding=8, dilation=4)
            self.c3 = nn.Conv1d(64, 64, 5, padding=16, dilation=8)
            self.l0, self.l1, self.l2 = nn.Linear(128 + 83, 256), nn.Linear(256, 256), nn.Linear(256, 7)
            self.dp = nn.Dropout(dropout)

        def forward(self, xf, s):
            mask = s[:, 3:4]
            h = s
            for c in (self.c0, self.c1, self.c2, self.c3):
                h = c(h).relu() * mask
            cnt = mask.sum(2).clamp(min=1)
            import torch
            h = torch.cat([h.sum(2) / cnt, h.amax(2), xf], 1)
            h = self.dp(self.l0(h).relu())
            h = self.dp(self.l1(h).relu())
            return self.l2(h)
    return TA() if kind == "A" else TB()


def _seq_torch(L, n, lg):
    """seq_channels on the GPU (lg = log2(run + 1), float [B, 128])."""
    import torch
    ar = torch.arange(NMAX, device=lg.device)
    valid = (ar[None, :] < n[:, None]).float()
    big = torch.where(valid > 0, lg, torch.full_like(lg, float("nan")))
    med = torch.nanmedian(big, 1).values.nan_to_num(0.0)
    lvl = ((L[:, None] ^ (ar[None, :] & 1)).float())
    return torch.stack([lg / 16 * valid, (lg - med[:, None]) / 4 * valid, lvl * valid, valid], 1)


def train_teachers(rw, kind, out, smoke=False):
    """FOLDS networks of teacher `kind`; returns out-of-fold logits per unique
    row and saves the networks (numpy) to out/teacher_{kind}.npz."""
    import torch
    import torch.nn.functional as Fn
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    c = TEACHER
    torch.manual_seed(c["seed"])
    X = rw["X"].astype(np.float32)
    mu, sd = X.mean(0), X.std(0) + 1.0
    Xt = torch.tensor((X - mu) / sd, device=dev)
    yt = torch.tensor(rw["y"], device=dev)
    if kind == "B":
        lg = torch.tensor(np.log2(rw["runs"].astype(np.float32) + 1), device=dev)
        Lt = torch.tensor(rw["L"].astype(np.int64), device=dev)
        nt = torch.tensor(rw["n"].astype(np.int64), device=dev)
    yrep = np.repeat(rw["y"], rw["rep"])
    cnt = np.bincount(yrep, minlength=7).astype(np.float64)
    cw = torch.tensor(np.where(cnt > 0, cnt.sum() / np.maximum(cnt, 1) / 7, 0.0), dtype=torch.float32, device=dev)

    def batch_in(idx):
        s = _seq_torch(Lt[idx], nt[idx], lg[idx]) if kind == "B" else None
        return Xt[idx], s

    oof = np.zeros((len(rw["y"]), 7), np.float32)
    saved = dict(mu=mu, sd=sd, folds=np.array(FOLDS))
    stats = []
    epochs = 1 if smoke else c["epochs"]
    for f in range(FOLDS):
        t0 = time.time()
        net = _torch_nets(kind, c["dropout"]).to(dev)
        opt = torch.optim.AdamW(net.parameters(), lr=c["lr"], weight_decay=c["wd"])
        tr = np.nonzero(rw["fold"] != f)[0]
        tr_rep = np.repeat(tr, rw["rep"][tr])
        steps = epochs * math.ceil(len(tr_rep) / c["batch"])
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, c["lr"], total_steps=steps, pct_start=0.05)
        scaler = torch.amp.GradScaler(enabled=dev.type == "cuda")
        rng = np.random.default_rng(c["seed"] + f)
        for ep in range(epochs):
            net.train()
            perm = torch.tensor(rng.permutation(tr_rep), device=dev)
            tot, nb = 0.0, 0
            for i in range(0, len(perm), c["batch"]):
                idx = perm[i:i + c["batch"]]
                xf, s = batch_in(idx)
                with torch.autocast(dev.type, enabled=dev.type == "cuda"):
                    z = net(xf, s)
                loss = Fn.cross_entropy(z.float(), yt[idx], weight=cw)
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
                sched.step()
                tot += float(loss)
                nb += 1
            log(f"teacher {kind} fold {f} epoch {ep + 1}/{epochs}: loss {tot / max(1, nb):.4f} ({time.time() - t0:.0f} s)")
        net.eval()
        te = np.nonzero(rw["fold"] == f)[0]
        with torch.no_grad():
            for i in range(0, len(te), 8192):
                idx = torch.tensor(te[i:i + 8192], device=dev)
                xf, s = batch_in(idx)
                oof[te[i:i + 8192]] = net(xf, s).float().cpu().numpy()
        acc = (oof[te].argmax(1) == rw["y"][te])
        racc = acc[rw["real"][te]]
        stats.append(dict(fold=f, seconds=round(time.time() - t0), oof_acc=float(acc.mean()),
                          oof_acc_real=float(racc.mean()) if len(racc) else None, train_rows=int(len(tr_rep))))
        log(f"teacher {kind} fold {f}: out-of-fold accuracy {acc.mean():.4f} (real {stats[-1]['oof_acc_real']}), "
            f"{time.time() - t0:.0f} s")
        for k, v in net.state_dict().items():
            saved[f"f{f}.{k}"] = v.float().cpu().numpy()
    np.savez(os.path.join(out, f"teacher_{kind}.npz"), **saved)
    # numpy forward = torch forward (the local evaluation uses the numpy one)
    sub = np.arange(0, len(rw["y"]), max(1, len(rw["y"]) // 2000))[:2000]
    zn = teacher_logits_np(saved, kind, rw["X"][sub], rw["L"][sub], rw["n"][sub], rw["runs"][sub])
    nets = []
    for f in range(FOLDS):
        net = _torch_nets(kind, 0.0).to(dev)
        net.load_state_dict({k.split(".", 1)[1]: torch.tensor(v) for k, v in saved.items() if k.startswith(f"f{f}.")})
        net.eval()
        nets.append(net)
    with torch.no_grad():
        xf, s = batch_in(torch.tensor(sub, device=dev))
        zt = np.mean([n_(xf, s).float().cpu().numpy() for n_ in nets], 0)
    diff = float(np.abs(zn - zt).max())
    log(f"teacher {kind}: numpy vs torch max |logit diff| {diff:.2e}")
    assert diff < 1e-2, diff
    return oof, dict(folds=stats, numpy_torch_maxdiff=diff, epochs=epochs)


# ----- the student: round 7's QAT training with a distillation loss -----

def _softmax(Z):
    Z = Z - Z.max(1, keepdims=True)
    P = np.exp(Z)
    return P / P.sum(1, keepdims=True)


def backward_kd(Z, cache, y, cw, Q, temp, alpha):
    """train.backward with loss (1 - alpha) CE + alpha T^2 KL(Q || softmax(Z / T))."""
    n = len(y)
    w = cw[y]
    ws = w / w.sum()
    P = _softmax(Z)
    PT = _softmax(Z / temp)
    ce = -np.sum(ws * np.log(P[np.arange(n), y] + 1e-12))
    kl = np.sum(ws * np.sum(Q * (np.log(Q + 1e-12) - np.log(PT + 1e-12)), 1))
    loss = (1 - alpha) * ce + alpha * temp ** 2 * kl
    Gh = P.copy()
    Gh[np.arange(n), y] -= 1
    G = ((1 - alpha) * Gh + alpha * temp * (PT - Q)) * ws[:, None]
    grads = []
    for i in range(len(cache) - 1, -1, -1):
        H, Weff = cache[i][0], cache[i][1]
        grads = [G.T @ H, G.sum(0)] + grads
        if i > 0:
            G = (G @ Weff) * cache[i - 1][2]
    return loss, grads


def train_kd(X, y, Q, n_classes, epochs, lr, seed=1, batch=512, hidden=(16,), l2=1e-4, cw_power=1.0, init=None,
             temp=TEMP, alpha=ALPHA, log=print):
    """train.train with backward_kd (identical otherwise)."""
    rng = np.random.default_rng(seed)
    Xf = X.astype(np.float32)
    sizes = [X.shape[1]] + list(hidden) + [n_classes]
    params = []
    for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
        last = i == len(sizes) - 2
        params += [rng.normal(0, 1 / math.sqrt(a * (64 if i else 128)), (b, a)),
                   np.zeros(b) if last else np.full(b, 8.0)]
    if init is not None:
        params = [p.copy() for p in init]
    counts = np.bincount(y, minlength=n_classes).astype(np.float64)
    cw = np.where(counts > 0, (counts.sum() / np.maximum(counts, 1) / n_classes) ** cw_power, 0.0)
    ev = rng.choice(len(y), min(len(y), 50000), replace=False)
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    step = 0
    for phase, (ne, lr0) in enumerate(zip(epochs, lr)):
        qat = phase == 1
        for ep in range(ne):
            a = lr0 * 0.5 * (1 + math.cos(math.pi * ep / ne))
            perm = rng.permutation(len(y))
            tot = 0.0
            for i in range(0, len(y), batch):
                idx = perm[i:i + batch]
                Z, cache = T.forward(params, Xf[idx].astype(np.float64), qat)
                loss, grads = backward_kd(Z, cache, y[idx], cw, Q[idx].astype(np.float64), temp, alpha)
                step += 1
                for k in range(len(params)):
                    if k % 2 == 0:
                        grads[k] = grads[k] + l2 * params[k]
                    m[k] = 0.9 * m[k] + 0.1 * grads[k]
                    v[k] = 0.999 * v[k] + 0.001 * grads[k] ** 2
                    mh = m[k] / (1 - 0.9 ** step)
                    vh = v[k] / (1 - 0.999 ** step)
                    params[k] -= a * mh / (np.sqrt(vh) + 1e-8)
                tot += loss * len(idx)
            Z, _ = T.forward(params, Xf[ev].astype(np.float64), qat)
            log(f"  {'qat' if qat else 'float'} epoch {ep + 1}/{ne}: loss {tot / len(y):.4f} "
                f"acc {(Z.argmax(1) == y[ev]).mean():.4f}")
    return params


def _student_job(args):
    name, data_path, out_dir, smoke = args
    os.environ["OMP_NUM_THREADS"] = "1"
    c = CANDIDATES[name]
    z = np.load(data_path)
    rep = z["rep"]
    X, y = np.repeat(z["X"], rep, 0), np.repeat(z["y"], rep)
    Q = np.repeat(_softmax(z[f"oof_{c['teacher']}"].astype(np.float64) / TEMP).astype(np.float32), rep, 0)
    init = [np.array(v) for v in json.load(open(c["init"]))["float"]] if c["init"] else None
    epochs = (1, 1) if smoke else c["epochs"]
    lines = []
    t0 = time.time()
    p = train_kd(X[:, R.cols(V.BLOCKS)], y, Q, len(D.FAMILIES), epochs, (V.LR, V.LR / 3), seed=1, batch=512,
                 hidden=(16,), cw_power=V.CW, init=init, log=lines.append)
    extra = dict(name=name, round=8, hidden=[16], lr=V.LR, cw_power=V.CW, epochs=list(epochs),
                 warm_start="r6_ft (weights_varlen.json)" if c["init"] else None, teacher=c["teacher"],
                 temperature=TEMP, alpha=ALPHA, folds=FOLDS, cap=R7R.CAP, real_repeat=20,
                 window_runs=[R5.NMIN, O.N_WIN], n_train=int(len(y)), train_seconds=round(time.time() - t0),
                 smoke=bool(smoke))
    net = T.export(p, D.FAMILIES, list(V.BLOCKS), extra)
    os.makedirs(out_dir, exist_ok=True)
    net.save(os.path.join(out_dir, name + ".json"))
    return name, round(time.time() - t0), net.weight_bytes(), lines


# ----- the GPU job -----

def gpu_main(sigrok, irroot, out, smoke=False):
    t_all = time.time()
    os.makedirs(out, exist_ok=True)
    times = {}
    t0 = time.time()
    d = prepare(sigrok, irroot, os.path.join(T.CACHE, "round8"))
    rw = rows(d)
    del d
    if smoke:                                    # plumbing only: a small subset, never scored on SEL7
        keep = np.sort(np.random.default_rng(0).choice(len(rw["y"]), 20000, replace=False))
        rw = {k: v[keep] for k, v in rw.items()}
        rw["fold"] = (np.arange(len(keep)) // 64) % FOLDS
    times["prepare_s"] = round(time.time() - t0)
    log(f"rows: {len(rw['y'])} unique, {int(rw['rep'].sum())} with repeats; real {int(rw['real'].sum())}")
    import torch
    log(f"torch {torch.__version__}, cuda {torch.cuda.is_available()}, "
        f"{torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu'}")
    tstats, oofs = {}, {}
    for kind in ("A", "B"):
        t0 = time.time()
        oofs[kind], tstats[kind] = train_teachers(rw, kind, out, smoke)
        times[f"teacher_{kind}_s"] = round(time.time() - t0)
    data_path = os.path.join(T.CACHE, "round8", "student_data.npz")
    np.savez(data_path, X=rw["X"], y=rw["y"], rep=rw["rep"], oof_A=oofs["A"], oof_B=oofs["B"])
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    res = {}
    with ProcessPoolExecutor(len(CANDIDATES)) as ex:
        for name, secs, nb, lines in ex.map(_student_job, [(n, data_path, os.path.join(out, "weights"), smoke)
                                                            for n in CANDIDATES]):
            res[name] = dict(seconds=secs, bytes=nb)
            log(f"student {name}: {secs} s, {nb} B\n   " + "\n   ".join(lines[-3:]))
    times["students_s"] = round(time.time() - t0)
    times["total_s"] = round(time.time() - t_all)
    summ = dict(smoke=smoke, temperature=TEMP, alpha=ALPHA, folds=FOLDS, block=BLOCK, teacher=TEACHER,
                rows=int(len(rw["y"])), rows_repeated=int(rw["rep"].sum()), teachers=tstats, students=res,
                times=times, torch=torch.__version__,
                gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
    json.dump(summ, open(os.path.join(out, "round8_gpu.json"), "w"), indent=1)
    log(json.dumps(times))


# ----- local evaluation and selection -----

def bitexact(net, wl, t, ts):
    """IntMLP.infer_np vs onchip.infer on the packed RAM image, every window."""
    ram = O.pack(net, t, ts, R7R.K)
    fs = [w[k] for x in wl for w in x["wins"] if w is not None for k in ("f", "df") if k in w]
    fs = list({fkey(f): f for f in fs}.values())
    c, m = net.infer_np(np.array(fs, dtype=np.int64))
    bad = 0
    for f, ci, mi in zip(fs, c, m):
        oc, om, _ = O.infer(ram, list(int(v) for v in f))
        bad += (oc, om) != (int(ci), int(mi))
    return len(fs), bad


def sims_raw():
    """round5.sims rebuilt in this process (so RAW holds each window's runs)."""
    base = [s for s in D.SINGLE if s not in D.NEG3]
    new = D.NEG5 + D.PER5
    return dict(base={s: W.sim128([s], W.SIM_BASE, W.SIM_AUG, W.SIM_SEED) for s in base},
                new={s: W.sim128([s], W.SIM_BASE, W.SIM_AUG, R5.SIM5_SEED) for s in new})


def evaluate_all(dumps, irroot, vevor, wdir, tdir, emit=False):
    t_all = time.time()
    patch_raw()
    rows_c0 = R7R.sel_rows(dumps, vevor, "c0")                  # cached round-7 captures
    wl = R7R.wires7(rows_c0, R7R.KMAX)                          # rebuilt here: RAW gets every window's runs
    cached = R7R.sets7(dumps, vevor, "c0")
    same = all(np.array_equal(a["f"], b["f"]) for x, y in zip(wl, cached) for a, b in zip(x["wins"], y["wins"])
               if a is not None and b is not None) and len(wl) == len(cached)
    assert same, "rebuilt SEL7 windows differ from round 7's"
    sets = {"c0": wl}
    s5 = R5.sets5(dumps, irroot, vevor, R5.NMIN)
    sm = R5.sims()
    nets = {"r6_ft": IntMLP.load(INCUMBENT)}
    for n in CANDIDATES:
        p = os.path.join(wdir, n + ".json")
        if os.path.exists(p):
            nets[n] = IntMLP.load(p)
        else:
            log(f"missing {p}")
    f = lambda m: f"{m['awa']:.3f} / {m['cov']:.3f} / {m['neg']:.2f}"
    res = {}
    for k, net in nets.items():
        r = {"bytes": net.weight_bytes(), "shape": net.shape()}
        for rule in RULES8:
            r[rule] = R7R.evaluate_model(net, sets, rule)
        t, ts = r["L0"]["t"], r["L0"]["ts"]
        r["old"] = V.score(V.preds(net, s5["old"]), t, ts)
        r["val4"] = V.score(V.preds(net, s5["val4"]), t, ts)
        r["ir"] = V.score(V.preds(net, s5["irval"]), t, ts)
        r["sim"] = R5.sim_report(net, sm)
        r["bitexact"] = bitexact(net, wl, r["L1"]["t"], r["L1"]["ts"])
        res[k] = r
        for rule in RULES8:
            m = r[rule]["sel"]
            log(f"{k:11s} {rule} t {r[rule]['t']:3d} ts {r[rule]['ts']:3d} | SEL7 {f(m)} ok {r[rule]['ok']} | "
                + " | ".join(f"{p} {f(r[rule]['parts'][p])}" for p in ("sel5", "sel6", "sel7")) + " | neg "
                + ", ".join(f"{s} {v[1]}/{v[0]}" for s, v in m["neg_src"].items()))
            log("   per family (n, answered, correct): " + ", ".join(f"{a} {v}" for a, v in m["per"].items()))
        log(f"{k:11s} old VAL {f(r['old'])} | VAL4 {f(r['val4'])} | IRDB-VAL {r['ir']['awa']:.3f}/{r['ir']['cov']:.3f}"
            f" | sim {r['sim']['all']:.3f} (trained {r['sim']['trained']:.3f}, held-out {r['sim']['held']:.3f}) | "
            f"{r['bytes']} B | bit-exact: {r['bitexact'][1]} mismatches in {r['bitexact'][0]} windows")
    # teachers (reported only)
    smr = None
    tres = {}
    for kind in ("A", "B"):
        p = os.path.join(tdir, f"teacher_{kind}.npz")
        if not os.path.exists(p):
            log(f"missing {p}")
            continue
        tn = TeacherNet(p, kind)
        if kind == "B" and smr is None:
            smr = sims_raw()
            for part in ("base", "new"):
                for s, (X, y) in smr[part].items():
                    assert np.array_equal(X, sm[part][s][0]), f"sim set differs: {s}"
        r = {rule: R7R.evaluate_model(tn, sets, rule) for rule in RULES8}
        r["sim"] = R5.sim_report(tn, smr if kind == "B" else sm)
        tres["T" + kind] = r
        for rule in RULES8:
            m = r[rule]["sel"]
            log(f"teacher T{kind} {rule} t {r[rule]['t']:3d} ts {r[rule]['ts']:3d} | SEL7 {f(m)} ok {r[rule]['ok']} | "
                + " | ".join(f"{p} {f(r[rule]['parts'][p])}" for p in ("sel5", "sel6", "sel7")))
            log("   per family (n, answered, correct): " + ", ".join(f"{a} {v}" for a, v in m["per"].items()))
        log(f"teacher T{kind} sim {r['sim']['all']:.3f} (trained {r['sim']['trained']:.3f}, held-out {r['sim']['held']:.3f})")
    # selection (ROUND8.md)
    inc = res["r6_ft"]
    okboth = lambda r: r["L0"]["ok"] and r["L1"]["ok"]
    cands = [k for k in CANDIDATES if k in res and res[k]["bytes"] <= 1536 and res[k]["shape"] == [83, 16, 7]
             and res[k]["bitexact"][1] == 0]
    best = max(cands, key=lambda k: (okboth(res[k]), res[k]["L1"]["sel"]["cov"])) if cands else None
    br = res.get(best)
    gains = {rule: (br[rule]["sel"]["cov"] - inc[rule]["sel"]["cov"]) if br else None for rule in RULES8}
    replace = bool(br and okboth(br) and all(g >= R7R.GATE["cov_gain"] for g in gains.values()))
    log(f"\nbest student {best}: coverage gain over r6_ft L0 {gains['L0']}, L1 {gains['L1']}; ok both {br and okboth(br)}"
        f"; replace r6_ft: {replace}")

    def slim(r):
        o = {k: r[k] for k in ("t", "ts", "ok") if k in r}
        for mm in ("sel", "old", "val4", "ir"):
            if mm in r:
                o[mm] = {x: r[mm][x] for x in ("awa", "cov", "neg", "n", "neg_n", "overall", "neg_src", "per")
                         if x in r[mm]}
        if "parts" in r:
            o["parts"] = r["parts"]
        return o
    os.makedirs(OUT, exist_ok=True)
    js = dict(best_student=best, replace=replace, gains=gains,
              students={k: dict(bytes=r["bytes"], bitexact=r["bitexact"], sim=r["sim"], old=slim(dict(sel=r["old"]))["sel"],
                                val4=slim(dict(sel=r["val4"]))["sel"], ir=slim(dict(sel=r["ir"]))["sel"],
                                **{rule: slim(r[rule]) for rule in RULES8}) for k, r in res.items()},
              teachers={k: dict(sim=r["sim"], **{rule: slim(r[rule]) for rule in RULES8}) for k, r in tres.items()},
              seconds=round(time.time() - t_all))
    json.dump(js, open(os.path.join(OUT, "round8.json"), "w"), indent=1, default=str)
    if emit and replace:
        net = nets[best]
        r1, r0 = br["L1"], br["L0"]
        m0 = R7R.score7(R7R.preds7(net, wl, 5), r1["t"], r1["ts"], "maj")
        t, ts, which = (r1["t"], r1["ts"], "L1") if R5.ok5(m0) else (r0["t"], r0["ts"], "L0")
        import shutil
        shutil.copy(INCUMBENT, os.path.join(V.DIR, "weights_r6_ft.json"))
        net.meta.update(name=best, threshold=t, threshold_short=ts, selected_on=f"SEL7, thresholds of rule {which} (ROUND8.md)")
        net.save(V.WEIGHTS_VARLEN)
        ram = O.emit(net, t, ts, R7R.K, extra=dict(model=best, weights="weights_varlen.json",
                                                   previous="r6_ft, t 32 / t_short 8 (ROUND6.md)"))
        O.vectors(ram)
        log(f"artefacts written ({best}, t {t} / t_short {ts}, {which} thresholds)")
    elif emit:
        log("incumbent kept: artefacts unchanged (ROUND8.md)")
    return best, replace


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "gpu":
        WORKERS = R5.WORKERS = R7R.WORKERS = int(os.environ.get("R8_WORKERS", os.cpu_count() or 4))
        gpu_main(a[0], a[1], a[2], smoke="--smoke" in a)
    elif cmd == "eval":
        wd = a[a.index("--weights") + 1]
        td = a[a.index("--teachers") + 1] if "--teachers" in a else wd
        evaluate_all(a[0], a[1], a[2], wd, td, emit="--emit" in a)
