"""Receive-round hidden test for em4305 (reader-to-tag downlink of EM4205/EM4305).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

The line is the reader's 125 kHz field as a logic analyser on the coil sees
it: field on = a square-wave carrier, field off (a field stop / gap) = the
line held low. The reader (the sender) sends EM4305 commands by field stops
(EM4305 datasheet, "Reader to EM4305 communication" / write-mode coding):
  FFS (first field stop), then per bit:
    '1' : field on for 32 field clocks (FC), no stop
    '0' : field on t_on FC, then a field stop of t_off FC
  A trailing '1' (only possible for Read Word, whose last bit is a parity
  bit) has no stop after it: it looks like the steady field that follows.
Frames (bits in transmission order):
  Login     0 | C0 C1 C2 P | 4 rows (D 8 bits + even P) | PC0..PC7 0    50 bits
  Write     0 | C P | A0..A3 0 0 P | 4 rows | PC0..PC7 0                 57 bits
  Read      0 | C P | A0..A3 0 0 P                                       12 bits
  Protect   0 | C P | 4 rows | PC 0                                      50 bits
  Disable   0 | C P | 4 rows (all ones) | PC 0                           50 bits
"""

DECODER = "em4305"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {"coilfreq": 125000, "em4100_decode": "off"}
STACK = ()
ANNOTATION = "bit_value"           # every bit of the frame, in order
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

# Command codes, bits in transmission order (C0 C1 C2), then even parity.
CMD_BITS = {
    "login":   (0, 0, 1),
    "write":   (0, 1, 0),
    "read":    (1, 0, 0),
    "disable": (1, 0, 1),
    "protect": (1, 1, 0),
}

# ---- timing (field clocks = carrier cycles at the reader's carrier) ----
F_NOM = 125_000.0
F_TOL = 0.01                       # +-1 % carrier frequency
DUTY = (0.40, 0.60)                # carrier high fraction seen on the line
JITTER = 2                         # +-2 samples (40 ns) per carrier edge
FFS = (50, 60)                     # first field stop, FC
T_ON = (17, 21)                    # field on before the stop of a '0', FC
T_OFF = (18, 24)                   # field stop of a '0', FC
T_ONE = 32                         # a '1': 32 FC of field, exact (cycle counted)
IDLE_ON = (330, 600)               # field on before the first FFS / between frames, FC
LEAD_OFF = (1200, 4000)            # samples of no field before the reader starts
END_OFF = 2000                     # samples of no field at the end


def _parity(bits):
    return sum(bits) & 1


def frame_bits(msg):
    """All bits of one command frame, in transmission order."""
    cmd = msg["cmd"]
    c = list(CMD_BITS[cmd])
    bits = [0] + c + [_parity(c)]
    if cmd in ("write", "read"):
        a = [(msg["addr"] >> i) & 1 for i in range(4)] + [0, 0]
        bits += a + [_parity(a)]
    if cmd != "read":
        d = msg["data"]
        rows = []
        for r in range(4):
            row = [(d >> (8 * r + i)) & 1 for i in range(8)]
            rows.append(row)
            bits += row + [_parity(row)]
        bits += [rows[0][i] ^ rows[1][i] ^ rows[2][i] ^ rows[3][i] for i in range(8)]
        bits += [0]
    return bits


MAX_ONES_RUN = 8                   # see NOTES.md: the judge decoder closes a frame
                                   # after 300 FC without a stop (9 ones + t_on > 300)


def max_ones_run(bits):
    run = best = 0
    for b in bits:
        run = run + 1 if b else 0
        best = max(best, run)
    return best


def _ok(m):
    return max_ones_run(frame_bits(m)) <= MAX_ONES_RUN


