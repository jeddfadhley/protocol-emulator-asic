"""The on-chip recogniser (docs/v5-stage-designs.md, stage 3.4): the bit-exact
reference the firmware is tested against. Integers only; every step is one
the engine + shared multiplier (pe_mac) can do.

Window: 129 edge time-stamps (16-bit TIME at the engine's CLKDIV), differenced
in place into N = 128 runs (mod 2^16, as record.pasm). L = the line level after
the first stored edge (the firmware reads the pin once at that edge). Run j
is at level L ^ (j & 1).

Features: exactly features.extract(words, ext=True, unit=True) at N = 128
(checked in sw/tests/test_nn.py). At N = 128: k = msb(N) = 7, R = RECIP[0] =
512, so scale(c, s) = (c * 512) >> (8 - s) = c << (1 + s) (s >= -1) and
f[o+18] = RSUM >> 2: normalisation is a shift; f[31] = 128 >> 2 = 32.
Firmware notes (all exact, see the helpers below):
  - LOG (lg8) takes 16 bits. A wider value x (SH, SL: up to 23 bits; the
    period sums r[j-1] + r[j]: 17 bits) is shifted right s times until it
    is < 2^16; lg8(x) = lg8(x >> s) + 8 s (the top 4 bits survive).
  - lg4 = LGQ >> 1.
  - Pass 1 threshold th = max(2, 128 >> 4) = 8; E always exists (128 runs
    in 16 octave bins).
  - U = Su // Cu (Su <= 23 bits, 1 <= Cu <= 128) and Q = min(65535,
    2^20 // U): serial shift-subtract divisions. Cu >= 1 always.
  - r >= 16 U: when U >= 4096 no 16-bit run reaches it (skip the compare).
  - x = (r * Q) >> 16: one unsigned MUL (UA = UB = 1), mget acc[31:16].
Inference (pe_mac, per neuron): BIAS (acc <- int32 {RAM[PA+1], RAM[PA]}),
RUN n with A8 (two signed int8 weights per word, low byte first) against
the feature/hidden words (one unsigned value per word, UB = 1), then
  hidden: RES with S = S1 and CLAMP8: clamp(acc >> S1, 0, 255)
  output: the int32 logit z (mget acc[15:0], acc[31:16]), stored as two
          words over the feature area (free once the hidden layer is done).
          Logits do NOT fit 16 bits (up to 42,432 seen on training windows;
          worst case 155,785), so int16 saturation would not be exact.
          margin = min(255, (z1 - z2) >> S_out). The MAC forms a - b of two
          stored logits exactly: BIAS from a's two words (acc <- z_a), MULA
          -1, MACC b_lo (UB = 1), MULA -65536 (17-bit signed), MACC b_hi
          (signed); the sign is acc[39:32]; RES with S = S_out and CLAMP8 on
          z1 - z2 is the margin.
  class = the first maximum; second = the largest other (first on ties).
A window answers its class if class != UNKNOWN and margin >= t; the wire's
answer is the class with more than half of the K windows' votes (abstentions
count against), otherwise "not sure".

RAM image (words; host loads 0x000-0x30F):
  0x000 + 44 n   hidden neuron n (n = 0..15): bias_lo, bias_hi, then 42
                 words of int8 weights (83 + one 0 pad), two per word
  0x2C0 + 10 c   output neuron c (c = 0..6): bias_lo, bias_hi, 8 words
                 (16 weights)
  0x306 PARAMS   S1, S_out, t, K, UNKNOWN index, classes, features, hidden,
                 layout version, checksum (16-bit sum of 0x000-0x30E)
  0x310 FEAT     83 counters -> 83 features (net input order)
  0x363 HID      16 hidden values
  0x310 LOGIT    after the hidden layer: 7 int32 logits (lo, hi), over FEAT
  0x373 VOTES    up to 7 words: the K window answers (class, 7 = none)
  0x37A SCRATCH  5 words
  0x37F TS       129 time-stamps -> 128 runs (0x37F..0x3FE; 0x3FF spare)
"""

