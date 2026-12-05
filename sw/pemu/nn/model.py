"""The classifier's network, bit-exact integer reference (what the RTL must
compute), plus the float view used for training.

    x      32 x uint8 (features.extract)
    acc1   = b1 + W1 x          W1: 16 x 32 int8, b1: int32 (fits 20 bits)
    h      = clamp(acc1 >> S1, 0, 255)            (ReLU + requantise: shift)
    acc2   = b2 + W2 h          W2: C x 16 int8 (C <= 16), b2: int32
    class  = argmax acc2 (lowest index wins a tie)
    margin = min(255, (acc2[top1] - acc2[top2]) >> S2)

Every product is int8 x uint8 (fits a 16x16 signed multiplier); every
accumulator fits 32 bits (|acc1| <= 32 * 128 * 255 + |b1| < 2^21).
`>>` is an arithmetic shift (floor). MACs per inference: 32*16 + 16*C.

Weights file (JSON): {"classes": [...], "S1": int, "S2": int, "W1": [[...]],
"b1": [...], "W2": [[...]], "b2": [...], ...}.
The RAM image (`pack()`) is W1 row-major, W2 row-major (int8, two per
16-bit word), then b1 and b2 as int32 (two words each), S1, S2.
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
        self.S1, self.S2 = int(d["S1"]), int(d["S2"])
        self.W1 = [[int(v) for v in row] for row in d["W1"]]
        self.b1 = [int(v) for v in d["b1"]]
        self.W2 = [[int(v) for v in row] for row in d["W2"]]
        self.b2 = [int(v) for v in d["b2"]]
        self.meta = {k: v for k, v in d.items() if k not in ("W1", "b1", "W2", "b2")}
        for row in self.W1 + self.W2:
            assert all(-128 <= v <= 127 for v in row)

    @classmethod
    def load(cls, path=WEIGHTS):
        with open(path) as f:
            return cls(json.load(f))

    def to_dict(self):
        d = dict(self.meta)
        d.update(classes=self.classes, S1=self.S1, S2=self.S2, W1=self.W1, b1=self.b1,
                 W2=self.W2, b2=self.b2)
        return d

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, separators=(",", ":"))

    # ----- bit-exact inference -----
    def hidden(self, x):
        out = []
        for w, b in zip(self.W1, self.b1):
            acc = b
            for wi, xi in zip(w, x):
                acc += wi * xi
            h = acc >> self.S1
            out.append(0 if h < 0 else (255 if h > 255 else h))
        return out

    def logits(self, x):
        h = self.hidden(x)
        out = []
        for w, b in zip(self.W2, self.b2):
            acc = b
            for wi, hi in zip(w, h):
                acc += wi * hi
            out.append(acc)
        return out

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
        return top1, min(255, (z[top1] - z[top2]) >> self.S2)

    # ----- fast batch versions (numpy int64: identical results) -----
    def logits_np(self, X):
        X = np.asarray(X, dtype=np.int64)
        A1 = X @ np.array(self.W1, dtype=np.int64).T + np.array(self.b1, dtype=np.int64)
        H = np.clip(A1 >> self.S1, 0, 255)
        return H @ np.array(self.W2, dtype=np.int64).T + np.array(self.b2, dtype=np.int64)

    def infer_np(self, X):
        Z = self.logits_np(X)
        top1 = np.argmax(Z, axis=1)          # first maximum, as infer()
        Zs = Z.copy()
        Zs[np.arange(len(Z)), top1] = np.iinfo(np.int64).min
        top2v = Zs.max(axis=1)
        margin = np.minimum(255, (Z[np.arange(len(Z)), top1] - top2v) >> self.S2)
        return top1, margin

    # ----- sizes -----
    def macs(self):
        return len(self.W1) * len(self.W1[0]) + len(self.W2) * len(self.W2[0])

    def weight_bytes(self):
        """int8 weights + int32 biases + 2 shift bytes."""
        return self.macs() + 4 * (len(self.b1) + len(self.b2)) + 2

    def pack(self):
        """16-bit RAM words (see module doc)."""
        b = [v & 0xFF for row in self.W1 + self.W2 for v in row]
        if len(b) % 2:
            b.append(0)
        words = [b[i] | b[i + 1] << 8 for i in range(0, len(b), 2)]
        for v in self.b1 + self.b2:
            words += [v & 0xFFFF, (v >> 16) & 0xFFFF]
        return words + [self.S1, self.S2]


def classify_words(net, words, margin_min=0):
    """(class name, margin) for one wire's record.pasm words; 'UNKNOWN' if
    there are too few runs or the margin is below margin_min."""
    if len(words) - 2 < F.MIN_RUNS:
        return "UNKNOWN", 0
    c, mg = net.infer(F.extract(words))
    name = net.classes[c]
    return (name if mg >= margin_min else "UNKNOWN"), mg


def classify_pair(net, wa, wb, margin_min=0):
    """Two wires: a clocked bus when one wire is CLOCK and the other has
    traffic of its own; otherwise each wire's family."""
    ca, ma = classify_words(net, wa, margin_min)
    cb, mb = classify_words(net, wb, margin_min)
    na, nb = len(wa) - 2, len(wb) - 2
    if (ca == "CLOCK" and nb >= 4 and cb != "CLOCK") or (cb == "CLOCK" and na >= 4 and ca != "CLOCK"):
        return "BUS", (ca, cb), min(ma, mb) if ca != "UNKNOWN" and cb != "UNKNOWN" else max(ma, mb)
    return "+".join(sorted({ca, cb})), (ca, cb), min(ma, mb)
