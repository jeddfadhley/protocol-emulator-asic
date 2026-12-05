"""Quantisation-aware training of the classifier (numpy only).

    python3 -m pemu.nn.train            # family model -> weights.json
    python3 -m pemu.nn.train --fine     # 17 protocols + unknown -> weights_fine.json

Data: data.sample_set() over TRAIN_SOURCES (the held-out generators never
appear), seeds TRAIN_SEED + 1000 * source + i; 3/4 of the recordings up to
1,022 runs, 1/4 capped at 127 (v4's buffer). Cached under build/nn/.

Training: Adam on softmax cross-entropy, class-balanced. Phase 1 float;
phase 2 quantisation-aware: the forward pass uses the int8 weights
(per-layer power-of-two scale), int32 biases, and the hidden layer exactly
as the integer model computes it (floor, clamp 0..255); gradients pass
straight through the rounding. The exported IntMLP is that forward pass.
"""

import argparse
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import data as D
from . import features as F
from .model import FINE_WEIGHTS, WEIGHTS, IntMLP

TRAIN_SEED = 50_000_000
CACHE = os.environ.get("PEMU_NN_CACHE", os.path.join(os.path.dirname(__file__), "..", "..", "..",
                                                     "build", "nn"))
HIDDEN = 16
WORKERS = 4


def _job(args):
    src, n_base, n_aug, seed0, nmax, ideal = args
    return D.sample_set([src], n_base, n_aug, seed0, nmax=nmax, ideal=ideal)