import json
import os

from . import features as F
from .model import IntMLP

N_WIN = 128
LAYOUT_VERSION = 1
MODEL, PARAMS, FEAT, HID, VOTES, SCRATCH, TS = 0x000, 0x306, 0x310, 0x363, 0x373, 0x37A, 0x37F
LOGIT = FEAT
NIN, NHID, NOUT = 83, 16, 7
HROW = 2 + (NIN + 1) // 2           # 44 words per hidden neuron
OROW = 2 + (NHID + 1) // 2          # 10 words per output neuron
OUT_BASE = MODEL + NHID * HROW      # 0x2C0
PARAM_NAMES = ["S1", "S_out", "t", "K", "unknown", "classes", "features", "hidden", "version", "checksum"]
NO_ANSWER = 7                       # class field of a "not sure" result word
DIR = os.path.dirname(os.path.abspath(__file__))
ART_JSON = os.path.join(DIR, "recogniser.json")
ART_HEX = os.path.join(DIR, "recogniser.hex")
ART_BIN = os.path.join(DIR, "recogniser.bin")

assert OUT_BASE + NOUT * OROW == PARAMS == 774 and PARAMS + len(PARAM_NAMES) <= FEAT
assert FEAT + NIN == HID and HID + NHID == VOTES and VOTES + NOUT == SCRATCH and TS + N_WIN + 1 <= 0x400
assert LOGIT + 2 * NOUT <= HID


# ----- the MAC unit's primitives -----

def LOG(x):
    """pe_mac LOG: 8 * msb(x) + the 3 bits below the MSB; x is 16 bits."""
    assert 0 <= x < 1 << 16
    return F.lg8(x)


def lg8w(x):
    """lg8 of a wider unsigned value: shift into 16 bits first (exact)."""
    s = 0
    while x >= 1 << 16:
        x >>= 1
        s += 1
    return LOG(x) + 8 * s


def lg4(x):
    return LOG(x) >> 1


def divu(a, b):
    """Serial shift-subtract division (32 / 16 bits), as the firmware does it."""
    assert b > 0 and 0 <= a < 1 << 32
    q, r = 0, 0
    for i in range(31, -1, -1):
        r = (r << 1) | ((a >> i) & 1)
        q <<= 1
        if r >= b:
            r -= b
            q |= 1
    return q


def sat8(v):
    return 255 if v > 255 else (0 if v < 0 else v)


# ----- capture -----

def runs_from_stamps(ts):
    """129 time-stamps (16-bit TIME) -> 128 runs (mod 2^16)."""
    assert len(ts) == N_WIN + 1
    return [(b - a) & 0xFFFF for a, b in zip(ts, ts[1:])]


def window_of(words):
    """(L, 128 runs) from record.pasm words, or None if fewer than 128 runs
    (the chip would still be waiting: a timeout abandons that window)."""
    if len(words) - 2 < N_WIN:
        return None
    return words[0] & 1, [w & 0xFFFF for w in words[2:2 + N_WIN]]


# ----- features: five passes over the 128 stored runs -----

