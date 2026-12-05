"""The protocol classifier (v5 plan, Stage 2 item 3): features, int8 MLP,
and the data gate.

Fast checks (pytest):
  test_features_*      the feature extractor is deterministic, integer,
                       in range, rate-invariant to 1/4 octave, and its
                       documented corner cases hold
  test_int_*           the integer model: infer() == infer_np(), the RAM
                       image round-trips, sizes; the QAT forward pass
                       equals the integer model; int8 agrees with the float
                       network it came from on >= 97% of recordings
  test_smoke_*         a small accuracy check on fresh seeds, and on
                       recordings autodetect's ideal_recordings() makes
                       (the path checked against the chip model)

The gate study (python3 sw/tests/test_nn.py [sigrok-dumps dir]) uses the
seeds and counts DECLARED HERE, written before the study was run:

  simulated, family model   every single-wire source in data.SOURCES (the
                            HELD_OUT generators never seen in training)
                            SIM_BASE base trials x SIM_AUG recordings,
                            seeds SIM_SEED + 1000 * source + i; the same
                            augmentation ranges as training (rates 7..30,000
                            ticks, jitter <= 8%, glitches, sampler grids)
                            and again at the v4 size (127 runs)
  simulated, two wires      PAIR_BASE trials per bus, seeds PAIR_SEED + ...
  simulated, fine labels    the 17 protocols + unknown, fine model,
                            seeds FINE_SEED + ...
  real captures             sigrok-dumps (cloned shallow, not committed),
                            the catalogue in pemu/nn/sigrok_dumps.py, at
                            most PER_DIR files per directory, WINDOWS
                            recordings of up to 1,022 runs per wire.
                            Files are split by CRC-32 of their path: DEV
                            (crc % 2 == 0) may be looked at while
                            developing; TEST (crc % 2 == 1) is the held-out
                            gate. CLKDIV "auto" (the smallest of 0, 1, 3,
                            ... 1023 with no interval over 65,535 ticks)
                            and, reported too, CLKDIV 0 (16-bit wrap).

  gate (a)  simulated family accuracy >= 95% (all sources incl. held out,
            1,022-run recordings)
  gate (b)  real TEST-split accuracy >= 90% over scored recordings (single
            wires of a family, bus clock wires as CLOCK, bus pairs as BUS)
  negatives: real wires that are no line code should give UNKNOWN or a
            margin below MARGIN_MIN (reported, not gated)
"""

import os
import random
import sys
import zlib

import numpy as np
import pytest

from pemu.nn import data as D
from pemu.nn import features as F
from pemu.nn import model as M

# ----- declared before the study was run -----
SIM_SEED, SIM_BASE, SIM_AUG = 60_000_000, 40, 10
PAIR_SEED, PAIR_BASE = 61_000_000, 100
FINE_SEED = 62_000_000
PER_DIR, WINDOWS = 4, 2
MARGIN_MIN = 16                       # 2 logits (margin unit = 1/8 logit)
GATE_SIM, GATE_REAL = 0.95, 0.90
PYTEST_SEED = 63_000_000


def split(relpath):
    return "DEV" if zlib.crc32(relpath.encode()) % 2 == 0 else "TEST"


# ----- features -----

def _words(src, seed, n=300):
    b = D.base(src, seed)
    return D.augment(b, random.Random(seed), nmax=n)


def test_features_deterministic_and_in_range():
    for src in ["uart", "nec", "ws2812", "manchester", "pwm", "onewire", "noise"]:
        w = _words(src, PYTEST_SEED + 1)
        f1, f2 = F.extract(w), F.extract(list(w))
        assert f1 == f2 and len(f1) == F.NF
        assert all(isinstance(v, int) and 0 <= v <= 255 for v in f1)


def test_features_rate_invariant():
    """Doubling every interval moves REF by exactly one octave and leaves
    every feature but the duty's rounding unchanged."""
    for src in ["uart", "nec", "ws2812", "manchester", "onewire"]:
        w = _words(src, PYTEST_SEED + 2)
        w2 = w[:2] + [2 * x for x in w[2:] if 2 * x < 65536]
        if len(w2) != len(w):
            continue
        (f, d), (g, e) = F.extract(w, detail=True), F.extract(w2, detail=True)
        assert e["REF"] == d["REF"] + 4
        assert f[:30] == g[:30] and f[31] == g[31]


