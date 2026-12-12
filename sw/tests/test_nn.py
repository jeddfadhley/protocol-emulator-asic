"""The protocol classifier (v5 plan, Stage 2 item 3): features, int8 MLP,
and the data gate.

Fast checks (pytest, ~1 min):
  test_features_*   the feature extractor is deterministic, integer, in
                    range, rate-invariant (to 1/4 octave), and its corner
                    cases hold; the 64-feature set extends the 32
  test_int_*        the integer model: infer() == infer_np(); the QAT forward
                    pass gives exactly the integer logits; int8 agrees with
                    the float network it was trained as on >= 97%; sizes
                    and the RAM image
  test_smoke_*      a small accuracy check on fresh seeds, and on
                    autodetect's ideal_recordings() (the path checked
                    against the chip model by test_autodetect)

The study: python3 sw/tests/test_nn.py SIGROK_DUMPS_DIR [IRDB_DIR]
Everything below was DECLARED BEFORE THE RUNS IT GOVERNS (history in the
report: the first 32-16-8 model was evaluated on a file-level DEV half of
sigrok-dumps; what was seen there changed the families (CLOCK + PWM ->
PERIODIC), the training data (biased data content, real-world clocks and
fixed-duty PWM) and the CLKDIV ranging; the split below then replaced it).

  sweep grid        features {32, 64} x hidden {16, 32, 16-16}, outputs =
                    7 families; same training set (train.TRAIN_SEED, 200
                    base trials x 15 recordings per source) and seed 1
  selection         by accuracy on the real VALIDATION split of sigrok-dumps
                    (by directory: crc32(dirname) % 3 == 0); the smallest
                    model (MACs) within 1 point of the best is the winner.
                    IRDB-VAL is reported beside it, not used to select.
  final test        sigrok-dumps TEST split (the other directories),
                    reported for every run, used for nothing else
  IR ablation       the winner retrained with IRDB-TRAIN recordings (x5)
                    added; reported on IRDB-VAL and sigrok TEST
  simulated         every single-wire source (HELD_OUT generators never
                    trained on), SIM_BASE x SIM_AUG, seeds SIM_SEED + ...;
                    data content as the generators make it (uniform) for
                    gate (a), and the biased-content mix reported beside
  gate (a)          simulated (uniform data, 1,022 runs) >= 95%
  gate (b)          sigrok-dumps TEST >= 90% (CLKDIV auto: the smallest of
                    0, 1, 3, ... 1023 with at most 1 in 32 intervals over
                    65,535 ticks); CLKDIV 0 reported too
  negatives         real wires that are no line code: UNKNOWN or margin
                    < MARGIN_MIN (reported, not gated)
"""

import os
import random
import shutil
import sys
import zlib

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pemu.nn import data as D
from pemu.nn import features as F
from pemu.nn import model as M

# ----- declared -----
SIM_SEED, SIM_BASE, SIM_AUG = 60_000_000, 40, 10
PAIR_SEED, PAIR_BASE = 61_000_000, 100
FINE_SEED = 62_000_000
PER_DIR, WINDOWS = 4, 2
MARGIN_MIN = 16                       # 2 logits (margin unit = 1/8 logit)
GATE_SIM, GATE_REAL = 0.95, 0.90
GRID = [(32, (16,)), (32, (32,)), (32, (16, 16)), (64, (16,)), (64, (32,)), (64, (16, 16))]
SELECT_TOL = 0.01
IR_REPEAT = 5
PYTEST_SEED = 63_000_000

# ----- round 2, declared 2026-12-05 before any round-2 evaluation (see
# pemu/nn/ROUND2.md for the families, the degenerate-recording rule, the
# metrics and the ablation plan) -----
R2_GATE_AWA, R2_GATE_COV, R2_GATE_NEG, R2_GATE_SIM = 0.95, 0.70, 0.80, 0.95
R2_MAX_BYTES = 1536
R2_TARGET_AWA = 0.95        # thresholds chosen on VAL for this AwA
R2_GRID = [("base,unit", (16,)), ("base,unit", (16, 16)), ("base,pair,unit", (16,))]


def split(relpath):
    """sigrok-dumps: VAL or TEST, by the capture's directory."""
    return "VAL" if zlib.crc32(os.path.dirname(relpath).encode()) % 3 == 0 else "TEST"


# ----- features -----

def _words(src, seed, n=300):
    b = D.base(src, seed, "uniform")
    return D.augment(b, random.Random(seed), nmax=n)


def test_features_deterministic_and_in_range():
    for src in ["uart", "nec", "ws2812", "manchester", "pwm", "onewire", "noise"]:
        w = _words(src, PYTEST_SEED + 1)
        f1, f2 = F.extract(w), F.extract(list(w))
        g = F.extract(w, ext=True, unit=True)
        assert f1 == f2 and len(f1) == F.NF and len(g) == 83 and g[:F.NF] == f1
        assert all(isinstance(v, int) and 0 <= v <= 255 for v in g)


def test_features_rate_invariant():
    """Doubling every interval moves REF by exactly one octave and changes
    no feature (bar the duty's rounding)."""
    n = 0
    for src in ["uart", "nec", "ws2812", "manchester", "onewire", "dmx"]:
        w = _words(src, PYTEST_SEED + 2)
        w2 = w[:2] + [2 * x for x in w[2:]]
        if max(w2[2:]) >= 65536:
            continue
        (f, d), (g, e) = F.extract(w, True, True, True), F.extract(w2, True, True, True)
        assert e["REF"] == d["REF"] + 4
        assert f[:30] == g[:30] and f[31:64] == g[31:64]
        assert max(abs(a - b) for a, b in zip(f[64:], g[64:])) <= 8     # (U rounds)
        n += 1
    assert n >= 3


def test_features_corner_cases():
    assert F.extract([0, 6] + [100] * 10) == [0] * 31 + [2]   # too few runs
    f, d = F.extract([1, 6] + [100] * 64, detail=True)       # a square wave
    assert d["REF"] == F.lg4(100) and f[1] == f[13] == 255 and f[30] == 128
    assert min(f[25:29]) >= 240                              # (the first 2-3 runs have no predecessor)
    assert [F.lg4(x) for x in (1, 2, 3, 4, 5, 6, 7, 65535)] == [0, 4, 6, 8, 9, 10, 11, 63]
    assert F.RECIP[0] == 512 and F.RECIP[15] == 264
    g = F.extract([1, 6] + [100, 200] * 32, ext=True)        # 1 unit high, 2 units low
    # low runs follow a short high (class 0 -> 1: index 1); high runs follow
    # a 2-unit low (class 1 -> 0, level 1: index 16 + 4); nothing else
    assert g[32 + 1] > 100 and g[32 + 20] > 100 and sum(g[32:]) == g[33] + g[52]


