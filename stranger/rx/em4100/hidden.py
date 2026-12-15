"""Receive-round hidden test for em4100.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The signal is the demodulated data line of a 125 kHz reader listening to
EM4100 read-only tags (EM Microelectronic EM4100 datasheet): each message is
one tag's 64-bit frame (9 header ones, 10 rows of 4 data bits + even row
parity, 4 even column parity bits, stop bit 0), Manchester coded at RF/64
(64 carrier periods per bit). Line level in the first half of a bit = the
bit value (falling mid-bit edge = 1, rising = 0); idle (no tag) is low.

Clock: one sample per chip clock, 50 MHz.
"""

DECODER = "em4100"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {"polarity": "active-high", "datarate": 64, "coilfreq": 125000}
STACK = ()
ANNOTATION = "tag"                 # the whole 40-bit ID (customer + data)
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

# Timing (see NOTES.md):
CARRIER_MIN, CARRIER_MAX = 100_000.0, 150_000.0   # datasheet operating range, Hz
BIT_CARRIERS = 64                                  # RF/64
JITTER_CARRIERS = 1.0     # each edge displaced by up to +-1 carrier period
SKEW_CARRIERS = 2.0       # high pulses longer/shorter by up to 2 carrier periods
GAP_MIN_S, GAP_MAX_S = 1e-3, 4e-3                  # idle (high) between tags
LEAD_MIN_S, LEAD_MAX_S = 1e-3, 4e-3                # idle before the first tag
P_BACK_TO_BACK = 0.5      # chance a frame follows the previous one with no gap
CUT_MAX = 8               # header ones of the next repetition sent before a tag leaves

_EDGE_CASES = [
    {"customer": 0x00, "data": 0x00000000},   # all zero: all short pulses
    {"customer": 0xFF, "data": 0xFFFFFFFF},   # all ones nibbles: parity 0 rows
    {"customer": 0x7F, "data": 0x7F7F7F7F},   # 0111|1 1111|0: runs of 8 ones
    {"customer": 0xA5, "data": 0x5AA55AA5},   # alternating
    {"customer": 0x01, "data": 0x80000000},   # single bits at field ends
    {"customer": 0x80, "data": 0x00000001},
    {"customer": 0xEF, "data": 0xEEEEEEEE},   # odd rows: parity 1 every row
]


def messages(rng):
    """12 tag IDs: 5 of the edge cases above, 7 random; shuffled."""
    msgs = [dict(m) for m in rng.sample(_EDGE_CASES, 5)]
    while len(msgs) < N_MESSAGES:
        msgs.append({"customer": rng.randrange(256), "data": rng.getrandbits(32)})
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    """8-bit version/customer number + 32-bit data = 40."""
    return 40


def expected(msgs):
    return ["Tag: %010X" % (m["customer"] << 32 | m["data"]) for m in msgs]


CORNERS = ["fast", "slow"]


def frame_bits(msg):
    """The 64 bits on the wire, in transmission order."""
    v = msg["customer"] << 32 | msg["data"]
    bits = [1] * 9
    cols = [0, 0, 0, 0]
    for r in range(10):
        nib = v >> (36 - 4 * r) & 0xF
        row = [nib >> (3 - k) & 1 for k in range(4)]
        bits += row + [sum(row) & 1]
        for k in range(4):
            cols[k] ^= row[k]
    bits += cols + [0]
    assert len(bits) == 64
    return bits


def stimulus(msgs, rng, corner=None):
    if corner not in (None, "fast", "slow"):
        raise ValueError(corner)
    sig_bit = 1 << CHANNELS["data"]
    edges = []                 # (time in clocks, new level); line idles high
    level = 1
    nedge = 0

    def put(time, new, carrier_clk, skew):
        nonlocal level, nedge
        if new == level:
            return
        if corner == "fast":
            j = 1 if nedge % 2 else -1
        elif corner == "slow":
            j = -1 if nedge % 2 else 1
        else:
            j = rng.uniform(-1, 1)
        j *= JITTER_CARRIERS * carrier_clk
        s = skew / 2 * (-1 if new else 1)   # high pulses longer by skew
        edges.append((time + s + j, new))
        level = new
        nedge += 1

    def send(bits, t, carrier_clk, skew):
        half = BIT_CARRIERS / 2 * carrier_clk
        for b in bits:
            put(t, b, carrier_clk, skew)             # first half = bit value
            put(t + half, 1 - b, carrier_clk, skew)  # mid-bit transition
            t += 2 * half
        return t

    # idle before the first tag
    if corner == "fast":
        t = LEAD_MIN_S * SAMPLERATE
    elif corner == "slow":
        t = LEAD_MAX_S * SAMPLERATE
    else:
        t = rng.uniform(LEAD_MIN_S, LEAD_MAX_S) * SAMPLERATE
    for i, m in enumerate(msgs):
        last = i == len(msgs) - 1
        # per frame: carrier (bit rate), duty skew, what follows the frame
        if corner == "fast":
            f, skew_c, leaves, cut, gap_s = CARRIER_MAX, -SKEW_CARRIERS, last, 1, GAP_MIN_S
        elif corner == "slow":
            f, skew_c, leaves, cut, gap_s = CARRIER_MIN, SKEW_CARRIERS, True, CUT_MAX, GAP_MAX_S
        else:
            f = rng.uniform(CARRIER_MIN, CARRIER_MAX)
            skew_c = rng.uniform(-SKEW_CARRIERS, SKEW_CARRIERS)
            leaves = last or rng.random() >= P_BACK_TO_BACK
            cut = rng.randint(1, CUT_MAX)
            gap_s = rng.uniform(GAP_MIN_S, GAP_MAX_S)
        carrier_clk = SAMPLERATE / f
        skew = skew_c * carrier_clk
        t = send(frame_bits(m), t, carrier_clk, skew)
        if leaves:
            # the tag starts its next repetition (header ones), then leaves
            # the field: line back to idle high, gap, next tag
            t = send([1] * cut, t, carrier_clk, skew)
            put(t, 1, carrier_clk, skew)
            if not last:
                t += gap_s * SAMPLERATE
    t_end = int(round(t)) + 1000

    out = []
    cur, pos = 1, 0
    for time, new in edges:
        k = int(round(time))
        out.extend([sig_bit if cur else 0] * (k - pos))
        pos, cur = k, new
    out.extend([sig_bit if cur else 0] * (t_end - pos))
    assert cur == 1
    return out
