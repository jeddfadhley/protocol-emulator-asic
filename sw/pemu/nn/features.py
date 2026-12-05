"""Feature extractor for the on-chip protocol classifier: 32 uint8 from a
record.pasm recording, written the way a small FSM would compute it
(integers only; no division or multiply, only shifts, adds, compares and
saturating counters). This is the bit-exact reference the RTL must match.

Input: the packet-RAM words record.pasm wrote. words[0] bit 0 = the level
after the first edge (L); words[1] = start-to-first-edge (partial: ignored);
words[2 + j], j = 0..N-1, the j-th complete run, at level L ^ (j & 1).

Definitions (all integer):

  msb(x)  index of the highest set bit (x >= 1; msb(0) := 0)
  lg4(x)  4*msb(x) + 2 bits below the MSB       (log2 in 1/4 octaves, 0..63)
  lg8(x)  8*msb(x) + 3 bits below the MSB       (log2 in 1/8 octaves)
          i.e. ((x << 2) >> msb(x)) & 3, ((x << 3) >> msb(x)) & 7: a
          barrel shift; piecewise-linear log2, error < 0.09 octave.

  N = runs in the recording (all are used), k = msb(N) (>= 4: N >= 16),
  R = RECIP[(N >> (k - 4)) - 16], RECIP[i] = round(2^13 / (16 + i)), a
  16-entry ROM (the top 5 bits of N); then count * 256 / N is
  norm(count) = (count * R) >> (k + 1) to within 3%: one multiply (the
  shared multiplier) per feature, no divider.

  Pass 1 (N runs): C[e] = number of runs with lg4 >> 2 == e (16 counters);
          SH, SL = sum of high / low run lengths (32 bit).
          th = max(2, N >> 4); E = the smallest e with C[e] >= th (the
          shortest octave holding at least 1/16 of the runs: glitches and
          the odd short pulse do not set the scale).
  Pass 2 (N runs): F[q] = runs with lg4 in 4E + q, q = 0..3; REF = 4E + the
          first q whose cumulative count reaches (C[E] + 3) >> 2 (a lower
          quartile inside that octave: the rate reference, 1/4 octave).
  Pass 3 (N runs), run j at level v, rel = lg4(r_j) - REF:
          rel < -2           G++                      (shorter: glitches)
          else b = min(11, (rel + 2) >> 1)            (1/2-octave bins)
                             HIST[v][b]++
          j >= 2 and |lg8(r_j) - lg8(r_{j-2})| <= 1:  SAME[v]++
              (this run equals the previous run at the same level, +-9%)
          j >= 3, s_j = r_{j-1} + r_j (a whole period: level(j-1) then
              level(j)), |lg8(s_j) - lg8(s_{j-2})| <= 1: PER[level(j-1)]++
              (PER[1]: rising-edge-to-rising-edge periods repeat;
               PER[0]: falling-to-falling)
          j >= 1 and b_j <= 1 and b_{j-1} <= 1 (both not glitches): SS++
              (two shortest runs in a row: Manchester / clock-like)

Features (each min(255, .)):
  (scale(c, s) = (c * R) >> (k + 1 - s) ~= c * 2^(8 + s) / N)
  f[0..11]   scale(HIST[1][b], 1)     high runs, 1/2-octave bins from REF
  f[12..23]  scale(HIST[0][b], 1)     low runs
  f[24]      scale(G, 4)              short runs (glitches)
  f[25]      scale(PER[1], 1)
  f[26]      scale(PER[0], 1)
  f[27]      scale(SAME[1], 1)
  f[28]      scale(SAME[0], 1)
  f[29]      scale(SS, 0)
  f[30]      128 + 2 * (lg8(SH) - lg8(SL)), clamped to 0..255 (duty, log)
  f[31]      N >> 2                   (edge count)

EXTENDED (64 features, ext=True): also, in pass 3, for every run j >= 1
whose run and previous run are both not glitches,
  PAIR[(level(j) << 4) | (CLS[b_{j-1}] << 2) | CLS[b_j]]++
(CLS: the half-octave bin cut to 4 classes: ~1, ~2, ~3-5, longer units):
the joint histogram of (previous run, this run), split by this run's level.
  f[32 + i]  scale(PAIR[i], 2)
One 32-entry counter file more; the index is 5 wires of existing state.

Everything except f[31] is invariant to the signal's rate (to 1/4 octave of
alignment) and, through the shifts, to the recording's length.
"""

NF = 32
NF_EXT = 64
# run length class for the pair histogram: half-octave bin b -> 0 (b <= 1,
# the shortest, ~1 unit), 1 (b 2-3, ~1.4-2.4), 2 (b 4-5, ~2.8-4.8), 3 (longer)
CLS = [0, 0, 1, 1, 2, 2, 3, 3, 3, 3, 3, 3]
VERSION = 3          # bump when the definition changes
MIN_RUNS = 16       # fewer complete runs: too little to classify
RECIP = [round(8192 / m) for m in range(16, 32)]


