"""Receive-round hidden test for ir_sirc (Sony SIRC infrared remote protocol).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The signal is the demodulated IR line as an IR receiver module (38-40 kHz
demodulator, open-collector, idle high) hands it to a microcontroller:
LOW while the 40 kHz carrier burst is on (mark), HIGH otherwise (space).
Spec: SB-Projects, "Sony SIRC protocol",
https://www.sbprojects.net/knowledge/ir/sirc.php (sections "Modulation",
"Protocol", "Command repeats"/the 45 ms repetition, "12-bit / 15-bit /
20-bit version"). See NOTES.md.

Clock: one sample per chip clock, 50 MHz.
"""

DECODER = "ir_sirc"
CHANNELS = {"ir": 16}                     # ui_in[0]
OPTIONS = {"polarity": "active-low"}      # demodulator output: low = carrier on
STACK = ()
ANNOTATION = "command"                    # the 7-bit command field, in every frame
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 10

IDLE = 1 << CHANNELS["ir"]                # line high = no carrier
MARK = 0                                  # line low  = carrier burst

CLK_PER_US = SAMPLERATE / 1e6

# Timing (see NOTES.md / TASK.md):
T_NOM = 600.0              # us, the SIRC unit (SB-Projects "Protocol")
T_TOL = 0.05               # +-5 % sender clock tolerance (no spec figure; real remotes)
PERIOD_UNITS = 75          # frame start to next frame start = 45 ms = 75 T
MARK_SKEW_RANDOM = 36.0    # us, per-frame mark widening/narrowing (demodulator)
EDGE_JITTER = 12.0         # us, per edge (about half a 40 kHz carrier cycle)
MARK_SKEW_CORNER = 60.0    # = MARK_SKEW_RANDOM + 2 * EDGE_JITTER: the worst case
LEAD_US = (100.0, 2000.0)  # idle before the first frame (not a protocol parameter)
END_US = 3000.0            # idle after the last frame's last mark (> 1 frame gap's start)

# (T, mark skew) at each corner; jitter is 0 at the corners.
_CORNERS = {
    "fast":        (T_NOM * (1 - T_TOL), -MARK_SKEW_CORNER),
    "slow":        (T_NOM * (1 + T_TOL), +MARK_SKEW_CORNER),
    "fast_wide":   (T_NOM * (1 - T_TOL), +MARK_SKEW_CORNER),
    "slow_narrow": (T_NOM * (1 + T_TOL), -MARK_SKEW_CORNER),
}
CORNERS = list(_CORNERS)

_FIELDS = {12: (7, 5, 0), 15: (7, 8, 0), 20: (7, 5, 8)}   # command, address, extended widths


def _msg(bits, command, address, extended=None):
    m = {"bits": bits, "command": command, "address": address}
    if bits == 20:
        m["extended"] = extended
    return m


def _random_msg(rng, bits):
    def field(width):
        top = (1 << width) - 1
        r = rng.random()
        if r < 0.15:
            return 0
        if r < 0.30:
            return top
        return rng.randint(0, top)
    c, a, e = _FIELDS[bits]
    return _msg(bits, field(c), field(a), field(e) if e else None)


def messages(rng):
    """10 SIRC frames: every frame length (12, 15, 20 bits), every field at
    0 and at its maximum, the longest (20-bit all ones) and shortest
    (12-bit all zeros) frames, alternating-bit patterns, random values, and
    one key held down (the same frame twice in a row)."""
    fixed = [
        _msg(12, 0, 0),
        _msg(20, 127, 31, 255),
        _msg(15, rng.choice([0, 127]), 255),
        _msg(15, rng.randint(0, 127), rng.choice([0, 0x55, 0xAA])),
        _msg(12, 127, 31),
        _msg(20, rng.choice([0x2A, 0x55]), rng.choice([0x0A, 0x15]), rng.choice([0x55, 0xAA])),
    ]
    rest = [_random_msg(rng, b) for b in (12, 15, 20)]
    pool = fixed + rest
    rng.shuffle(pool)
    # one key held: its frame is sent twice, back to back
    k = rng.randrange(len(pool))
    pool.insert(k + 1, dict(pool[k]))
    return pool


def payload_bits(msg):
    """The frame's data bits: 12, 15 or 20 (7 command + 5 or 8 address
    [+ 8 extended]). The start burst is framing, not counted."""
    return msg["bits"]


def _frame_bits(msg):
    """The data bits of one frame in wire order: command LSB first, then
    address LSB first, then (20-bit) extended LSB first."""
    c, a, e = _FIELDS[msg["bits"]]
    out = [(msg["command"] >> i) & 1 for i in range(c)]
    out += [(msg["address"] >> i) & 1 for i in range(a)]
    if e:
        out += [(msg["extended"] >> i) & 1 for i in range(e)]
    return out


def expected(msgs):
    return ["Command: 0x{:02X}".format(m["command"]) for m in msgs]


def _frame_timing(rng, corner):
    if corner is None:
        T = rng.uniform(T_NOM * (1 - T_TOL), T_NOM * (1 + T_TOL))
        skew = rng.uniform(-MARK_SKEW_RANDOM, MARK_SKEW_RANDOM)
        jit = EDGE_JITTER
    else:
        T, skew = _CORNERS[corner]
        jit = 0.0
    return T, skew, jit


def stimulus(msgs, rng, corner=None):
    if corner is not None and corner not in _CORNERS:
        raise ValueError(f"unknown corner {corner!r}")
    # Edges as (time in us, level after the edge). Every frame: 4T start
    # mark, T space, then per bit a mark (2T for 1, T for 0) and a T space;
    # the next frame starts 75 T (the sender's 45 ms) after this one.
    lead = LEAD_US[0] if corner == "fast" or corner == "fast_wide" else (
        LEAD_US[1] if corner is not None else rng.uniform(*LEAD_US))
    t0 = 1000 / CLK_PER_US + lead           # 1,000 idle samples at least
    edges = []
    last_end = t0
    for m in msgs:
        T, skew, jit = _frame_timing(rng, corner)
        t = t0
        marks = [4] + [2 if b else 1 for b in _frame_bits(m)]
        for units in marks:
            start = t + (rng.uniform(-jit, jit) if jit else 0.0)
            end = t + units * T + skew + (rng.uniform(-jit, jit) if jit else 0.0)
            edges.append((start, MARK))
            edges.append((end, IDLE))
            last_end = end
            t += (units + 1) * T            # mark + the T space after it
        t0 += PERIOD_UNITS * T
    total = last_end + END_US
    sig = []
    level, pos = IDLE, 0
    for tu, new in edges:
        n = int(round(tu * CLK_PER_US))
        sig.extend([level] * (n - pos))
        level, pos = new, n
    sig.extend([level] * (int(round(total * CLK_PER_US)) - pos))
    return sig