def extract(L, r):
    """83 uint8 features, net input order (features.BLOCKS base+pair+unit)."""
    assert len(r) == N_WIN and all(0 <= x < 1 << 16 for x in r)
    P = N_WIN
    lv = [L ^ (j & 1) for j in range(P)]
    g4 = [lg4(x) for x in r]                       # LOG per run (pass 1 stores none: recomputed)
    # pass 1: octave counters, level sums
    C = [0] * 16
    SH = SL = 0
    for j in range(P):
        C[g4[j] >> 2] += 1
        if lv[j]:
            SH += r[j]
        else:
            SL += r[j]
    E = 0
    while C[E] < 8:                                # th = max(2, 128 >> 4)
        E += 1
    # pass 2: quarter octaves inside E -> REF
    Fq = [0] * 4
    for j in range(P):
        if g4[j] >> 2 == E:
            Fq[g4[j] & 3] += 1
    need, acc, q = (C[E] + 3) >> 2, 0, 0
    while True:
        acc += Fq[q]
        if acc >= need or q == 3:
            break
        q += 1
    REF = 4 * E + q
    # pass 3
    HIST = [[0] * 12, [0] * 12]
    G = SS = 0
    SAME = [0, 0]
    PER = [0, 0]
    PAIR = [0] * 32
    bprev = 99
    for j in range(P):
        v = lv[j]
        rel = g4[j] - REF
        if rel < -2:
            G += 1
            b = 99
        else:
            b = (rel + 2) >> 1
            if b > 11:
                b = 11
            HIST[v][b] += 1
        if j >= 1 and b <= 1 and bprev <= 1:
            SS += 1
        if j >= 2:
            d = LOG(r[j]) - LOG(r[j - 2])
            if -1 <= d <= 1:
                SAME[v] += 1
        if j >= 3:
            d = lg8w(r[j - 1] + r[j]) - lg8w(r[j - 3] + r[j - 2])
            if -1 <= d <= 1:
                PER[lv[j - 1]] += 1
        if j >= 1 and b != 99 and bprev != 99:
            PAIR[(v << 4) | (F.CLS[bprev] << 2) | F.CLS[b]] += 1
        bprev = b
    # pass 4: the unit
    Su = Cu = 0
    for j in range(P):
        if REF - 1 <= g4[j] <= REF + 2:
            Su += r[j]
            Cu += 1
    U = divu(Su, Cu)
    if U < 1:
        U = 1
    Q = divu(1 << 20, U)
    if Q > 65535:
        Q = 65535
    # pass 5: runs as multiples of the unit
    MUL = [[0] * 8, [0] * 8]
    GOOD = HALF = RSUM = 0
    for j in range(P):
        v = lv[j]
        if U < 4096 and r[j] >= U << 4:
            MUL[v][7] += 1
            continue
        x = (r[j] * Q) >> 16
        n = (x + 8) >> 4
        res = x - (n << 4)
        if res < 0:
            res = -res
        MUL[v][min(max(n, 1), 8) - 1] += 1
        if n <= 8:
            GOOD += res <= 2
            HALF += res >= 6
            RSUM += res
    # normalise: scale(c, s) = c << (1 + s) at N = 128
    f = [0] * NIN
    for b in range(12):
        f[b] = sat8(HIST[1][b] << 2)
        f[12 + b] = sat8(HIST[0][b] << 2)
    f[24] = sat8(G << 5)
    f[25] = sat8(PER[1] << 2)
    f[26] = sat8(PER[0] << 2)
    f[27] = sat8(SAME[1] << 2)
    f[28] = sat8(SAME[0] << 2)
    f[29] = sat8(SS << 1)
    f[30] = sat8(128 + 2 * (lg8w(SH) - lg8w(SL)))
    f[31] = N_WIN >> 2
    for i in range(32):
        f[32 + i] = sat8(PAIR[i] << 3)
    for i in range(8):
        f[64 + i] = sat8(MUL[1][i] << 2)
        f[72 + i] = sat8(MUL[0][i] << 2)
    f[80] = sat8(GOOD << 1)
    f[81] = sat8(HALF << 3)
    f[82] = sat8(RSUM >> 2)
    return f


# ----- the RAM image -----

def _sb(v):
    return v & 0xFF