def test_fresh_test_is_locked(monkeypatch):
    """Round 3: FRESH-TEST cannot be loaded without R3_FINAL=1 (ROUND3.md)."""
    from pemu.nn import irdb as I
    from pemu.nn import sigrok_dumps as S
    monkeypatch.delenv("R3_FINAL", raising=False)
    with pytest.raises(PermissionError):
        S.fresh_catalogue("/nonexistent")
    with pytest.raises(PermissionError):
        I.fresh_dataset("/nonexistent", "/nonexistent")


def test_vote_rule():
    """The declared multi-snapshot rule: votes > K/2, abstentions count against."""
    from pemu.nn import evaluate as E
    assert E.vote([("NRZ", 50, 0)] * 3 + [("PULSE", 50, 0)] * 2, 16) == "NRZ"
    assert E.vote([("NRZ", 50, 0)] * 2 + [("NRZ", 5, 0)] * 3, 16) is None
    assert E.vote([("NRZ", 50, 0)], 16) == "NRZ"
    assert E.vote([("UNKNOWN", 99, 0)] * 3, 0) is None


# ----- the integer model -----

@pytest.fixture(scope="module")
def net():
    return M.IntMLP.load(M.WEIGHTS)


def test_int_scalar_equals_batch(net):
    X = [net.features(_words(s, PYTEST_SEED + i)) for i, s in
         enumerate(["uart", "nec", "dmx", "pwm", "noise", "sent", "manchester", "square"])]
    top, mg = net.infer_np(X)
    for x, t, m in zip(X, top, mg):
        assert net.infer(x) == (int(t), int(m))


def test_int_sizes_and_image(net):
    shape = net.shape()
    assert shape[0] == len(net.cols) and shape[-1] == len(net.classes) <= 16
    assert net.macs() == sum(a * b for a, b in zip(shape, shape[1:]))
    assert net.weight_bytes() <= 4096
    img = net.pack()
    nb = sum(len(b) for _, b, _ in net.layers)
    assert len(img) == (net.macs() + 1) // 2 + 2 * nb + len(net.layers)
    assert all(0 <= v <= 0xFFFF for v in img)
    lo = img[0] & 0xFF
    assert (lo - 256 if lo > 127 else lo) == net.layers[0][0][0][0]
    for W, b, _ in net.layers:                 # accumulators fit 32 bits easily
        assert max(sum(abs(w) for w in row) * 255 + abs(c) for row, c in zip(W, b)) < 1 << 23


def test_int_matches_qat_forward_and_float(net):
    from pemu.nn import train as T
    rows = D.sample_set(["uart", "nec", "ws2812", "onewire", "pwm", "manchester", "noise"],
                        6, 4, PYTEST_SEED + 100)
    X = net.select(np.array([r[0] for r in rows], dtype=np.int64))
    Z = net.logits_np(X)
    deq = []
    for i, (W, b, S) in enumerate(net.layers):
        e = S if i < len(net.layers) - 1 else 0
        deq += [np.array(W) / 2.0 ** e, np.array(b) / 2.0 ** e]
    Zq, _ = T.forward(deq, X.astype(np.float64), qat=True)
    assert np.array_equal(Zq, Z.astype(np.float64))
    fl = [np.array(v, dtype=float) for v in net.meta["float"]]
    Zf, _ = T.forward(fl, X.astype(np.float64), qat=False)
    top, _ = net.infer_np(X)
    assert np.mean(Zf.argmax(1) == top) >= 0.97, np.mean(Zf.argmax(1) == top)


# ----- smoke -----

def test_smoke_accuracy(net):
    rows = D.sample_set(D.SINGLE, 3, 3, PYTEST_SEED + 200, nmax=600, mode="uniform")
    X = np.array([r[0] for r in rows])
    y = np.array([net.classes.index(D.FAMILIES[r[1]]) for r in rows])
    top, _ = net.infer_np(X)
    assert np.mean(top == y) >= 0.85, np.mean(top == y)


def test_smoke_chip_recordings(net):
    """autodetect's ideal_recordings() (equal to the chip's own recordings,
    test_autodetect) at v4's 127 edges, clean: right family on >= 80%."""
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
    assert n >= 25 and ok / n >= 0.80, (ok, n)


# ----- the on-chip recogniser (v5 stage 3.4: 32..128-run windows, RAM image) -----

