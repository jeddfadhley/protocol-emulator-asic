"""x00b: TICKTOCK. Idle-high wire; each bit is a high run (short 0, long 1)
followed by a low run whose length cycles 1, 2, 3 units (a mod-3 sequence
counter). Length-prefixed frame with CRC-8. The inventor's reference.
"""
import random   # noqa: F401

NAME = "TICKTOCK"
WIRES = ["LINE"]
IDLE = [1]
RATE_TOL = 0.05
CORNERS = ["nominal", "fast", "slow"]

U = 40                          # samples (0.8 us)
BIT_NOM = (40, 80)              # high run: bit 0, bit 1
BIT_WIN = ((30, 50), (68, 92))
TOCK_NOM = (40, 80, 120)        # low run after bit k: TOCK_NOM[k % 3]
TOCK_WIN = ((30, 50), (68, 92), (108, 132))
START_NOM = 240
START_WIN = (220, 260)
GAP_NOM = 1000
GAP_MIN = 900
LEAD = 1100
TAIL = 1100
CRC_POLY, CRC_INIT = 0x9B, 0xFF


def messages(rng):
    k = rng.randint(8, 16)
    lens = [0, 15] + [rng.randint(0, 15) for _ in range(k - 2)]
    rng.shuffle(lens)
    out = []
    for i, n in enumerate(lens):
        tag = (0, 15)[i] if i < 2 else rng.randint(0, 15)
        data = ([0] * n if i == 0 else [255] * n if i == 1
                else [rng.randint(0, 255) for _ in range(n)])
        out.append({"tag": tag, "data": data})
    return out


def payload_bits(msg):
    return 8 + 8 * len(msg["data"])


def crc8(bs, init=CRC_INIT):
    c = init
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ CRC_POLY) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def frame_bytes(msg, crc_init=CRC_INIT, with_crc=True):
    bs = [(msg["tag"] << 4) | len(msg["data"])] + list(msg["data"])
    return bs + ([crc8(bs, crc_init)] if with_crc else [])


def bits_of(bs):
    return [(b >> (7 - j)) & 1 for b in bs for j in range(8)]


def frame_runs(bits, tock=lambda k: TOCK_NOM[k % 3]):
    rs = [(0, START_NOM)]
    for k, b in enumerate(bits):
        rs.append((1, BIT_NOM[b]))
        rs.append((0, tock(k)))
    return rs


def render(run_list, scale, jit):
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


def build(msgs, rng, corner, bytes_of=frame_bytes, tock=None, gap_of=None, scale=None):
    run_list = []
    for m in msgs:
        bits = bits_of(bytes_of(m))
        run_list += frame_runs(bits) if tock is None else frame_runs(bits, tock)
        g = rng.randint(GAP_NOM, 3 * GAP_NOM) if corner is None else GAP_NOM
        if gap_of is not None:
            g = gap_of(rng)
        run_list.append((1, g))
    run_list.pop()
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
def _broken_counter_restart(msgs, rng):
    """Sender restarts the tock counter at every byte instead of every frame."""
    return build(msgs, rng, None, tock=lambda k: TOCK_NOM[(k % 8) % 3])


def _broken_crc_init(msgs, rng):
    """Sender seeds the CRC with 0x00 instead of 0xFF."""
    return build(msgs, rng, None, bytes_of=lambda m: frame_bytes(m, crc_init=0x00))


def _broken_no_crc(msgs, rng):
    """Sender omits the CRC byte."""
    return build(msgs, rng, None, bytes_of=lambda m: frame_bytes(m, with_crc=False))


def _broken_too_slow(msgs, rng):
    """Sender's clock 12 % slow."""
    return build(msgs, rng, None, scale=1.12)


def _broken_short_gap(msgs, rng):
    """Sender leaves only 10 us between frames."""
    return build(msgs, rng, None, gap_of=lambda r: 500)


BROKEN = {"counter_restart": _broken_counter_restart, "crc_init": _broken_crc_init,
          "no_crc": _broken_no_crc, "too_slow": _broken_too_slow,
          "short_gap": _broken_short_gap}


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


def _win(n, wins):
    for v, (lo, hi) in enumerate(wins):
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
        n = rs[i][1]                        # a low run after idle
        if not (START_WIN[0] <= n <= START_WIN[1]):
            probs.append(f"run {i}: low run of {n} samples where START (220-260) is required")
            return msgs, probs
        i += 1
        bits, total, k = [], None, 0
        while total is None or k < total:
            n = rs[i][1]                    # high run (exists: capture ends high)
            b = _win(n, BIT_WIN)
            if b is None:
                if i == N - 1 or n >= GAP_MIN:
                    probs.append(f"run {i}: message cut off after {k} bits")
                else:
                    probs.append(f"run {i}: high run of {n} samples is not a bit")
                return msgs, probs
            i += 1
            n = rs[i][1]                    # low run (exists: capture ends high)
            t = _win(n, TOCK_WIN)
            if t is None:
                probs.append(f"run {i}: low run of {n} samples is not a tock")
                return msgs, probs
            if t != k % 3:
                probs.append(f"run {i}: tock {t + 1} after bit {k}, expected {k % 3 + 1}")
                return msgs, probs
            i += 1
            bits.append(b)
            k += 1
            if k == 8:
                total = 8 + 8 * (bits[4] * 8 + bits[5] * 4 + bits[6] * 2 + bits[7]) + 8
        g = rs[i][1]                        # high run after the frame
        if g < GAP_MIN:
            probs.append(f"run {i}: idle of {g} samples after a frame (< {GAP_MIN})")
            return msgs, probs
        i += 1
        bs = [int("".join(map(str, bits[j:j + 8])), 2) for j in range(0, len(bits), 8)]
        if crc8(bs[:-1]) != bs[-1]:
            probs.append(f"frame {len(msgs)}: CRC {bs[-1]:#04x} != {crc8(bs[:-1]):#04x}")
            return msgs, probs
        msgs.append({"tag": bs[0] >> 4, "data": bs[1:-1]})
    return msgs, probs