def msb(x):
    return x.bit_length() - 1 if x > 0 else 0


def lg4(x):
    if x <= 0:
        return 0
    e = msb(x)
    return 4 * e + (((x << 2) >> e) & 3)


def lg8(x):
    if x <= 0:
        return 0
    e = msb(x)
    return 8 * e + (((x << 3) >> e) & 7)


def _sat(v):
    return 255 if v > 255 else (0 if v < 0 else v)


def runs_of(words):
    """(L, runs): the level after the first edge and the complete runs."""
    return words[0] & 1, [w & 0xFFFF for w in words[2:]]


def extract(words, detail=False, ext=False):
    """32 uint8 features (a list of ints) from record.pasm words; with
    ext=True, 64 (the 32 + the pair histogram, see EXTENDED)."""
    L, runs = runs_of(words)
    N = len(runs)
    f = [0] * (NF_EXT if ext else NF)
    f[31] = _sat(N >> 2)
    if N < MIN_RUNS:
        return (f, {}) if detail else f
    k = msb(N)
    R = RECIP[(N >> (k - 4)) - 16]
    P = N
    r = runs
    lv = [L ^ (j & 1) for j in range(P)]

    # pass 1: octave histogram and level sums
    C = [0] * 16
    SH = SL = 0
    for j in range(P):
        C[lg4(r[j]) >> 2] += 1
        if lv[j]:
            SH += r[j]
        else:
            SL += r[j]
    th = max(2, N >> 4)
    E = next(e for e in range(16) if C[e] >= th)     # exists: sum(C) = P

    # pass 2: quarter-octave reference inside octave E
    F = [0] * 4
    for j in range(P):
        g = lg4(r[j])
        if g >> 2 == E:
            F[g & 3] += 1
    need, acc, q = (C[E] + 3) >> 2, 0, 0
    for q in range(4):
        acc += F[q]
        if acc >= need:
            break
    REF = 4 * E + q

    # pass 3: histograms and regularity counters
    HIST = [[0] * 12, [0] * 12]
    G = SS = 0
    SAME = [0, 0]
    PER = [0, 0]
    PAIR = [0] * 32
    b_prev = 99
    for j in range(P):
        v = lv[j]
        rel = lg4(r[j]) - REF
        if rel < -2:
            G += 1
            b = 99
        else:
            b = min(11, (rel + 2) >> 1)
            HIST[v][b] += 1
        if j >= 1 and b <= 1 and b_prev <= 1:
            SS += 1
        if j >= 2 and abs(lg8(r[j]) - lg8(r[j - 2])) <= 1:
            SAME[v] += 1
        if j >= 3 and abs(lg8(r[j - 1] + r[j]) - lg8(r[j - 3] + r[j - 2])) <= 1:
            PER[lv[j - 1]] += 1
        if j >= 1 and b != 99 and b_prev != 99:
            PAIR[(v << 4) | (CLS[b_prev] << 2) | CLS[b]] += 1
        b_prev = b

    for b in range(12):
        f[b] = _sat((HIST[1][b] * R) >> (k + 1 - 1))
        f[12 + b] = _sat((HIST[0][b] * R) >> (k + 1 - 1))
    f[24] = _sat((G * R) >> (k + 1 - 4))
    f[25] = _sat((PER[1] * R) >> (k + 1 - 1))
    f[26] = _sat((PER[0] * R) >> (k + 1 - 1))
    f[27] = _sat((SAME[1] * R) >> (k + 1 - 1))
    f[28] = _sat((SAME[0] * R) >> (k + 1 - 1))
    f[29] = _sat((SS * R) >> (k + 1 - 0))
    f[30] = _sat(128 + 2 * (lg8(SH) - lg8(SL)))
    if ext:
        for i in range(32):
            f[32 + i] = _sat((PAIR[i] * R) >> (k + 1 - 2))
    if detail:
        return f, dict(N=N, R=R, E=E, REF=REF, C=C, F=F, G=G, SH=SH, SL=SL)
    return f


def words_from(level_after_first, runs, lead=6):
    """record.pasm words from runs (ticks); runs wrap at 16 bits."""
    return [level_after_first & 1, lead] + [x & 0xFFFF for x in runs]


NAMES = ([f"hi_b{b}" for b in range(12)] + [f"lo_b{b}" for b in range(12)] +
         ["glitch", "per_rise", "per_fall", "same_hi", "same_lo", "short_short", "duty", "edges"])
NAMES_EXT = NAMES + [f"pair_{'hi' if i >> 4 else 'lo'}_{(i >> 2) & 3}{i & 3}" for i in range(32)]
