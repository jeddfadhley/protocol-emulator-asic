"""Receive-round hidden test for lpc (Intel Low Pin Count interface).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The chip is a bus monitor on an LPC bus: it sees the host's read cycles and
the peripheral's normal reply (SYNC = ready, then the data byte). See
NOTES.md for every choice and TASK.md for what the programmer is told.

Clock: one sample per chip clock, 50 MHz (20 ns per sample).

Signal bits: LAD[3:0] on ui_in[0..3] (bits 16-19), LCLK on ui_in[7]
(bit 23), LFRAME# on uio[0] (bit 0).
"""

DECODER = "lpc"
CHANNELS = {"lad0": 16, "lad1": 17, "lad2": 18, "lad3": 19, "lclk": 23, "lframe": 0}
OPTIONS = {}             # the lpc decoder has no options
STACK = ()
ANNOTATION = "addr"      # the address: 16 or 32 bits, the widest field of a cycle
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

LCLK_BIT, LFRAME_BIT = 23, 0
LAD_SHIFT = 16
IDLE_LAD = 0xF           # LAD is pulled up: 1111 when nobody drives it

# Cycle type / direction nibbles (LPC 1.1 section 4.2.1.2), read cycles only.
CT = {"io_read": 0b0000, "mem_read": 0b0100}
ADDR_NIBBLES = {"io_read": 4, "mem_read": 8}

# Timing, in samples of 20 ns (NOTES.md "Timing").
HIGH = (2, 4)            # LCLK high phase per cycle
LOW = (2, 4)             # LCLK low phase per cycle
LFRAME_LEN = (1, 2)      # clocks LFRAME# is held low with START (LPC 1.1 4.2.1.1)
GAP = (0, 6)             # idle LCLK cycles between the end of one cycle and the next START
LEAD_IDLE = 1200         # clock stopped low before the first cycle (>= 1,000 samples)
LEAD_CLOCKS = (2, 6)     # running idle clocks before the first START
TRAIL_CLOCKS = (2, 6)    # running idle clocks after the last TAR, then the clock stops low
TRAIL_IDLE = 200


def _addr(rng, bits):
    """An address that exercises the whole field: extremes and random."""
    top = (1 << bits) - 1
    k = rng.randrange(6)
    if k == 0:
        return 0
    if k == 1:
        return top
    if k == 2:
        return rng.choice([0x0080, 0x002E, 0x004E, 0x0060, 0x03F8]) if bits == 16 \
            else rng.choice([0xFFFFFFF0, 0xFFBC0000, 0xFF000000, 0x000F0000])
    if k == 3:
        return 1 << rng.randrange(bits)          # walking one
    if k == 4:
        return top ^ (1 << rng.randrange(bits))  # walking zero
    return rng.randrange(1 << bits)


def _data(rng):
    k = rng.randrange(5)
    return [0x00, 0xFF, 0x5A, 0xA5][k] if k < 4 else rng.randrange(256)


def messages(rng):
    """12 read cycles (I/O and memory mixed, both always present): each
    {"cycle": "io_read"|"mem_read", "addr": int, "data": int}."""
    msgs = []
    kinds = ["io_read", "mem_read"] + [rng.choice(["io_read", "mem_read"])
                                       for _ in range(N_MESSAGES - 2)]
    rng.shuffle(kinds)
    for kind in kinds:
        bits = 4 * ADDR_NIBBLES[kind]
        msgs.append({"cycle": kind, "addr": _addr(rng, bits), "data": _data(rng)})
    return msgs


def payload_bits(msg):
    """Cycle type/direction field (3 meaningful bits) + address (16 or 32)
    + one data byte (8)."""
    return 3 + 4 * ADDR_NIBBLES[msg["cycle"]] + 8


def expected(msgs):
    out = []
    for m in msgs:
        n = ADDR_NIBBLES[m["cycle"]]
        out.append("Address: 0x%0*x" % (n, m["addr"]))
    return out


CORNERS = ["fast", "slow"]


def _nibbles(m, rng, corner):
    """The per-clock (LFRAME#, LAD) values of one read cycle, as a bus
    monitor sees them (LPC 1.1 sections 4.2.1, 5.2 I/O read, 5.1 memory read)."""
    if corner == "fast":
        nf = LFRAME_LEN[0]
    elif corner == "slow":
        nf = LFRAME_LEN[1]
    else:
        nf = rng.randint(*LFRAME_LEN)
    seq = [(0, 0b0000)] * nf                      # START: target cycle
    seq.append((1, CT[m["cycle"]]))               # cycle type + direction
    n = ADDR_NIBBLES[m["cycle"]]
    for i in range(n):                            # address, most significant nibble first
        seq.append((1, (m["addr"] >> (4 * (n - 1 - i))) & 0xF))
    seq += [(1, 0xF), (1, 0xF)]                   # TAR: host drives 1111, then floats
    seq.append((1, 0b0000))                       # SYNC: ready (peripheral)
    seq.append((1, m["data"] & 0xF))              # data, least significant nibble first
    seq.append((1, m["data"] >> 4))
    seq += [(1, 0xF), (1, 0xF)]                   # TAR: peripheral drives 1111, then floats
    return seq


def stimulus(msgs, rng, corner=None):
    """LCLK runs only while the sender is active (stopped low at both ends,
    LPC 1.1 section 6 / PCI 2.2 section 4.2.3.1: the clock may stop low).
    Every LCLK cycle has its own high and low time. A value driven for
    clock j appears after LCLK's rising edge j and is stable at rising edge
    j+1, where the receiver samples it: LFRAME# changes while LCLK is high
    (1 sample after the rise at the earliest), LAD changes while LCLK is low
    (at least 1 sample = 20 ns before the next rise: setup >= 7 ns)."""
    if corner not in (None, "fast", "slow"):
        raise ValueError(corner)

    def pick(rngpair, end):
        lo, hi = rngpair
        if corner == "fast":
            return lo if end == "lo" else hi
        if corner == "slow":
            return hi if end == "lo" else lo
        return rng.randint(lo, hi)

    # The per-clock (LFRAME#, LAD) the sender drives, clock by clock.
    clocks = [(1, IDLE_LAD)] * pick(LEAD_CLOCKS, "lo")
    for i, m in enumerate(msgs):
        if i:
            clocks += [(1, IDLE_LAD)] * pick(GAP, "lo")
        clocks += _nibbles(m, rng, corner)
    clocks += [(1, IDLE_LAD)] * pick(TRAIL_CLOCKS, "lo")

    def word(lclk, lframe, lad):
        return (lclk << LCLK_BIT) | (lframe << LFRAME_BIT) | (lad << LAD_SHIFT)

    out = [word(0, 1, IDLE_LAD)] * LEAD_IDLE
    lframe, lad = 1, IDLE_LAD
    for nf, nl in clocks:
        h = pick(HIGH, "lo")
        lo = pick(LOW, "lo")
        # LFRAME# output delay: 1 .. h-1 samples after the rise (while LCLK high).
        if corner == "fast":
            kf = 1
        elif corner == "slow":
            kf = h - 1
        else:
            kf = rng.randint(1, h - 1)
        # LAD output delay: from the fall to 1 sample before the next rise.
        if corner == "fast":
            kl = 0
        elif corner == "slow":
            kl = lo - 1
        else:
            kl = rng.randint(0, lo - 1)
        for s in range(h):
            if s == kf:
                lframe = nf
            out.append(word(1, lframe, lad))
        for s in range(lo):
            if s == kl:
                lad = nl
            out.append(word(0, lframe, lad))
    out += [word(0, 1, IDLE_LAD)] * TRAIL_IDLE
    return out
