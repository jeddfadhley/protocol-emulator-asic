"""The classifier's network, bit-exact integer reference (what the RTL must
compute), plus the float view used for training.

    x        D x uint8 (features.extract: D = 32, or 64 with ext=True)
    hidden layer l (l = 1..L-1):
      acc_l  = b_l + W_l h_{l-1}      W_l int8, b_l int32, h_0 = x
      h_l    = clamp(acc_l >> S_l, 0, 255)          (ReLU + requantise: shift)
    output:
      acc    = b_L + W_L h_{L-1}      W_L: C x H int8 (C <= 16)
      class  = argmax acc (lowest index wins a tie)
      margin = min(255, (acc[top1] - acc[top2]) >> S_out)   (1/8 logit units)

Every product is int8 x uint8 (fits a 16x16 signed multiplier); every
accumulator fits 32 bits (|acc| <= 64 * 128 * 255 + |b| < 2^22).
`>>` is an arithmetic shift (floor). MACs per inference: sum of |W_l|.

Weights file (JSON): {"classes": [...], "features": 32|64,
"layers": [{"W": [[...]], "b": [...], "S": int}, ...], "S_out": int, ...}.
`pack()` gives a 16-bit RAM image: every W row-major (int8, two per word),
then every b as int32 (two words, low first), then the shifts.
"""

import json
import os

import numpy as np

from . import features as F

WEIGHTS = os.path.join(os.path.dirname(__file__), "weights.json")
FINE_WEIGHTS = os.path.join(os.path.dirname(__file__), "weights_fine.json")


class IntMLP:
    def __init__(self, d):
        self.classes = list(d["classes"])
        self.nfeat = int(d.get("features", 32))
        self.blocks = d.get("blocks") or (["base", "pair"] if self.nfeat == 64 else ["base"])
        self.cols = sum((F.BLOCKS[b] for b in self.blocks), [])
        if d.get("cols") is not None:            # a pruned input set (round 4): absolute columns of the 83
            self.cols = [int(c) for c in d["cols"]]
        assert len(self.cols) == self.nfeat
        self.layers = [([[int(v) for v in row] for row in L["W"]], [int(v) for v in L["b"]],
                        int(L.get("S", 0))) for L in d["layers"]]
        self.S_out = int(d["S_out"])
        self.meta = {k: v for k, v in d.items() if k not in ("layers",)}
        for W, _, S in self.layers:
            assert S >= 0 and all(-128 <= v <= 127 for row in W for v in row)
        assert len(self.layers[0][0][0]) == self.nfeat and len(self.layers[-1][0]) == len(self.classes)

    @classmethod
    def load(cls, path=WEIGHTS):
        with open(path) as f:
            return cls(json.load(f))

    def to_dict(self):
        d = dict(self.meta)
        d.update(classes=self.classes, features=self.nfeat, blocks=self.blocks, S_out=self.S_out,
                 layers=[dict(W=W, b=b, S=S) for W, b, S in self.layers])
        return d

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, separators=(",", ":"))

    def shape(self):
        return [self.nfeat] + [len(W) for W, _, _ in self.layers]

    def features(self, words):
        f = F.extract(words, ext="pair" in self.blocks, unit="unit" in self.blocks)
        full = f[:32] + (f[32:64] if "pair" in self.blocks else [0] * 32) + \
            (f[-F.NF_UNIT:] if "unit" in self.blocks else [0] * F.NF_UNIT)
        return [full[c] for c in self.cols]

    def select(self, X):
        """The model's columns of full (83-wide, features.BLOCKS) feature rows."""
        X = np.asarray(X)
        return X[:, self.cols] if X.shape[1] == 83 else X

    # ----- bit-exact inference -----
    def logits(self, x):
        h = list(x)
        for i, (W, b, S) in enumerate(self.layers):
            out = []
            for w, bias in zip(W, b):
                acc = bias
                for wi, hi in zip(w, h):
                    acc += wi * hi
                if i < len(self.layers) - 1:
                    acc >>= S
                    acc = 0 if acc < 0 else (255 if acc > 255 else acc)
                out.append(acc)
            h = out
        return h

    def infer(self, x):
        """(class index, margin 0..255) exactly as the hardware."""
        z = self.logits(x)
        top1 = 0
        for c in range(1, len(z)):
            if z[c] > z[top1]:
                top1 = c
        top2 = 1 if top1 == 0 else 0
        for c in range(len(z)):
            if c != top1 and z[c] > z[top2]:
                top2 = c
        return top1, min(255, (z[top1] - z[top2]) >> self.S_out)

    # ----- fast batch versions (numpy int64: identical results) -----
    def logits_np(self, X):
        H = self.select(np.asarray(X, dtype=np.int64))
        for i, (W, b, S) in enumerate(self.layers):
            H = H @ np.array(W, dtype=np.int64).T + np.array(b, dtype=np.int64)
            if i < len(self.layers) - 1:
                H = np.clip(H >> S, 0, 255)
        return H

    def infer_np(self, X):
        Z = self.logits_np(X)
        r = np.arange(len(Z))
        top1 = np.argmax(Z, axis=1)          # first maximum, as infer()
        Zs = Z.copy()
        Zs[r, top1] = np.iinfo(np.int64).min
        margin = np.minimum(255, (Z[r, top1] - Zs.max(axis=1)) >> self.S_out)
        return top1, margin

    # ----- sizes -----
    def macs(self):
        return sum(len(W) * len(W[0]) for W, _, _ in self.layers)

    def weight_bytes(self):
        """int8 weights + int32 biases + one shift byte per layer."""
        return self.macs() + sum(4 * len(b) + 1 for _, b, _ in self.layers)

    def pack(self):
        """16-bit RAM words (see module doc)."""
        b = [v & 0xFF for W, _, _ in self.layers for row in W for v in row]
        if len(b) % 2:
            b.append(0)
        words = [b[i] | b[i + 1] << 8 for i in range(0, len(b), 2)]
        for _, bias, _ in self.layers:
            for v in bias:
                words += [v & 0xFFFF, (v >> 16) & 0xFFFF]
        return words + [S for _, _, S in self.layers[:-1]] + [self.S_out]


def classify_words(net, words, margin_min=0):
    """(class name, margin) for one wire's record.pasm words; 'UNKNOWN' if
    there are too few runs or the margin is below margin_min."""
    if len(words) - 2 < F.MIN_RUNS:
        return "UNKNOWN", 0
    c, mg = net.infer(net.features(words))
    name = net.classes[c]
    return (name if mg >= margin_min else "UNKNOWN"), mg


def classify_pair(net, wa, wb, margin_min=0):
    """Two wires: a clocked bus when one wire is PERIODIC (a clock) and the
    other has traffic of its own; otherwise each wire's family."""
    ca, ma = classify_words(net, wa, margin_min)
    cb, mb = classify_words(net, wb, margin_min)
    na, nb = len(wa) - 2, len(wb) - 2
    if (ca == "PERIODIC" and nb >= 4) or (cb == "PERIODIC" and na >= 4):
        return "BUS", (ca, cb), ma if ca == "PERIODIC" else mb
    return "+".join(sorted({ca, cb})), (ca, cb), min(ma, mb)