def test_features_corner_cases():
    assert F.extract([0, 6] + [100] * 10) == [0] * 31 + [2]   # too few runs
    w = [1, 6] + [100] * 64                                    # a square wave
    f, d = F.extract(w, detail=True)
    assert d["REF"] == F.lg4(100) and f[1] == f[13] == 255 and f[30] == 128
    assert f[25] == f[26] == 255 and f[27] == f[28] == 255
    assert [F.lg4(x) for x in (1, 2, 3, 4, 5, 6, 7, 65535)] == [0, 4, 6, 8, 9, 10, 11, 63]
    assert F.RECIP[0] == 512 and F.RECIP[15] == 264


# ----- the integer model -----

@pytest.fixture(scope="module")
def net():
    return M.IntMLP.load(M.WEIGHTS)


def test_int_scalar_equals_batch(net):
    X = [F.extract(_words(s, PYTEST_SEED + i)) for i, s in
         enumerate(["uart", "nec", "dmx", "pwm", "noise", "sent", "manchester", "square"])]
    top, mg = net.infer_np(X)
    for x, t, m in zip(X, top, mg):
        assert net.infer(x) == (int(t), int(m))


def test_int_sizes_and_image(net):
    assert len(net.W1) == 16 and len(net.W1[0]) == 32 and len(net.W2) == len(net.classes) <= 16
    assert net.macs() == 32 * 16 + 16 * len(net.classes)
    img = net.pack()
    assert len(img) == (net.macs() + 1) // 2 + 2 * (16 + len(net.classes)) + 2
    assert all(0 <= v <= 0xFFFF for v in img)
    lo = img[0] & 0xFF
    assert (lo - 256 if lo > 127 else lo) == net.W1[0][0]
    assert all(abs(b) < 1 << 20 for b in net.b1 + net.b2)
    # the accumulators fit: |acc1| < 2^21 even at the worst input
    worst = max(sum(abs(w) for w in row) * 255 + abs(b) for row, b in zip(net.W1, net.b1))
    assert worst < 1 << 23


def test_int_matches_qat_forward_and_float(net):
    """The integer model is exactly the QAT forward pass (same logits), and
    agrees with the float network it was trained as (weights.json "float":
    no rounding anywhere) on >= 97% of recordings."""
    from pemu.nn import train as T
    rows = D.sample_set(["uart", "nec", "ws2812", "onewire", "pwm", "manchester", "noise"],
                        6, 4, PYTEST_SEED + 100)
    X = np.array([r[0] for r in rows], dtype=np.int64)
    Z = net.logits_np(X)
    deq = [np.array(net.W1) / 2.0 ** net.S1, np.array(net.b1) / 2.0 ** net.S1,
           np.array(net.W2, dtype=float), np.array(net.b2, dtype=float)]
    Zq, _ = T.forward(deq, X.astype(np.float64), qat=True)
    assert np.array_equal(Zq, Z.astype(np.float64))
    fl = [np.array(v, dtype=float) for v in net.meta["float"]]
    Zf, _ = T.forward(fl, X.astype(np.float64), qat=False)
    top, _ = net.infer_np(X)
    assert np.mean(Zf.argmax(1) == top) >= 0.97, np.mean(Zf.argmax(1) == top)


# ----- smoke -----

def test_smoke_accuracy(net):
    srcs = [s for s in D.SINGLE]
    rows = D.sample_set(srcs, 3, 3, PYTEST_SEED + 200, nmax=600)
    X = np.array([r[0] for r in rows])
    y = np.array([r[1] for r in rows])
    top, _ = net.infer_np(X)
    assert np.mean(top == y) >= 0.85, np.mean(top == y)


def test_smoke_chip_recordings(net):
    """autodetect's ideal_recordings() (equal to the chip's own recordings,
    test_autodetect) at v4's 127 edges, clean: right family on >= 85%."""
    from pemu.more import autodetect as m
    ok = n = 0
    for src in ["uart", "dmx", "nec", "sent", "irda", "ws2812", "pwm", "onewire", "manchester",
                "prbs", "lin"]:
        gen, fam = D.SOURCES[src][0], D.SOURCES[src][1]
        for i in range(3):
            trial = gen(random.Random(PYTEST_SEED + 300 + i))
            rec = m.ideal_recordings(trial)[0]
            words = [1 - rec.level0] + rec.intervals
            if len(words) - 2 < F.MIN_RUNS:
                continue
            c, _ = M.classify_words(net, words)
            ok += c == fam
            n += 1
    assert n >= 25 and ok / n >= 0.85, (ok, n)