def dataset(sources, n_base, n_aug, seed0, tag, nmax_mix=True, workers=WORKERS):
    """(X uint8 [n, 32], family [n], fine [n] (str), src [n] (str)); cached."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{tag}_v{F.VERSION}_{seed0}_{n_base}x{n_aug}_{len(sources)}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"], z["fine"], z["src"]
    jobs = []
    for s in sources:
        if nmax_mix:
            n127 = n_base // 4
            jobs.append((s, n_base - n127, n_aug, seed0, 1022, False))
            jobs.append((s, n127, n_aug, seed0 + 500, 127, False))
        else:
            jobs.append((s, n_base, n_aug, seed0, 1022, False))
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(_job, jobs):
            rows += r
    X = np.array([r[0] for r in rows], dtype=np.uint8)
    y = np.array([r[1] for r in rows], dtype=np.int64)
    fine = np.array([r[2] for r in rows])
    src = np.array([r[3] for r in rows])
    np.savez_compressed(path, X=X, y=y, fine=fine, src=src)
    return X, y, fine, src


# ----- the network -----

def _qscale(W, bits=8):
    """Largest power-of-two exponent e with |round(W * 2^e)| <= 127."""
    m = float(np.max(np.abs(W))) + 1e-12
    return int(math.floor(math.log2(127.0 / m)))


def quantise(W1, b1, W2, b2):
    e1, e2 = _qscale(W1), _qscale(W2)
    q = lambda W, e: np.clip(np.round(W * 2.0 ** e), -128, 127)
    return (q(W1, e1), np.round(b1 * 2.0 ** e1), e1, q(W2, e2), np.round(b2 * 2.0 ** e2), e2)


def forward(params, X, qat):
    """Float logits; with qat=True exactly the integer model's arithmetic
    (scaled by 2^-e2). Returns logits and a cache for backward."""
    W1, b1, W2, b2 = params
    if qat:
        w1q, b1q, e1, w2q, b2q, e2 = quantise(W1, b1, W2, b2)
        A1 = (X @ w1q.T + b1q)                       # integer accumulators (exact in float64)
        Hpre = np.floor(A1 / 2.0 ** e1)              # = acc1 >> S1 with S1 = e1
        H = np.clip(Hpre, 0, 255)
        mask = (Hpre > 0) & (Hpre < 255)
        Z = (H @ w2q.T + b2q) / 2.0 ** e2
        return Z, (X, H, mask, w2q / 2.0 ** e2)
    A1 = X @ W1.T + b1
    H = np.clip(A1, 0, 255)
    mask = (A1 > 0) & (A1 < 255)
    Z = H @ W2.T + b2
    return Z, (X, H, mask, W2)


def backward(Z, cache, y, cw):
    X, H, mask, W2eff = cache
    Z = Z - Z.max(axis=1, keepdims=True)
    P = np.exp(Z)
    P /= P.sum(axis=1, keepdims=True)
    n = len(y)
    w = cw[y]
    loss = -np.sum(w * np.log(P[np.arange(n), y] + 1e-12)) / w.sum()
    G = P.copy()
    G[np.arange(n), y] -= 1
    G *= (w / w.sum())[:, None]
    gW2 = G.T @ H
    gb2 = G.sum(0)
    GH = (G @ W2eff) * mask
    gW1 = GH.T @ X
    gb1 = GH.sum(0)
    return loss, [gW1, gb1, gW2, gb2]


def train(X, y, n_classes, epochs=(60, 40), lr=(3e-3, 1e-3), seed=1, batch=256, log=print,
          hidden=HIDDEN, l2=1e-4):
    rng = np.random.default_rng(seed)
    Xf = X.astype(np.float64)
    nin = X.shape[1]
    params = [rng.normal(0, 1 / math.sqrt(nin * 128), (hidden, nin)), np.full(hidden, 8.0),
              rng.normal(0, 1 / math.sqrt(hidden * 64), (n_classes, hidden)), np.zeros(n_classes)]
    counts = np.bincount(y, minlength=n_classes).astype(np.float64)
    cw = np.where(counts > 0, counts.sum() / np.maximum(counts, 1) / n_classes, 0.0)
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
                Z, cache = forward(params, Xf[idx], qat)
                loss, grads = backward(Z, cache, y[idx], cw)
                grads[0] += l2 * params[0]
                grads[2] += l2 * params[2]
                step += 1
                for k in range(4):
                    m[k] = 0.9 * m[k] + 0.1 * grads[k]
                    v[k] = 0.999 * v[k] + 0.001 * grads[k] ** 2
                    mh = m[k] / (1 - 0.9 ** step)
                    vh = v[k] / (1 - 0.999 ** step)
                    params[k] -= a * mh / (np.sqrt(vh) + 1e-8)
                tot += loss * len(idx)
            if ep % 10 == 9 or ep == ne - 1:
                Z, _ = forward(params, Xf, qat)
                acc = (Z.argmax(1) == y).mean()
                log(f"  {'qat' if qat else 'float'} epoch {ep + 1}: loss {tot / len(y):.4f} acc {acc:.4f}")
    return params


def export(params, classes, extra=None, margin_shift=None):
    W1, b1, W2, b2 = params
    w1q, b1q, e1, w2q, b2q, e2 = quantise(W1, b1, W2, b2)
    d = dict(classes=classes, S1=e1, S2=max(0, e2 - 3) if margin_shift is None else margin_shift,
             W1=w1q.astype(int).tolist(), b1=b1q.astype(int).tolist(),
             W2=w2q.astype(int).tolist(), b2=b2q.astype(int).tolist(),
             margin_units="1/8 logit" if margin_shift is None else None,
             float=[np.round(p, 6).tolist() for p in params])
    d.update(extra or {})
    return IntMLP(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fine", action="store_true", help="the 17-protocol (+unknown) model")
    ap.add_argument("--base", type=int, default=120, help="base trials per source")
    ap.add_argument("--aug", type=int, default=25, help="recordings per base trial")
    ap.add_argument("--out")
    a = ap.parse_args()
    t = time.time()
    if a.fine:
        sources, classes = D.FINE_SOURCES, D.FINE
    else:
        sources, classes = D.TRAIN_SOURCES, D.FAMILIES
    X, yfam, fine, src = dataset(sources, a.base, a.aug, TRAIN_SEED, "train")
    y = np.array([classes.index(f) for f in fine]) if a.fine else yfam
    print(f"{len(y)} training recordings from {len(sources)} sources ({time.time() - t:.0f}s)")
    params = train(X, y, len(classes))
    net = export(params, classes, dict(train_seed=TRAIN_SEED, sources=list(sources),
                                       n=int(len(y)), hidden=HIDDEN))
    top, _ = net.infer_np(X)
    print(f"int8 training accuracy {np.mean(top == y):.4f}")
    out = a.out or (FINE_WEIGHTS if a.fine else WEIGHTS)
    net.save(out)
    print(f"wrote {out} ({net.weight_bytes()} bytes of parameters, {net.macs()} MACs)")


if __name__ == "__main__":
    main()