def _chip_windows():
    """(L, N runs) windows, N = 128 and every N in 32..127: generated (every
    source, rates from 7 to 30,000 ticks, glitches) and corner cases (wraps,
    0-length, constant)."""
    out = []
    srcs = D.SINGLE + D.NEG3
    for i, src in enumerate(srcs):
        b = D.base(src, PYTEST_SEED + 400 + i, "uniform")
        rng = random.Random(PYTEST_SEED + 400 + i)
        for _ in range(3):
            w = D.augment(b, rng, nmax=128, nmin=128, aug=1)
            if w is not None and len(w) - 2 >= 128:
                out.append((w[0] & 1, w[2:130]))
    for n in range(32, 128):
        for i in (n % len(srcs), (7 * n + 3) % len(srcs)):
            b = D.base(srcs[i], PYTEST_SEED + 600 + n, "uniform")
            rng = random.Random(PYTEST_SEED + 600 + 1000 * i + n)
            w = D.augment(b, rng, nmax=n, nmin=n, aug=3)
            if w is not None and len(w) - 2 >= n:
                out.append((w[0] & 1, w[2:2 + n]))
    rng = random.Random(PYTEST_SEED + 500)
    out += [(1, [rng.randint(0, 65535) for _ in range(128)]) for _ in range(20)]
    out += [(rng.randint(0, 1), [rng.randint(0, 65535) for _ in range(n)]) for n in range(32, 128)]
    for n in (32, 33, 47, 48, 63, 64, 95, 127, 128):
        out += [(0, [65535] * n), (1, [0] * n), (0, [4, 65535] * (n // 2) + [7] * (n & 1)),
                (1, [6] * (n - 1) + [65000])]
    return out


def test_chip_features_equal_reference():
    """onchip.extract (the firmware's passes, reciprocal normalisation) is
    features.extract for every N in 32..128, bit for bit."""
    from pemu.nn import onchip as O
    ws = _chip_windows()
    assert len(ws) >= 250 and {len(r) for _, r in ws} == set(range(32, 129))
    for L, r in ws:
        assert O.extract(L, r) == F.extract(F.words_from(L, r), ext=True, unit=True)
    assert O.extract(1, [100] * 128)[31] == 32 and O.extract(1, [100] * 41)[31] == 10
    assert all(O.recip(n)[1] == F.RECIP[(n >> (O.recip(n)[0] - 4)) - 16] for n in range(16, 129))


def test_chip_capture_rule():
    """onchip.capture: close at 128 runs, or at a 65,536-tick gap once >= N_MIN
    runs are stored; with fewer, the gap run is kept mod 2^16; abandon after
    16 timeouts; a capture that runs out short gives no window."""
    from pemu.nn import onchip as O

    def burst(t, n, d=100):
        for _ in range(n):
            t.append(t[-1] + d)
    t = [0]
    burst(t, 40)
    t.append(t[-1] + 70000)
    burst(t, 20)
    t.append(t[-1] + 70000)
    burst(t, 20)
    t.append(t[-1] + 70000 * 20)
    burst(t, 140)
    ws = O.capture(0, t, 32, 6)
    assert [len(w[2]) - 2 for w in ws] == [40, 41, 128]
    assert ws[0][2][0] == 1 and ws[1][2][0] == 0 and ws[1][2][2 + 20] == 70000 & 0xFFFF
    assert ws[1][:2] == (t[41], t[82])
    t = [0]
    burst(t, 10)
    t.append(t[-1] + (1 << 16) * 17)
    burst(t, 50)
    ws = O.capture(1, t, 32, 5)
    assert ws[0] is None and len(ws[1][2]) - 2 == 50 and ws[1][2][0] == 1
    assert [len(w[2]) - 2 for w in O.capture(1, t, 48, 5)[1:]] == [50]
    assert O.capture(0, [0, 100, 200], 32) == []


def test_chip_image_and_inference():
    """The packed RAM image holds the shipped model, and inference from it
    (int32 logits) equals IntMLP on every test window."""
    from pemu.nn import onchip as O
    chip = O.net_of()
    ram = O.load_ram()
    assert len(ram) == O.FEAT == 0x310 and all(0 <= v <= 0xFFFF for v in ram)
    p = O.params(ram)
    assert (p["S1"], p["S_out"], p["K"], p["version"]) == (chip.layers[0][2], chip.S_out, 5, 2)
    assert p["thresholds"] == p["t"] | p["t_short"] << 8
    W1, b1, _ = chip.layers[0]
    assert O._bias(ram, 0) == b1[0] and O._bias(ram, O.OUT_BASE) == chip.layers[1][1][0]
    assert O._s8(ram[2] & 0xFF) == W1[0][0] and ram[2 + 41] >> 8 == 0      # pad byte
    for L, r in _chip_windows():
        f = O.extract(L, r)
        c, mg, z = O.infer(ram, f)
        assert (c, mg) == chip.infer(f) and z == chip.logits(f)
    ts = [0]
    for x in [100, 200] * 64:
        ts.append((ts[-1] + x) & 0xFFFF)
    word, det = O.recognise(ram, [(1, ts)] * 2 + [(1, ts[:41])] + [None] * 2)
    assert (word >> 8) & 7 == 5 and det[3] is None and det[2]["n"] == 40
    assert O.runs_from_stamps(ts) == [100, 200] * 64
    r2 = O.pack(chip, 200, 7)
    assert O.window_answer(r2, 0, 100, 128) is None and O.window_answer(r2, 0, 100, 127) == 0


def test_chip_artefacts_match_package():
    """recogniser.hex/.bin/.json are one image, made from the model in the json."""
    import json
    from pemu.nn import onchip as O
    ram = O.load_ram()
    raw = open(O.ART_BIN, "rb").read()
    assert [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)] == ram
    d = json.load(open(O.ART_JSON))
    assert d["words"] == ram and O.pack(O.net_of(), d["threshold"], d["threshold_short"], d["snapshots"]) == ram
    assert d["layout_version"] == 2 and d["window_runs_min"] == O.N_MIN
    assert O.net_of().weight_bytes() <= 1536


def test_chip_vectors_reproduce():
    """recogniser_vectors.json (the firmware's test vectors) is what onchip.py
    computes from the shipped image, and IntMLP agrees on every logit."""
    import json
    from pemu.nn import onchip as O
    ram, chip = O.load_ram(), O.net_of()
    d = json.load(open(O.ART_VECTORS))
    for v in d["windows"]:
        f = O.extract(v["L"], O.runs_from_stamps(v["stamps"]))
        assert f == v["features"] and O.hidden(ram, f) == v["hidden"]
        assert list(O.infer(ram, f)) == [v["cls"], v["margin"], v["logits"]] and chip.logits(f) == v["logits"]
        assert v["answer"] == O.window_answer(ram, v["cls"], v["margin"], v["n"]) and len(v["stamps"]) == v["n"] + 1
    assert O.recognise(ram, [(v["L"], v["stamps"]) for v in d["windows"][:5]])[0] == d["vote_first5"]
    assert {v["n"] == 128 for v in d["windows"]} == {True, False}


def test_chip_vote_rule():
    from pemu.nn import onchip as O
    # round 7's L1 rule (6 Dec; was a majority of all K): every answering
    # window agrees and at least 2 answer; abstentions do not count against
    assert O.vote([0, 0, 0, 2, 2]) == (None, 3)          # majority, but a window disagrees
    assert O.vote([0, 0, None, None, None]) == (0, 2)    # two agree, three abstain
    assert O.vote([0, None, None, None, None]) == (None, 1)
    assert O.vote([5]) == (5, 1) and O.vote([None]) == (None, 0)      # round 9 (V9): 1 is enough when no window is not sure
    assert O.vote([5, O.ABANDONED, O.ABANDONED, O.ABANDONED, O.ABANDONED]) == (5, 1)
    assert O.vote([5, None, O.ABANDONED, O.ABANDONED, O.ABANDONED]) == (None, 1)
    assert O.vote_r8([5, O.ABANDONED, O.ABANDONED, O.ABANDONED, O.ABANDONED]) == (None, 1)
    assert O.result_word(None, 2, 5) == 7 | 2 << 4 | 5 << 8


def test_aug4_windows():
    """Round 4's aug 4 gives full windows for every documented-rate source."""
    for src in D.DOC_US:
        b = D.base(src, PYTEST_SEED)
        rng = random.Random(1)
        got = [D.augment(b, rng, aug=4, nfix=rng.randint(48, 128)) for _ in range(8)]
        assert sum(w is not None and len(w) - 2 >= 48 for w in got) >= 6, src
        assert all(7 <= D.doc_ticks(src, rng) for _ in range(20))


def test_pruned_inputs_model():
    """A model on a column subset (round 4's 64-20-7) infers the same one by one and in batch."""
    rng = np.random.default_rng(4)
    cols = sorted(rng.choice(83, 64, replace=False).tolist())
    d = dict(classes=D.FAMILIES, features=64, blocks=["base", "pair", "unit"], cols=cols, S_out=2,
             layers=[dict(W=rng.integers(-128, 128, (20, 64)).tolist(), b=rng.integers(-999, 999, 20).tolist(), S=6),
                     dict(W=rng.integers(-128, 128, (7, 20)).tolist(), b=[0] * 7, S=0)])
    net = M.IntMLP(d)
    assert net.weight_bytes() == 1530
    X = rng.integers(0, 256, (50, 83))
    c, m = net.infer_np(X)
    for i in range(50):
        assert net.infer([int(X[i, k]) for k in cols]) == (c[i], m[i])


def test_neg5_sources():
    """Round 5's generators (NEG5: UNKNOWN; servo, pwm_sweep: PERIODIC) give
    full aug-4 windows, and the earlier source lists (seeds, vectors) are
    unchanged by them."""
    assert len(D.SINGLE) == 35 and len(D.TRAIN_SOURCES) == 28
    assert not set(D.NEG5 + D.PER5) & set(D.SINGLE)
    assert list(D.SOURCES).index("grid_noise") == 37
    for src in D.NEG5 + D.PER5:
        assert D.SOURCES[src][1] == ("PERIODIC" if src in D.PER5 else "UNKNOWN")
        b = D.base(src, PYTEST_SEED)
        rng = random.Random(1)
        got = [D.augment(b, rng, aug=4, nfix=rng.randint(48, 128)) for _ in range(8)]
        assert sum(w is not None and len(w) - 2 >= 48 for w in got) >= 6, src


def _sal_varints(runs):
    out = bytearray()
    for n in runs:
        v = int(n) - 1
        if v < 0x40:
            out.append(v)
            continue
        groups = []
        while v >= 0x40:
            groups.append(v & 0x7F)
            v >>= 7
        out.append(0x40 | v)
        for i, g in enumerate(reversed(groups)):
            out.append(g | (0x80 if i < len(groups) - 1 else 0))
    return bytes(out)


def _sal_file(path, ver, chunks, rate=1e6):
    """A .sal with one digital channel: chunks = [(start level, runs)]."""
    import json as _json
    import struct
    import zipfile
    b = bytearray(b"<SALEAE>" + struct.pack("<ii", ver, 100) + b"\x01" + struct.pack("<d", rate) +
                  struct.pack("<Q", 0) + struct.pack("<d", 0.5) + b"\x00\x00" + struct.pack("<Q", len(chunks)))
    pos = 0
    for lvl, runs in chunks:
        data = _sal_varints(runs)
        end = pos + int(sum(runs))
        if ver == 1:
            b += struct.pack("<6Q", pos, end, end - pos, int(rate), 1, len(data)) + data
            b += struct.pack("<Q", 1) + struct.pack("<QQI", 0, 0, lvl)
        else:
            b += struct.pack("<QQ", pos, end) + struct.pack("<H", lvl) + struct.pack("<Q", len(data)) + data
        pos = end
    meta = {"version": 15, "data": {"rowsSettings": [{"index": 0, "type": "Digital", "name": "TX"}],
                                    "analyzers": [{"type": "Async Serial", "settings": [
                                        {"title": "Input Channel", "setting": {"type": "Channel", "value": 0}}]}]},
            "binData": [{"type": "Digital", "index": 0, "file": "./digital-0.bin"}]}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("meta.json", _json.dumps(meta))
        z.writestr("digital-0.bin", bytes(b))


def test_capture_readers(tmp_path):
    """captures.py (round 6): every reader gives the same edges for the same
    signal (levels 0/1, a known edge list), from files written here."""
    import struct
    import zipfile
    from pemu.nn import captures as C
    rate = 1e6
    edges = np.array([10, 13, 100, 301, 900, 5000])             # samples at 1 MHz
    lvl0 = 1
    secs = edges / rate

    def same(cap, ch=0):
        l0, e = cap.edges[ch]
        assert l0 == lvl0, cap
        assert len(e) == len(edges) and np.allclose(e / cap.rate, secs, atol=0.5 / rate), (cap, e)

    # VCD (sigrok style)
    t = "$timescale 1 us $end\n$scope module x $end\n$var wire 1 ! TX $end\n$upscope $end\n$enddefinitions $end\n#0 1!\n"
    lv = lvl0
    for x in edges:
        lv ^= 1
        t += f"#{x} {lv}!\n"
    (tmp_path / "a.vcd").write_text(t)
    same(C.read(str(tmp_path / "a.vcd")))
    # CSV: Logic 2 and Logic 1 styles (one row per change)
    for hdr, sep in (("Time [s],Channel 0", ","), ("Time[s], Channel 0", ", ")):
        lines, lv = [hdr, f"0.000000000{sep}{lvl0}"], lvl0
        for s in secs:
            lv ^= 1
            lines.append(f"{s:.9f}{sep}{lv}")
        (tmp_path / "a.csv").write_text("\n".join(lines) + "\n")
        same(C.read(str(tmp_path / "a.csv")))
    # sigrok CSV: per-sample rows, samplerate in a comment
    lv = np.full(5200, lvl0, np.int8)
    for x in edges:
        lv[x:] ^= 1
    (tmp_path / "s.csv").write_text("; CSV generated by libsigrok\n; Samplerate: 1 MHz\nlogic\n" +
                                    "\n".join(str(v) for v in lv) + "\n")
    same(C.read(str(tmp_path / "s.csv")))
    # DSView .dsl: bits LSB first, one member per probe and block
    with zipfile.ZipFile(tmp_path / "a.dsl", "w") as z:
        z.writestr("header", "[version]\nversion = 3\n[header]\nsamplerate = 1 MHz\ntotal samples = 5200\n"
                             "total blocks = 1\nprobe0 = TX\n")
        z.writestr("L-0/0", np.packbits(lv.astype(np.uint8), bitorder="little").tobytes())
    same(C.read(str(tmp_path / "a.dsl")))
    # Saleae binary export, versions 0 and 1
    b0 = (b"<SALEAE>" + struct.pack("<ii", 0, 0) + struct.pack("<IddQ", lvl0, 0.0, 0.006, len(secs)) +
          secs.astype("<f8").tobytes())
    b1 = (b"<SALEAE>" + struct.pack("<iiQ", 1, 0, 1) + struct.pack("<IdddQ", lvl0, rate, 0.0, 0.006, len(secs)) +
          secs.astype("<f8").tobytes())
    for i, bb in enumerate((b0, b1)):
        (tmp_path / f"digital_{i}.bin").write_bytes(bb)
        same(C.read(str(tmp_path / f"digital_{i}.bin")))
    # .sal, versions 1 and 3: the runs split over chunks, one boundary inside a
    # run and one on an edge
    runs = list(np.diff(np.concatenate([[0], edges, [6000]])))   # 7 runs, levels 1 0 1 0 1 0 1
    for ver in (1, 3):
        a = runs[:2] + [runs[2] - 30]                 # chunk 0: levels 1 0 1 (last run cut)
        b_ = [30] + runs[3:5]                         # chunk 1: level 1 continues, then 0, 1
        c = runs[5:]                                  # chunk 2: starts on an edge (level 0)
        _sal_file(tmp_path / f"v{ver}.sal", ver, [(1, a), (1, b_), (0, c)])
        cap = C.read(str(tmp_path / f"v{ver}.sal"))
        same(cap)
        assert cap.names[0] == "TX" and cap.roles == [("Async Serial", {"Input Channel": 0})]
    # a chunk whose runs do not sum to its length is rejected
    _sal_file(tmp_path / "bad.sal", 3, [(1, runs)])
    raw = bytearray(zipfile.ZipFile(tmp_path / "bad.sal").read("digital-0.bin"))
    raw[0x33 + 8] += 1                                # end sample + 1
    with zipfile.ZipFile(tmp_path / "bad2.sal", "w") as z:
        z.writestr("meta.json", zipfile.ZipFile(tmp_path / "bad.sal").read("meta.json"))
        z.writestr("digital-0.bin", bytes(raw))
    with pytest.raises(ValueError):
        C.read(str(tmp_path / "bad2.sal"))
    with pytest.raises(C.Unsupported):
        C.read(str(tmp_path / "x.logicdata"))


def test_capture_readers_r7(tmp_path):
    """Round 7 readers: Digilent WaveForms CSV ('#' comments) and ALIENTEK
    .atkdl (blocks of 8 Mi samples, LSB first; a block without an edge is
    left out and continues the level)."""
    import zipfile
    from pemu.nn import captures as C
    rate = 1e6
    edges = np.array([10, 13, 100, 301, 900, 5000])
    lvl0 = 1
    # Digilent WaveForms: comment header, per-sample rows with a time column
    lv = np.full(5200, lvl0, np.int8)
    for x in edges:
        lv[x:] ^= 1
    rows = "\n".join(f"{(i - 100) / rate:.6f},{v},0" for i, v in enumerate(lv))
    (tmp_path / "d.csv").write_text("#Digilent WaveForms Logic Analyzer Acquisition\n#Sample rate: 1000000Hz\n#\n"
                                    "#Transmission 1\nTime (s),DIO 1,DIO 0\n" + rows + "\n")
    cap = C.read(str(tmp_path / "d.csv"))
    assert cap.names[0] == "DIO 1" and cap.edges[0][0] == lvl0
    assert np.allclose(np.asarray(cap.edges[0][1]) / cap.rate, edges / rate, atol=0.5 / rate)
    # .atkdl: edges in blocks 0 and 2, block 1 left out (no edge), so the
    # level carries over and the edge at the start of block 2 is kept
    blk = 8 << 20
    e2 = np.array([10, 13, 100, 2 * blk, 2 * blk + 50])
    full = np.full(3 * blk, lvl0, np.uint8)
    for x in e2:
        full[x:] ^= 1
    with zipfile.ZipFile(tmp_path / "a.atkdl", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("channel.ini", "SessionName=DL16 Plus\nSamplingFrequency=1000\n")
        z.writestr("0/channel.ini", "channel 0\n0\n%d\n" % (3 * blk) + "0,0\n" * 4)
        for k in (0, 2):
            z.writestr(f"0/0-{k}.bin", np.packbits(full[k * blk:(k + 1) * blk], bitorder="little").tobytes())
    cap = C.read(str(tmp_path / "a.atkdl"))
    assert cap.rate == 1e6 and cap.names[0] == "channel 0" and cap.edges[0][0] == lvl0
    assert list(cap.edges[0][1]) == list(e2)


def test_r7_labels():
    """r7data's additions: the cleaner of two receivers (best_of), the one
    active channel (active_one), per-file rules, and same_recording."""
    from pemu.nn import captures as C
    from pemu.nn import r7data as R
    rng = np.random.default_rng(5)
    half = 1000                                           # samples at 1 MHz: 1 ms half bits
    clean = np.cumsum(rng.choice([half, 2 * half], 300))
    noisy = np.sort(np.concatenate([clean, clean[:50] + 30]))
    cap = C.Capture(1e6, {0: "DIO 1", 1: "DIO 0"}, {0: (0, noisy), 1: (0, clean)}, "test")
    old = dict(R.SOURCES)
    try:
        R.SOURCES["t"] = dict(repo="x/y", files=".", best_of=(r"^DIO [01]$", "MANCH", 300e-6))
        assert R.label_file("t", cap) == [("single", "MANCH", (1,), "names (cleaner receiver)")]
        R.SOURCES["t"] = dict(repo="x/y", files=".", best_of=(r"^DIO 1$", "MANCH", 300e-6))
        assert R.label_file("t", cap) == []                   # the only candidate is noisy
        R.SOURCES["t"] = dict(repo="x/y", files=".", active_one=(r"^DIO [01]$", "MANCH", 100))
        assert R.label_file("t", cap) == []                   # two active channels: ambiguous
        cap1 = C.Capture(1e6, {0: "A0", 1: "A1"}, {0: (0, clean), 1: (0, clean[:3])}, "test")
        R.SOURCES["t"] = dict(repo="x/y", files=".", active_one=(r"^A[01]$", "MANCH", 100),
                              per_file=[(r"skip", dict(active_one=None))])
        assert R.label_file("t", cap1, "d/a.sr")[0][:3] == ("single", "MANCH", (0,))
        assert R.label_file("t", cap1, "d/skip.sr") == []
    finally:
        R.SOURCES.clear()
        R.SOURCES.update(old)
    iv = np.diff(clean) / 1e6
    jit = iv + rng.normal(0, 0.1e-6, len(iv))
    assert R.same_recording(iv, jit) and not R.same_recording(iv, iv[::-1]) and not R.same_recording(iv, iv[:-1])


def test_capture_chip_recordings():
    """captures.chip_recordings over a Capture: full windows, run count, and
    the data wire recorded inside the clock's windows."""
    from pemu.nn import captures as C
    rng = np.random.default_rng(3)
    e = np.cumsum(rng.integers(40, 400, 900))
    cap = C.Capture(1e6, {0: "A", 1: "B"}, {0: (1, e), 1: (0, e[::3] + 7)}, "test")
    r = C.chip_recordings(cap, "pair", [0, 1], 128, 5, "auto", 48)
    assert len(r[0]) == 5 and all(w is not None and len(w) - 2 == 128 for w in r[0])
    assert r[("n", 0)] > 128 * 5
    assert all(w is not None for w in r[1])


# ----- the study -----

def _fit(args):
    nfeat, hidden, ir_rows, out = args
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from pemu.nn import train as T
    X, y, _, _ = T.dataset(D.TRAIN_SOURCES, 200, 15, T.TRAIN_SEED, "train")
    if ir_rows is not None:
        Xi, yi = ir_rows
        X = np.concatenate([X] + [Xi] * IR_REPEAT)
        y = np.concatenate([y] + [yi] * IR_REPEAT)
    X = X[:, :nfeat]
    p = T.train(X, y, len(D.FAMILIES), hidden=hidden, log=lambda *a: None)
    net = T.export(p, D.FAMILIES, ["base"] if nfeat == 32 else ["base", "pair"], dict(train_seed=T.TRAIN_SEED, hidden=list(hidden),
                                              ir_train=ir_rows is not None))
    net.save(out)
    return out


def _name(nfeat, hidden):
    return "-".join(str(v) for v in (nfeat,) + tuple(hidden) + (len(D.FAMILIES),))


def study(root, irroot=None):
    from concurrent.futures import ProcessPoolExecutor
    from pemu.nn import evaluate as E
    from pemu.nn import irdb as I
    from pemu.nn import sigrok_dumps as S
    from pemu.nn import train as T
    S.PER_DIR, S.WINDOWS = PER_DIR, WINDOWS
    os.environ["OMP_NUM_THREADS"] = "1"
    T.dataset(D.TRAIN_SOURCES, 200, 15, T.TRAIN_SEED, "train")     # build the cache once
    out_dir = os.path.join(T.CACHE, "sweep")
    os.makedirs(out_dir, exist_ok=True)
    ir = I.dataset(irroot)[0] if irroot else []
    ir_val = [(w, f) for _, f, w, sp in ir if sp == "VAL"]
    ir_tr = [(w, f) for _, f, w, sp in ir if sp == "TRAIN"]
    ir_rows = (np.array([F.extract(w, ext=True) for w, _ in ir_tr], dtype=np.uint8),
               np.array([D.FAMILIES.index(f) for _, f in ir_tr])) if ir_tr else None
    jobs = [(nf, h, None, os.path.join(out_dir, _name(nf, h) + ".json")) for nf, h in GRID]
    with ProcessPoolExecutor(4) as ex:
        list(ex.map(_fit, [j for j in jobs if not os.path.exists(j[3])]))
    cache = {c: E.real_cache(root, c) for c in ("auto", 0)}
    sim_u = E.sim_rows(D.SINGLE, SIM_BASE, SIM_AUG, SIM_SEED, mode="uniform")
    sim_b = E.sim_rows(D.SINGLE, SIM_BASE, SIM_AUG, SIM_SEED)
    sim_127 = E.sim_rows(D.SINGLE, SIM_BASE, SIM_AUG, SIM_SEED, nmax=127, mode="uniform")

    def evaluate(path):
        net = M.IntMLP.load(path)
        r = dict(name=_name(net.nfeat, tuple(net.meta["hidden"])), net=net, macs=net.macs(),
                 bytes=net.weight_bytes())
        su = E.simulated(net, sim_u)
        held = np.isin(su["src"], D.HELD_OUT)
        r.update(sim=su["acc"], sim_held=float(np.mean((su["pred"] == su["y"])[held])),
                 sim_mix=E.simulated(net, sim_b)["acc"], sim127=E.simulated(net, sim_127)["acc"],
                 sim_conf=su["confusion"])
        for c in ("auto", 0):
            rows = E.real(net, cache[c])
            for part in ("VAL", "TEST"):
                sel = [x for x in rows if split(x[2]) == part]
                r[(c, part)] = E.summarise_real(sel, net.classes, MARGIN_MIN)
                r[(c, part, "rows")] = sel
        if ir_val:
            X = np.array([net.features(w) for w, _ in ir_val])
            p, _ = net.infer_np(X)
            t = np.array([net.classes.index(f) for _, f in ir_val])
            r["ir"] = float(np.mean(p == t))
            r["ir_per"] = {f: float(np.mean(p[t == net.classes.index(f)] == net.classes.index(f)))
                           for f in ("PULSE", "MANCH") if np.any(t == net.classes.index(f))}
        return r

    res = [evaluate(j[3]) for j in jobs]
    print(f"\nsweep ({len(res)} runs; real = scored recordings, CLKDIV auto; "
          f"neg = negatives rejected):")
    print(f"{'model':14s}{'bytes':>6s}{'MACs':>6s}{'us@50M':>7s}{'sim':>7s}{'held':>6s}{'mix':>6s}"
          f"{'127':>6s}{'VAL':>7s}{'TEST':>7s}{'TESTm':>7s}{'T div0':>7s}{'neg':>6s}{'IRval':>7s}")
    for r in res:
        print(f"{r['name']:14s}{r['bytes']:6d}{r['macs']:6d}{r['macs'] / 50:7.1f}{r['sim']:7.3f}"
              f"{r['sim_held']:6.3f}{r['sim_mix']:6.3f}{r['sim127']:6.3f}"
              f"{r[('auto', 'VAL')]['acc']:7.3f}{r[('auto', 'TEST')]['acc']:7.3f}"
              f"{r[('auto', 'TEST')]['macro']:7.3f}{r[(0, 'TEST')]['acc']:7.3f}"
              f"{r[('auto', 'TEST')]['neg_ok']:6.3f}{r.get('ir', float('nan')):7.3f}")
    best = max(r[("auto", "VAL")]["acc"] for r in res)
    win = min((r for r in res if r[("auto", "VAL")]["acc"] >= best - SELECT_TOL),
              key=lambda r: (r["macs"], -r[("auto", "VAL")]["acc"]))
    print(f"\nwinner (smallest within {SELECT_TOL:.0%} of the best VAL {best:.3f}): {win['name']}")
    shutil.copy(os.path.join(out_dir, win["name"] + ".json"), M.WEIGHTS)
    net = win["net"]
    print(E.table(win["sim_conf"], D.FAMILIES, net.classes, "simulated confusion (uniform data):"))
    for part in ("VAL", "TEST"):
        sm = win[("auto", part)]
        print(f"\nreal {part}: accuracy {sm['acc']:.4f} (n={sm['n']}), per-family mean {sm['macro']:.4f}")
        print("  " + ", ".join(f"{f} {a:.3f} ({n})" for f, (a, n) in sm["per"].items()))
        print(E.table(sm["confusion"], sm["fams"], sm["labels_p"], "  confusion:"))
        print(f"  negatives rejected: {sm['neg_ok']:.3f} of {sm['neg_n']}")
        print("  calibration (margin band: n, accuracy): " + ", ".join(
            f"[{lo},{hi}) {n} {a:.2f}" for lo, hi, n, a in E.calibration(win[("auto", part, "rows")])))
    allrows = win[("auto", "VAL", "rows")] + win[("auto", "TEST", "rows")]
    sm = E.summarise_real(allrows, net.classes, MARGIN_MIN)
    print("  other protocols (not scored; ? = margin < MARGIN_MIN):")
    for k, c in sorted(sm["other"].items()):
        print(f"    {k}: {dict(c.most_common(4))}")
    pr = E.simulated_pairs(net, PAIR_BASE, PAIR_SEED)
    print("\nsimulated two-wire buses -> BUS: " + ", ".join(
        f"{s} {pr[(s, True)]}/{pr[(s, True)] + pr[(s, False)]}" for s in ["i2c_scl", "spi_sck", "ps2_clk"]))
    if ir_rows is not None:
        path = os.path.join(out_dir, win["name"] + "_ir.json")
        if not os.path.exists(path):
            _fit((net.nfeat, tuple(net.meta["hidden"]), ir_rows, path))
        ri = evaluate(path)
        print(f"\nIR ablation ({win['name']} + IRDB-TRAIN x{IR_REPEAT}, {len(ir_tr)} recordings): "
              f"IRDB-VAL {win.get('ir', 0):.3f} -> {ri['ir']:.3f} "
              f"(per family {win.get('ir_per')} -> {ri['ir_per']}); sigrok TEST "
              f"{win[('auto', 'TEST')]['acc']:.3f} -> {ri[('auto', 'TEST')]['acc']:.3f}; "
              f"sim {win['sim']:.3f} -> {ri['sim']:.3f}")
    ga = win["sim"] >= GATE_SIM
    gb = win[("auto", "TEST")]["acc"] >= GATE_REAL
    print(f"\nGATE (a) simulated >= {GATE_SIM:.0%}: {'PASS' if ga else 'FAIL'} ({win['sim']:.4f})")
    print(f"GATE (b) real TEST >= {GATE_REAL:.0%}: {'PASS' if gb else 'FAIL'} "
          f"({win[('auto', 'TEST')]['acc']:.4f})")


def _fit2(args):
    blocks, hidden, aug, out = args
    from pemu.nn import train as T
    X, y, _, _ = T.dataset(D.TRAIN_SOURCES, 200, 15, T.TRAIN_SEED, "train", aug=aug)
    bl = blocks.split(",")
    X = X[:, sum((F.BLOCKS[b] for b in bl), [])]
    p = T.train(X, y, len(D.FAMILIES), hidden=hidden, log=lambda *a: None)
    T.export(p, D.FAMILIES, bl, dict(train_seed=T.TRAIN_SEED, hidden=list(hidden),
                                     aug=aug)).save(out)
    return out


def round2(root, irroot=None):
    from concurrent.futures import ProcessPoolExecutor
    from pemu.nn import evaluate as E
    from pemu.nn import irdb as I
    from pemu.nn import sigrok_dumps as S
    from pemu.nn import train as T
    S.PER_DIR, S.WINDOWS = PER_DIR, WINDOWS
    os.environ["OMP_NUM_THREADS"] = "1"
    for aug in (1, 2):
        T.dataset(D.TRAIN_SOURCES, 200, 15, T.TRAIN_SEED, "train", aug=aug)
    out_dir = os.path.join(T.CACHE, "round2")
    os.makedirs(out_dir, exist_ok=True)
    name = lambda b, h, a: f"A{a}_{b.replace(',', '+')}_{'-'.join(map(str, h))}"
    jobs = [(b, h, a, os.path.join(out_dir, name(b, h, a) + ".json")) for a in (1, 2) for b, h in R2_GRID]
    with ProcessPoolExecutor(4) as ex:
        list(ex.map(_fit2, [j for j in jobs if not os.path.exists(j[3])]))
    cache = E.real_cache(root, "auto")
    rules = E.rules_cache(cache)
    ir = [(w, f) for _, f, w, sp in I.dataset(irroot)[0] if sp == "VAL"] if irroot else []
    sim = E.sim_rows(D.SINGLE, SIM_BASE, SIM_AUG, SIM_SEED, mode="uniform")
    Xs = np.array([r[0] for r in sim], dtype=np.int64)
    ys = np.array([r[1] for r in sim])

    def parts(rows):
        return ([r for r in rows if split(r["rel"]) == "VAL"],
                [r for r in rows if split(r["rel"]) == "TEST"])

    variants = []                       # (label, net or None, hybrid)
    variants.append(("rules only (baseline)", None, "rules"))
    variants.append(("A0 round-1 64-16-16-7", M.IntMLP.load(os.path.join(T.CACHE, "sweep", "64-16-16-7.json")), False))
    variants.append(("A0s round-1 32-16-7", M.IntMLP.load(os.path.join(T.CACHE, "sweep", "32-16-7.json")), False))
    for b, h, a, path in jobs:
        variants.append((f"A{a} {b} {'-'.join(map(str, (len(sum((F.BLOCKS[x] for x in b.split(',')), [])),) + h + (7,)))}",
                         M.IntMLP.load(path), False))
        variants[-1][1].meta["path"] = path
    final = os.environ.get("R2_FINAL") == "1"      # TEST is shown only in the final run
    results = []
    for label, net, hyb in variants:
        rows = E.rows2(net, cache, rules)
        val, test = parts(rows)
        if hyb == "rules":
            mv = E.score(val, rules_only=True)
            mt = E.score(test, rules_only=True) if final else E.score([], 0)
            results.append(dict(label=label, net=None, t=None, tc=None, val=mv, test=mt, hybrid=False))
            continue
        res = [(False,) + E.choose(val, False)]
        if label.startswith("A2") or label.startswith("A1"):
            res.append((True,) + E.choose(val, True))
        for h2, t, tc, mv in res:
            mt = E.score(test, t, tc, h2) if final else E.score([], 0)
            r = dict(label=label + (" + rules (A3)" if h2 else ""), net=net, t=t, tc=tc, val=mv,
                     test=mt, hybrid=h2)
            r["sim"] = float(np.mean(net.infer_np(Xs)[0] == ys))
            r["bytes"], r["macs"] = net.weight_bytes(), net.macs()
            if ir:
                p, _ = net.infer_np([net.features(w) for w, _ in ir])
                r["ir"] = float(np.mean([net.classes[i] == f for i, (_, f) in zip(p, ir)]))
            results.append(r)

    # selection on VAL only (ROUND2.md): within budget, coverage at VAL AwA >= target
    cand = [r for r in results if r["net"] is not None and r["bytes"] <= R2_MAX_BYTES]
    win = max(cand, key=lambda r: (r["val"]["awa"] >= R2_TARGET_AWA,
                                   r["val"]["cov"] if r["val"]["awa"] >= R2_TARGET_AWA else r["val"]["awa"],
                                   -r["macs"]))
    print(f"\nround 2 (VAL selects; TEST printed after the choice is fixed). AwA = accuracy when "
          f"answering, cov = coverage, all = overall; neg = negatives rejected")
    print(f"{'variant':38s}{'B':>5s}{'MACs':>5s}{'t/tc':>7s}{'sim':>6s}{'IRval':>6s} | "
          f"{'VAL AwA':>7s}{'cov':>5s}{'all':>5s}{'neg':>5s} | {'TEST AwA':>8s}{'cov':>5s}{'all':>5s}{'neg':>5s}")
    for r in results:
        v, t = r["val"], r["test"]
        tt = "-" if r["t"] is None else f"{r['t']}" + (f"/{r['tc']}" if r["tc"] is not None else "")
        print(f"{r['label'][:38]:38s}{r.get('bytes', 0):5d}{r.get('macs', 0):5d}{tt:>7s}"
              f"{r.get('sim', float('nan')):6.3f}{r.get('ir', float('nan')):6.3f} | "
              f"{v['awa']:7.3f}{v['cov']:5.2f}{v['overall']:5.2f}{v['neg']:5.2f} | "
              f"{t['awa']:8.3f}{t['cov']:5.2f}{t['overall']:5.2f}{t['neg']:5.2f}")
    print(f"\nVAL n={results[0]['val']['n']} (+{results[0]['val']['neg_n']} negatives), "
          f"TEST n={results[0]['test']['n']} (+{results[0]['test']['neg_n']} negatives)")
    print(f"winner: {win['label']} (t={win['t']}, tc={win['tc']})")
    if not final:
        print("(VAL only: set R2_FINAL=1 for the one TEST run)")
        return
    t = win["test"]
    print("TEST per family (n, answered, correct): " + ", ".join(f"{f} {v}" for f, v in sorted(t["per"].items())))
    print("TEST degenerate recordings per family: " + str(dict(t["degen"])))
    fams = sorted({f for f, _ in t["conf"]})
    cols = [c for c in D.FAMILIES + ["BUS", "abstain"] if any(k[1] == c for k in t["conf"])]
    print("TEST confusion (rows truth):\n" + " " * 9 + "".join(f"{c[:8]:>9s}" for c in cols))
    for f in fams:
        print(f"{f[:8]:9s}" + "".join(f"{t['conf'][(f, c)]:9d}" for c in cols))
    # secondary operating point (refinement made after seeing VAL, before
    # TEST): thresholds chosen on VAL for AwA >= 95% AND negatives >= 80%
    vrows = [r for r in E.rows2(win["net"], cache, rules) if split(r["rel"]) == "VAL"]
    trows = [r for r in E.rows2(win["net"], cache, rules) if split(r["rel"]) == "TEST"]
    for hyb in (False, True):
        t2, tc2, mv2 = E.choose(vrows, hyb, R2_TARGET_AWA, R2_GATE_NEG)
        m2 = E.score(trows, t2, tc2, hyb)
        print(f"secondary ({'hybrid' if hyb else 'NN'}, t={t2}, tc={tc2}): VAL AwA {mv2['awa']:.3f} cov "
              f"{mv2['cov']:.2f} neg {mv2['neg']:.2f} | TEST AwA {m2['awa']:.3f} cov {m2['cov']:.2f} "
              f"all {m2['overall']:.2f} neg {m2['neg']:.2f}")
    g = [t["awa"] >= R2_GATE_AWA, t["cov"] >= R2_GATE_COV, t["neg"] >= R2_GATE_NEG,
         win["sim"] >= R2_GATE_SIM, win["bytes"] <= R2_MAX_BYTES]
    print(f"\nROUND-2 GATE: AwA {t['awa']:.3f} >= {R2_GATE_AWA} {g[0]}; coverage {t['cov']:.3f} >= "
          f"{R2_GATE_COV} {g[1]}; negatives {t['neg']:.3f} >= {R2_GATE_NEG} {g[2]}; sim {win['sim']:.3f} >= "
          f"{R2_GATE_SIM} {g[3]}; bytes {win['bytes']} <= {R2_MAX_BYTES} {g[4]} -> {'PASS' if all(g) else 'FAIL'}")
    if "path" in win["net"].meta:
        net = M.IntMLP.load(win["net"].meta["path"])
        net.meta.update(threshold=win["t"], threshold_confirmed=win["tc"], hybrid=win["hybrid"])
        net.save(M.WEIGHTS)


if __name__ == "__main__":
    if sys.argv[1] == "round2":
        round2(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        study(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