def messages(rng):
    """12 commands: every command, addresses 0 and 15, data 0 / all ones /
    8-bit runs of ones / alternating / random, shuffled."""
    def draw(cmd, addr=None, data=None):
        while True:
            m = {"cmd": cmd}
            if cmd in ("write", "read"):
                m["addr"] = rng.randrange(16) if addr is None else addr
            if cmd != "read":
                m["data"] = rng.getrandbits(32) if data is None else data
            if _ok(m):
                return m
            assert addr is None or data is None, m   # fixed choices are all <= 8

    even_addr = [0, 3, 5, 6, 9, 10, 12, 15]       # even popcount: parity bit 0
    odd_addr = [1, 2, 4, 7, 8, 11, 13, 14]        # parity bit 1: frame ends in '1'
    msgs = [
        draw("login"),
        draw("login", data=0x00000000),
        draw("write", addr=0, data=rng.choice([0x7F7F7F7F, 0xFE00FE00, 0x00FF00FF])),
        draw("write", addr=15, data=rng.choice([0x55555555, 0xAAAAAAAA])),
        draw("write", addr=rng.choice(even_addr), data=0xFFFFFFFF),
        draw("write", addr=rng.randrange(1, 15)),
        draw("read", addr=rng.choice(odd_addr)),
        draw("read", addr=rng.choice(even_addr)),
        draw("protect"),
        draw("disable", data=0xFFFFFFFF),
        draw(rng.choice(["login", "write", "protect"])),
        draw("read"),
    ]
    rng.shuffle(msgs)
    return [{k: m[k] for k in ("cmd", "addr", "data") if k in m} for m in msgs]


def payload_bits(msg):
    """3 command bits, + 4 address bits, + 32 data bits where present."""
    return 3 + (4 if "addr" in msg else 0) + (32 if "data" in msg else 0)


def expected(msgs):
    """One '0'/'1' per bit, up to the frame's last '0' (a trailing '1' has no
    field stop after it, so it is not marked on the wire)."""
    out = []
    for m in msgs:
        b = frame_bits(m)
        last0 = max(i for i, v in enumerate(b) if v == 0)
        out += [str(v) for v in b[:last0 + 1]]
    return out


CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    HI = 1 << CHANNELS["data"]
    fast, slow = corner == "fast", corner == "slow"

    def pick(lo, hi):              # integer range
        return lo if fast else hi if slow else rng.randint(lo, hi)

    if fast:
        f, duty = F_NOM * (1 + F_TOL), DUTY[0]
    elif slow:
        f, duty = F_NOM * (1 - F_TOL), DUTY[1]
    else:
        f = F_NOM * (1 + rng.uniform(-F_TOL, F_TOL))
        duty = rng.uniform(*DUTY)
    P = SAMPLERATE / f             # samples per carrier cycle
    edges = []                     # sample index of each level change (starts low)
    t = [float(pick(*LEAD_OFF))]
    sign = [1]

    def jit():
        if corner:
            sign[0] = -sign[0]
            return sign[0] * JITTER
        return rng.randint(-JITTER, JITTER)

    def field_on(n):
        t0 = t[0]
        for i in range(n):
            edges.append(round(t0 + i * P) + jit())
            edges.append(round(t0 + (i + duty) * P) + jit())
        t[0] = t0 + n * P

    def field_off(n):
        t[0] += n * P

    def near(base, rngpair):       # per-bit +-1 FC around the message's value
        if corner:
            return base
        return min(max(base + rng.randint(-1, 1), rngpair[0]), rngpair[1])

    for m in msgs:
        field_on(pick(*IDLE_ON))
        field_off(pick(*FFS))
        on_b, off_b = pick(*T_ON), pick(*T_OFF)
        for b in frame_bits(m):
            if b:
                field_on(T_ONE)
            else:
                field_on(near(on_b, T_ON))
                field_off(near(off_b, T_OFF))
    field_on(pick(*IDLE_ON))       # field stays on while the tag answers
    end = round(t[0]) + END_OFF

    out = []
    level, pos = 0, 0
    for e in edges:
        out.extend([level] * (e - pos))
        pos = e
        level ^= HI
    assert level == 0
    out.extend([0] * (end - pos))
    return out