def pack(net, t, K=5):
    """The 0x000-0x30F model image (784 words) for an IntMLP 83-16-7."""
    assert net.shape() == [NIN, NHID, NOUT] and net.cols == list(range(NIN))
    (W1, b1, S1), (W2, b2, _) = net.layers
    ram = [0] * FEAT
    for base, W, b, row in ((MODEL, W1, b1, HROW), (OUT_BASE, W2, b2, OROW)):
        for n, (w, bias) in enumerate(zip(W, b)):
            a = base + n * row
            assert -(1 << 31) <= bias < 1 << 31
            ram[a], ram[a + 1] = bias & 0xFFFF, (bias >> 16) & 0xFFFF
            w = list(w) + [0] * ((row - 2) * 2 - len(w))
            for i in range(0, len(w), 2):
                ram[a + 2 + i // 2] = _sb(w[i]) | _sb(w[i + 1]) << 8
    p = [S1, net.S_out, t, K, net.classes.index("UNKNOWN"), len(net.classes), NIN, NHID, LAYOUT_VERSION]
    ram[PARAMS:PARAMS + len(p)] = p
    ram[PARAMS + len(p)] = sum(ram[:PARAMS + len(p)]) & 0xFFFF
    return ram


def _s8(byte):
    return byte - 256 if byte & 0x80 else byte


def _bias(ram, a):
    v = ram[a] | ram[a + 1] << 16
    return v - (1 << 32) if v & 0x80000000 else v


def _run(ram, a, x):
    """BIAS at a, then RUN len(x) with A8 weights from a + 2, B = x."""
    acc = _bias(ram, a)
    for i, xi in enumerate(x):
        acc += _s8((ram[a + 2 + i // 2] >> (8 * (i & 1))) & 0xFF) * xi
    assert -(1 << 39) <= acc < 1 << 39
    return acc


def params(ram):
    d = dict(zip(PARAM_NAMES, ram[PARAMS:PARAMS + len(PARAM_NAMES)]))
    assert d["checksum"] == sum(ram[:PARAMS + len(PARAM_NAMES) - 1]) & 0xFFFF
    return d


def infer(ram, f):
    """(class, margin, logits) of one window from the RAM image, as the chip."""
    p = params(ram)
    h = [sat8(_run(ram, MODEL + n * HROW, f) >> p["S1"]) for n in range(NHID)]
    z = []
    for c in range(NOUT):
        acc = _run(ram, OUT_BASE + c * OROW, h)
        assert -(1 << 31) <= acc < 1 << 31
        z.append(acc)
    top1 = 0
    for c in range(1, NOUT):
        if z[c] > z[top1]:
            top1 = c
    top2 = 1 if top1 == 0 else 0
    for c in range(NOUT):
        if c != top1 and z[c] > z[top2]:
            top2 = c
    return top1, sat8((z[top1] - z[top2]) >> p["S_out"]), z


def window_answer(ram, c, margin):
    """The window's vote: a class index, or None (abstain)."""
    p = params(ram)
    return None if c == p["unknown"] or margin < p["t"] else c


def vote(answers):
    """The wire's class (votes > K_avail / 2), or None; and its vote count."""
    best, nb = None, 0
    for c in range(NOUT):
        n = sum(a == c for a in answers)
        if n > nb:
            best, nb = c, n
    return (best, nb) if nb * 2 > len(answers) else (None, nb)


def result_word(cls, votes, windows):
    """RX FIFO word: [2:0] class (7 = not sure), [6:4] votes, [10:8] windows."""
    return (NO_ANSWER if cls is None else cls) | (votes & 7) << 4 | (windows & 7) << 8


def recognise(ram, windows):
    """The whole firmware: windows = [(L, 129 time-stamps)] (K of them, a
    None entry for a timed-out window) -> (result word, per-window detail)."""
    ans, det = [], []
    for w in windows:
        if w is None:
            ans.append(None)
            det.append(None)
            continue
        L, ts = w
        f = extract(L, runs_from_stamps(ts))
        c, mg, z = infer(ram, f)
        ans.append(window_answer(ram, c, mg))
        det.append(dict(features=f, cls=c, margin=mg, logits=z))
    cls, nv = vote(ans)
    return result_word(cls, nv, len(windows)), det


# ----- artefacts -----

def emit(net, t, K=5, path_json=ART_JSON, path_hex=ART_HEX, path_bin=ART_BIN, extra=None):
    ram = pack(net, t, K)
    (W1, b1, S1), (W2, b2, _) = net.layers
    d = dict(
        doc="PEMU v5 recogniser model image, docs/v5-stage-designs.md 3.4; reference sw/pemu/nn/onchip.py",
        layout_version=LAYOUT_VERSION, window_runs=N_WIN, classes=net.classes,
        map=dict(model=MODEL, hidden_rows=dict(base=MODEL, words_per_neuron=HROW, count=NHID),
                 output_rows=dict(base=OUT_BASE, words_per_neuron=OROW, count=NOUT),
                 params=PARAMS, param_names=PARAM_NAMES, feat=FEAT, hid=HID, logit_int32=LOGIT, votes=VOTES,
                 scratch=SCRATCH, ts=TS),
        params=params(ram), weight_bytes=net.weight_bytes(), macs=net.macs(),
        W1=W1, b1=b1, S1=S1, W2=W2, b2=b2, S_out=net.S_out, threshold=t, snapshots=K,
        words=ram)
    if extra:
        d.update(extra)
    with open(path_json, "w") as fh:
        json.dump(d, fh, separators=(",", ":"))
    with open(path_hex, "w") as fh:
        fh.write("".join(f"{w:04x}\n" for w in ram))
    with open(path_bin, "wb") as fh:
        fh.write(b"".join(w.to_bytes(2, "little") for w in ram))
    return ram


def load_ram(path=ART_HEX):
    with open(path) as fh:
        return [int(x, 16) for x in fh.read().split()]


def net_of(path=ART_JSON):
    """The IntMLP the artefact was made from (for comparisons)."""
    d = json.load(open(path))
    return IntMLP(dict(classes=d["classes"], features=NIN, blocks=["base", "pair", "unit"],
                       S_out=d["S_out"], layers=[dict(W=d["W1"], b=d["b1"], S=d["S1"]),
                                                 dict(W=d["W2"], b=d["b2"], S=0)]))


ART_VECTORS = os.path.join(DIR, "recogniser_vectors.json")


def hidden(ram, f):
    p = params(ram)
    return [sat8(_run(ram, MODEL + n * HROW, f) >> p["S1"]) for n in range(NHID)]


def vectors(ram, seed=64_000_000, per_source=1, path=ART_VECTORS):
    """Firmware test vectors: one generated 128-run window per source (and
    NEG3 negatives) as 129 time-stamps, with every intermediate value."""
    import random
    from . import data as D
    out = []
    for i, src in enumerate(D.SINGLE + D.NEG3):
        b = D.base(src, seed + i, "uniform")
        rng = random.Random(seed + i)
        for _ in range(per_source):
            w = D.augment(b, rng, nmax=N_WIN, nmin=N_WIN)
            if w is None or len(w) - 2 < N_WIN:
                continue
            L, runs = window_of(w)
            ts = [rng.randrange(1 << 16)]
            for x in runs:
                ts.append((ts[-1] + x) & 0xFFFF)
            f = extract(L, runs_from_stamps(ts))
            c, mg, z = infer(ram, f)
            out.append(dict(source=src, family=b["family"], L=L, stamps=ts, runs=runs, features=f,
                            hidden=hidden(ram, f), logits=z, cls=c, margin=mg,
                            answer=window_answer(ram, c, mg)))
    word, _ = recognise(ram, [(v["L"], v["stamps"]) for v in out[:5]])
    with open(path, "w") as fh:
        json.dump(dict(doc="onchip.py vectors: 129 TIME stamps -> runs -> features -> hidden -> int32 "
                           "logits -> class/margin/answer; 'vote' = recognise() on the first 5",
                       vote_first5=word, windows=out), fh, separators=(",", ":"))
    return out