# ----- the study -----

def study(root=None):
    from pemu.nn import evaluate as E
    from pemu.nn import sigrok_dumps as S
    net = M.IntMLP.load(M.WEIGHTS)
    print(f"model: {len(net.W1[0])}-{len(net.W1)}-{len(net.W2)} int8, {net.macs()} MACs, "
          f"{net.weight_bytes()} bytes, classes {net.classes}")
    singles = [s for s in D.SINGLE]
    res = {}
    for nmax in (1022, 127):
        r = E.simulated(net, singles, SIM_BASE, SIM_AUG, SIM_SEED, nmax=nmax)
        res[nmax] = r
        held = np.isin(r["src"], D.HELD_OUT)
        p_ok = r["pred"] == r["y"]
        print(f"\nsimulated, {nmax}-run recordings: family accuracy {r['acc']:.4f} (n={r['n']}); "
              f"seen generators {p_ok[~held].mean():.4f}, held-out generators {p_ok[held].mean():.4f}")
        kept = r["margin"] >= MARGIN_MIN
        print(f"  margin >= {MARGIN_MIN}: {kept.mean():.3f} kept, accuracy {p_ok[kept].mean():.4f}")
        print("  per source: " + ", ".join(f"{s}{'*' if s in D.HELD_OUT else ''} {a:.3f}"
                                           for s, a in r["per_source"].items()))
        print(E.table(r["confusion"], D.FAMILIES, net.classes, "  confusion (rows true, cols predicted):"))
    pr = E.simulated_pairs(net, PAIR_BASE, PAIR_SEED)
    print("\nsimulated two-wire buses -> BUS: " + ", ".join(
        f"{s} {pr[(s, True)]}/{pr[(s, True)] + pr[(s, False)]}" for s in ["i2c_scl", "spi_sck", "ps2_clk"]))
    if os.path.exists(M.FINE_WEIGHTS):
        fn = M.IntMLP.load(M.FINE_WEIGHTS)
        rf = E.simulated_fine(fn, SIM_BASE, SIM_AUG, FINE_SEED)
        print(f"\nfine model (17 protocols + unknown, {fn.macs()} MACs): accuracy {rf['acc']:.4f} "
              f"(n={rf['n']})")
        print("  " + ", ".join(f"{c} {a:.3f}" for c, a in rf["per_class"].items()))
    gate_a = res[1022]["acc"] >= GATE_SIM
    print(f"\nGATE (a) simulated >= {GATE_SIM:.0%}: {'PASS' if gate_a else 'FAIL'} ({res[1022]['acc']:.4f})")
    if not root:
        return
    S.PER_DIR, S.WINDOWS = PER_DIR, WINDOWS
    for clkdiv in ("auto", 0):
        rows = E.real(net, root, clkdiv=clkdiv)
        for part in ("DEV", "TEST", "ALL"):
            sel = [r for r in rows if part == "ALL" or split(r[2]) == part]
            sm = E.summarise_real(sel, net.classes, MARGIN_MIN)
            files = len({r[2] for r in sel if r[0] in ("single", "pair")})
            print(f"\nreal captures, CLKDIV {clkdiv}, {part}: accuracy {sm['acc']:.4f} "
                  f"(n={sm['n']} recordings from {files} files), per-family mean {sm['macro']:.4f}")
            print("  " + ", ".join(f"{f} {a:.3f} ({n})" for f, (a, n) in sm["per"].items()))
            if part != "DEV":
                print(E.table(sm["confusion"], sm["fams"], sm["labels_p"], "  confusion:"))
                print(f"  negatives (no line code) -> UNKNOWN or margin < {MARGIN_MIN}: "
                      f"{sm['neg_ok']:.3f} of {sm['neg_n']}")
            if part == "ALL":
                print("  other protocols (not scored; ? = margin below threshold):")
                for k, c in sorted(sm["other"].items()):
                    print(f"    {k}: {dict(c.most_common(4))}")
            if part == "TEST" and clkdiv == "auto":
                g = sm["acc"] >= GATE_REAL
                print(f"\nGATE (b) real TEST >= {GATE_REAL:.0%}: {'PASS' if g else 'FAIL'} ({sm['acc']:.4f})")


if __name__ == "__main__":
    study(sys.argv[1] if len(sys.argv) > 1 else None)
