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
    src, n_base, n_aug, seed0, nmax, ideal, aug = args
    return D.sample_set([src], n_base, n_aug, seed0, nmax=nmax, ideal=ideal, aug=aug)


def dataset(sources, n_base, n_aug, seed0, tag, nmax_mix=True, workers=WORKERS, aug=1):
    """(X uint8 [n, 83] (features.BLOCKS), family [n], fine [n] (str), src [n] (str)); cached."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{tag}_v{F.VERSION}a{aug}_{seed0}_{n_base}x{n_aug}_{len(sources)}.npz")
    if os.path.exists(path):
        z = np.load(path)
        return z["X"], z["y"], z["fine"], z["src"]
    jobs = []
    for s in sources:
        if nmax_mix:
            n127 = n_base // 4
            jobs.append((s, n_base - n127, n_aug, seed0, 1022, False, aug))
            jobs.append((s, n127, n_aug, seed0 + 500, 127, False, aug))
        else:
            jobs.append((s, n_base, n_aug, seed0, 1022, False, aug))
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


def _q(W, b):
    e = _qscale(W)
    return np.clip(np.round(W * 2.0 ** e), -128, 127), np.round(b * 2.0 ** e), e


def forward(params, X, qat):
    """Float logits; with qat=True exactly the integer model's arithmetic
    (the output scaled by 2^-e_out). params = [W1, b1, W2, b2, ...]."""
    L = len(params) // 2
    H, cache = X, []
    for i in range(L):
        W, b = params[2 * i], params[2 * i + 1]
        if qat:
            wq, bq, e = _q(W, b)
            A = (H @ wq.T + bq) / 2.0 ** e
            Weff = wq / 2.0 ** e
        else:
            A = H @ W.T + b
            Weff = W
        cache.append((H, Weff))
        if i < L - 1:
            if qat:
                A = np.floor(A)                      # acc >> S
            mask = (A > 0) & (A < 255)
            H = np.clip(A, 0, 255)
            cache[-1] = cache[-1] + (mask,)
        else:
            H = A
    return H, cache


def backward(Z, cache, y, cw):
    Z = Z - Z.max(axis=1, keepdims=True)
    P = np.exp(Z)
    P /= P.sum(axis=1, keepdims=True)
    n = len(y)
    w = cw[y]
    loss = -np.sum(w * np.log(P[np.arange(n), y] + 1e-12)) / w.sum()
    G = P.copy()
    G[np.arange(n), y] -= 1
    G *= (w / w.sum())[:, None]
    grads = []
    for i in range(len(cache) - 1, -1, -1):
        H, Weff = cache[i][0], cache[i][1]
        grads = [G.T @ H, G.sum(0)] + grads
        if i > 0:
            G = (G @ Weff) * cache[i - 1][2]
    return loss, grads


def train(X, y, n_classes, epochs=(60, 40), lr=(3e-3, 1e-3), seed=1, batch=256, log=print,
          hidden=(HIDDEN,), l2=1e-4, cw_power=1.0, init=None):
    """cw_power: class weights (N / count) ** cw_power (1 = balanced, 0.5 =
    sqrt, 0 = none); init: parameters to start from (warm start: the float
    phase is then skipped if epochs[0] == 0)."""
    rng = np.random.default_rng(seed)
    Xf = X.astype(np.float32)                  # exact for uint8; batches go to float64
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
                Z, cache = forward(params, Xf[idx].astype(np.float64), qat)
                loss, grads = backward(Z, cache, y[idx], cw)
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
            if ep % 20 == 19 or ep == ne - 1:
                Z, _ = forward(params, Xf[ev].astype(np.float64), qat)
                acc = (Z.argmax(1) == y[ev]).mean()
                log(f"  {'qat' if qat else 'float'} epoch {ep + 1}: loss {tot / len(y):.4f} acc {acc:.4f}")
    return params


def export(params, classes, blocks, extra=None):
    layers = []
    L = len(params) // 2
    for i in range(L):
        wq, bq, e = _q(params[2 * i], params[2 * i + 1])
        layers.append(dict(W=wq.astype(int).tolist(), b=bq.astype(int).tolist(), S=e if i < L - 1 else 0))
    nfeat = sum(len(F.BLOCKS[b]) for b in blocks)
    d = dict(classes=classes, features=nfeat, blocks=list(blocks), layers=layers, S_out=max(0, e - 3),
             margin_units="1/8 logit", float=[np.round(p, 6).tolist() for p in params])
    d.update(extra or {})
    return IntMLP(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fine", action="store_true", help="the 17-protocol (+unknown) model")
    ap.add_argument("--base", type=int, default=120, help="base trials per source")
    ap.add_argument("--aug", type=int, default=25, help="recordings per base trial")
    ap.add_argument("--out")
    ap.add_argument("--hidden", default="16", help="hidden layer sizes, e.g. 16 or 16,16")
    ap.add_argument("--blocks", default="base", help="feature blocks: base,pair,unit")
    a = ap.parse_args()
    t = time.time()
    if a.fine:
        sources, classes = D.FINE_SOURCES, D.FINE
    else:
        sources, classes = D.TRAIN_SOURCES, D.FAMILIES
    X, yfam, fine, src = dataset(sources, a.base, a.aug, TRAIN_SEED, "train")
    y = np.array([classes.index(f) for f in fine]) if a.fine else yfam
    print(f"{len(y)} training recordings from {len(sources)} sources ({time.time() - t:.0f}s)")
    hidden = tuple(int(h) for h in a.hidden.split(",")) if a.hidden else ()
    blocks = a.blocks.split(",")
    X = X[:, sum((F.BLOCKS[b] for b in blocks), [])]
    params = train(X, y, len(classes), hidden=hidden)
    net = export(params, classes, blocks, dict(train_seed=TRAIN_SEED, sources=list(sources),
                                                    n=int(len(y)), hidden=list(hidden)))
    top, _ = net.infer_np(X)
    print(f"int8 training accuracy {np.mean(top == y):.4f}")
    out = a.out or (FINE_WEIGHTS if a.fine else WEIGHTS)
    net.save(out)
    print(f"wrote {out} ({net.weight_bytes()} bytes of parameters, {net.macs()} MACs)")


if __name__ == "__main__":
    main()
