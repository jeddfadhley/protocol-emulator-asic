"""x00a: TRIRUN. Every run of the line, high or low, is one trit (3 lengths);
two runs make an octal digit (3B2T in time), the ninth pair value ends the
frame. The inventor's reference: messages, encoder, broken encoders,
strict decoder.
"""
import random   # noqa: F401

NAME = "TRIRUN"
WIRES = ["LINE"]
IDLE = [0]
RATE_TOL = 0.05
CORNERS = ["nominal", "fast", "slow"]

U = 50                      # samples (1 us)
TRIT_NOM = (50, 75, 100)    # trit 0, 1, 2
TRIT_WIN = ((40, 60), (65, 85), (90, 110))
SYNC_NOM = 200
SYNC_WIN = (180, 220)
GAP_NOM = 1000
GAP_MIN = 900
LEAD = 1100
TAIL = 1100
VALID_M = {(8 * n + 2) // 3: n for n in range(1, 17)}   # digits -> bytes


def messages(rng):
    k = rng.randint(8, 16)
    lens = [1, 16] + [rng.randint(1, 16) for _ in range(k - 2)]
    rng.shuffle(lens)
    out = []
    for i, n in enumerate(lens):
        if i == 0:
            out.append([0] * n)
        elif i == 1:
            out.append([255] * n)
        else:
            out.append([rng.randint(0, 255) for _ in range(n)])
    return out


def payload_bits(msg):
    return 8 * len(msg)


# ------------------------------------------------------------ framing
def digits_of(data):
    n = len(data)
    m = (8 * n + 2) // 3
    v = 0
    for b in data:
        v = v << 8 | b
    v <<= 3 * m - 8 * n
    return [(v >> (3 * (m - 1 - i))) & 7 for i in range(m)]


def check_of(ds):
    s = t = 0
    for d in ds:
        s = (s + d) % 8
        t = (t + s) % 8
    return s, t


def frame_trits(data, check=None, end=True):
    ds = digits_of(data)
    c = check if check is not None else check_of(ds)
    out = []
    for d in ds + list(c):
        out += [d // 3, d % 3]
    if end:
        out += [2, 2]
    return out


def frame_runs(trits):
    """(level, nominal) runs of one frame, starting with sync."""
    rs = [(1, SYNC_NOM)]
    for i, t in enumerate(trits):
        rs.append((i % 2, TRIT_NOM[t]))       # low, high, low, ...
    return rs


# ------------------------------------------------------------ rendering
def render(run_list, scale, jit):
    """run_list: (level, nominal) runs after the leading idle (the last run
    must end at idle level; the trailing idle is added). jit(i) -> jitter of
    edge i in samples."""
    pos = []
    t = 0.0
    for i in range(len(run_list) + 1):
        pos.append(LEAD + int(round(t * scale)) + jit(i))
        if i < len(run_list):
            t += run_list[i][1]
    out = [IDLE[0]] * pos[0]
    for i, (lvl, _) in enumerate(run_list):
        out += [lvl] * (pos[i + 1] - pos[i])
    out += [IDLE[0]] * TAIL
    return out


def build(msgs, rng, corner, trits_of=frame_trits, gap_of=None, scale=None):
    run_list = []
    for mi, m in enumerate(msgs):
        run_list += frame_runs(trits_of(m))
        if corner is None:
            g = rng.randint(GAP_NOM, 3 * GAP_NOM)
        else:
            g = GAP_NOM
        if gap_of is not None:
            g = gap_of(rng)
        run_list.append((0, g))
    run_list.pop()                      # the last gap is the trailing idle
    if corner is None:
        s = rng.uniform(1 - RATE_TOL, 1 + RATE_TOL)
        js = [rng.randint(-2, 2) for _ in range(len(run_list) + 1)]
        jit = js.__getitem__
    elif corner == "nominal":
        s, jit = 1.0, (lambda i: 0)
    elif corner == "fast":
        s, jit = 1 - RATE_TOL, (lambda i: 2 if i % 2 == 0 else -2)
    elif corner == "slow":
        s, jit = 1 + RATE_TOL, (lambda i: -2 if i % 2 == 0 else 2)
    else:
        raise ValueError(corner)
    if scale is not None:
        s = scale
    return render(run_list, s, jit)


def encode(msgs, rng, corner=None):
    return build(msgs, rng, corner)


# ------------------------------------------------------------ broken senders
def _broken_swapped_check(msgs, rng):
    """Sender puts the two check digits in the wrong order."""
    def tr(m):
        s, t = check_of(digits_of(m))
        return frame_trits(m, check=(t, s))
    return build(msgs, rng, None, trits_of=tr)


def _broken_too_fast(msgs, rng):
    """Sender's clock 15 % fast."""
    return build(msgs, rng, None, scale=0.85)


def _broken_short_gap(msgs, rng):
    """Sender does not wait the inter-message gap (8 us instead of 20 us)."""
    return build(msgs, rng, None, gap_of=lambda r: 400)


def _broken_no_end(msgs, rng):
    """Sender forgets the end pair; the line just drops to idle."""
    return build(msgs, rng, None, trits_of=lambda m: frame_trits(m, end=False))


def _broken_trit_order(msgs, rng):
    """Sender sends the low digit of each pair first (digit % 3, digit // 3)."""
    def tr(m):
        t = frame_trits(m)
        for i in range(0, len(t) - 2, 2):
            t[i], t[i + 1] = t[i + 1], t[i]
        return t
    return build(msgs, rng, None, trits_of=tr)


BROKEN = {"swapped_check": _broken_swapped_check, "too_fast": _broken_too_fast,
          "short_gap": _broken_short_gap, "no_end": _broken_no_end,
          "trit_order": _broken_trit_order}


# ------------------------------------------------------------ decoder
def _runs(samples):
    out = []
    prev, n = None, 0
    for s in samples:
        b = s & 1
        if b == prev:
            n += 1
        else:
            if prev is not None:
                out.append((prev, n))
            prev, n = b, 1
    if prev is not None:
        out.append((prev, n))
    return out


def _trit(n):
    for v, (lo, hi) in enumerate(TRIT_WIN):
        if lo <= n <= hi:
            return v
    return None


def decode(samples):
    msgs, probs = [], []
    try:
        rs = _runs(samples)
    except Exception as e:      # noqa: BLE001
        return [], [f"bad samples {e!r}"]
    if not rs:
        return [], []
    if rs[0][0] != IDLE[0]:
        return [], ["capture does not begin at idle level"]
    if rs[-1][0] != IDLE[0]:
        return [], ["capture ends away from idle level: message cut off"]
    i, N = 1, len(rs)
    while i < N:
        lvl, n = rs[i]                      # a high run after idle
        if not (SYNC_WIN[0] <= n <= SYNC_WIN[1]):
            probs.append(f"run {i}: high run of {n} samples where a sync (180-220) is required")
            return msgs, probs
        i += 1
        ds = []
        while True:
            # low run (rs[i] exists: the capture ends low, the last run was high)
            n = rs[i][1]
            a = _trit(n)
            if a is None:
                if i == N - 1 or n >= GAP_MIN:
                    probs.append(f"run {i}: message cut off (idle of {n} samples inside a frame)")
                else:
                    probs.append(f"run {i}: low run of {n} samples is not a trit")
                return msgs, probs
            if i + 1 >= N:
                probs.append(f"run {i}: message cut off")
                return msgs, probs
            n2 = rs[i + 1][1]
            b = _trit(n2)
            if b is None:
                probs.append(f"run {i + 1}: high run of {n2} samples is not a trit")
                return msgs, probs
            i += 2
            v = 3 * a + b
            if v == 8:
                break
            ds.append(v)
        # i: the low run after the end pair (exists: capture ends low)
        g = rs[i][1]
        if g < GAP_MIN:
            probs.append(f"run {i}: idle of {g} samples after a frame (< {GAP_MIN})")
            return msgs, probs
        i += 1
        if len(ds) < 2:
            probs.append(f"frame {len(msgs)}: fewer than 2 digits")
            return msgs, probs
        data_d, c = ds[:-2], tuple(ds[-2:])
        m = len(data_d)
        if m not in VALID_M:
            probs.append(f"frame {len(msgs)}: {m} data digits is not a valid length")
            return msgs, probs
        if check_of(data_d) != c:
            probs.append(f"frame {len(msgs)}: check {c} != {check_of(data_d)}")
            return msgs, probs
        nb = VALID_M[m]
        v = 0
        for d in data_d:
            v = v << 3 | d
        pad = 3 * m - 8 * nb
        if v & ((1 << pad) - 1):
            probs.append(f"frame {len(msgs)}: padding bits not zero")
            return msgs, probs
        v >>= pad
        msgs.append([(v >> (8 * (nb - 1 - k))) & 0xFF for k in range(nb)])
    return msgs, probs
