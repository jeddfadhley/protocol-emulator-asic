"""Receive-round hidden test for sdq (Texas Instruments / Apple SDQ single-wire bus).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

Line code (bq26100 datasheet, SDQ communication; Apple single-wire SDQ as
used in Lightning / MagSafe accessories): the line idles high (pulled up).
A transfer starts with a BREAK (a long low pulse, then a short high
recovery). Each bit is one bit cell that starts with a falling edge: a
short low then high is a 1, a long low then short high is a 0. Bytes go
least significant bit first. One message = one break followed by whole
bytes. See NOTES.md for every timing choice.
"""

DECODER = "sdq"
CHANNELS = {"sdq": 16}   # ui_in[0]
OPTIONS = {"bitrate": 98425}     # nominal 10.16 us bit cell (Apple SDQ)
STACK = ()
ANNOTATION = "byte"
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

US = SAMPLERATE / 1e6            # clocks per microsecond
BIT = 1 << CHANNELS["sdq"]
HIGH, LOW = BIT, 0

# Timing ranges (microseconds / fractions of the cell); see NOTES.md, TASK.md.
CELL = (9.2, 11.2)        # bit cell (falling edge to falling edge), per message
D0 = (0.62, 0.80)         # low time of a 0, as a fraction of the cell
D1 = (0.12, 0.25)         # low time of a 1, as a fraction of the cell
BREAK = (13.0, 16.0)      # break low time
RECOVERY = (2.5, 5.0)     # high after the break, before the first bit's falling edge
GAP = (15.0, 60.0)        # idle high between a message's last bit cell and the next break
JITTER = 0.1              # per edge, +- us (random mode only)
LEAD_IDLE = 25.0          # us of idle before the first break (>= 1,000 clocks)

# Absolute limits of every single pulse (the clamps for jitter).
LOW0 = (D0[0] * CELL[0], D0[1] * CELL[1])     # 5.70 .. 8.96 us
LOW1 = (D1[0] * CELL[0], D1[1] * CELL[1])     # 1.10 .. 2.80 us

CORNERS = ["fast", "slow", "close", "far"]


def messages(rng):
    """Each message is a list of byte values (0..255), 1 to 32 bytes."""
    n = rng.randint(N_MESSAGES - 2, N_MESSAGES + 2)
    fixed = [
        [rng.randrange(256)],                           # single byte
        [0x00] * rng.randint(2, 4),                     # all zeros (long lows)
        [0xFF] * rng.randint(2, 4),                     # all ones (short lows)
        [rng.randrange(256) for _ in range(32)],        # longest
        [0x55, 0xAA] * rng.randint(1, 3),               # alternating bits
        [0x01, 0x80, 0x7F, 0xFE],                       # bit-order probes
    ]
    out = list(fixed)
    while len(out) < n:
        k = rng.choice([1, 2, 3, 4, 5, 8, 12, 16, 20, 24, 31, 32])
        out.append([rng.randrange(256) for _ in range(k)])
    rng.shuffle(out)
    return out


def payload_bits(msg):
    return 8 * len(msg)


def expected(msgs):
    return ["Byte: 0x{:02x}".format(b) for m in msgs for b in m]


def _uniform(rng, lo_hi):
    return rng.uniform(*lo_hi)


def _params(rng, corner):
    if corner is None:
        return dict(cell=_uniform(rng, CELL), d0=_uniform(rng, D0), d1=_uniform(rng, D1),
                    brk=_uniform(rng, BREAK), rec=_uniform(rng, RECOVERY),
                    gap=_uniform(rng, GAP), jit=JITTER)
    lo = {"fast": 0, "slow": 1, "close": 0, "far": 1}[corner]
    hi = 1 - lo
    if corner in ("fast", "slow"):
        # shortest (fast) or longest (slow) of every time
        return dict(cell=CELL[lo], d0=D0[lo], d1=D1[lo], brk=BREAK[lo],
                    rec=RECOVERY[lo], gap=GAP[lo], jit=0.0)
    # close: the 0 and 1 lows nearest each other (shortest 0, longest 1),
    # shortest cell, break and gaps; far: the opposite
    return dict(cell=CELL[lo], d0=D0[lo], d1=D1[hi], brk=BREAK[lo],
                rec=RECOVERY[lo], gap=GAP[lo], jit=0.0)


def _clk(us):
    return max(1, int(round(us * US)))


def stimulus(msgs, rng, corner=None):
    if corner is not None and corner not in CORNERS:
        raise ValueError(corner)
    sig = [HIGH] * _clk(LEAD_IDLE)
    first = True
    for m in msgs:
        p = _params(rng, corner)
        j = p["jit"]

        def jit(x, lim):
            if j:
                x += rng.uniform(-j, j)
            return min(max(x, lim[0]), lim[1])

        if not first:
            sig += [HIGH] * _clk(jit(p["gap"], GAP))
        first = False
        sig += [LOW] * _clk(jit(p["brk"], BREAK))
        sig += [HIGH] * _clk(jit(p["rec"], RECOVERY))
        for byte in m:
            for i in range(8):                     # LSB first
                bit = byte >> i & 1
                cell = jit(p["cell"], CELL)
                if bit:
                    low = jit(p["d1"] * p["cell"], LOW1)
                else:
                    low = jit(p["d0"] * p["cell"], LOW0)
                low = min(low, cell - 1.0)         # high part at least 1 us
                nlow = _clk(low)
                sig += [LOW] * nlow + [HIGH] * (_clk(cell) - nlow)
    sig += [HIGH] * _clk(GAP[0])
    return sig
