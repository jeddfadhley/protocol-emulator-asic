"""Receive-round hidden test for qi (Qi wireless power, receiver-to-transmitter
ASK packets, as the demodulated data line carries them).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Spec relied on (WPC, "System Description Wireless Power Transfer, Volume I:
Low Power, Part 1: Interface Definition", v1.1/v1.2, section "Communications
Interface", Power Receiver to Power Transmitter physical and data link layer):
  - bit encoding: differential bi-phase, f_CLK = 2 kHz +/- 4 %; every bit
    starts with a transition, a ONE has an extra transition mid-bit;
  - byte encoding: start bit 0, 8 data bits LSB first, odd parity, stop 1;
  - packet: preamble of 11..25 ONE bits, header, message, checksum
    (XOR of header and message bytes);
  - message size from the header (0x00-0x1F: 1, 0x20-0x7F: 2+(h-32)/16,
    0x80-0xDF: 8+(h-128)/8, 0xE0-0xFF: 20+(h-224)/4).
"""

DECODER = "qi"
CHANNELS = {"qi": 16}    # ui_in[0], idle low (unmodulated)
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "byte-data"  # every byte of the packet, header to checksum
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 10

F_NOM = 2000.0                         # f_CLK, Hz
F_TOL = 0.04                           # +/- 4 %
F_MIN, F_MAX = F_NOM * (1 - F_TOL), F_NOM * (1 + F_TOL)
PRE_MIN, PRE_MAX = 11, 25              # preamble ONE bits
JITTER = 5e-6                          # +/- per transition (seconds)
GAP_MIN, GAP_MAX = 2e-3, 8e-3          # silence between packets (seconds)
IDLE = 0
HI = 1 << CHANNELS["qi"]

# Headers whose packets this sigrok decoder cannot show without raising
# (0x06, 0x81: bugs in its text formatting) or without an "error" text
# that the selftest counts as a decoder error (0x03 "Control Error").
# A receiver treats all headers alike; these are simply not drawn.
_AVOID = {0x03, 0x06, 0x81}
_NAMED_SHORT = [0x01, 0x02, 0x04, 0x05]          # 1-byte messages with meaning
_NAMED_MID = [0x51, 0x71]                         # Configuration, Identification


def msg_size(header):
    """Message bytes after the header (spec table, see module doc)."""
    if header < 0x20:
        return 1
    if header < 0x80:
        return 2 + (header - 32) // 16
    if header < 0xE0:
        return 8 + (header - 128) // 8
    return 20 + (header - 224) // 4


def _data(rng, n):
    out = []
    for _ in range(n):
        r = rng.random()
        out.append(0x00 if r < 0.08 else 0xFF if r < 0.16 else rng.randrange(256))
    return out


def _pick(rng, lo, hi):
    while True:
        h = rng.randint(lo, hi)
        if h not in _AVOID:
            return h


def messages(rng):
    """A message is a list of ints 0..255: the header byte followed by the
    message bytes (msg_size(header) of them). The checksum is not part of it."""
    heads = [
        rng.choice([0x00, 0x1F]),                 # extreme of the 1-byte range
        rng.choice(_NAMED_SHORT),
        _pick(rng, 0x00, 0x1F),
        rng.choice([0x20, 0x7F]),                 # extremes of the 2..7 range
        rng.choice(_NAMED_MID),
        _pick(rng, 0x20, 0x7F),
        rng.choice([0x80, 0xDF]),                 # extremes of the 8..19 range
        rng.choice([0xFC, 0xFD, 0xFE, 0xFF]),     # longest: 27 message bytes
        rng.choice(_NAMED_SHORT),
        _pick(rng, 0x00, 0x1F),
    ]
    rng.shuffle(heads)
    return [[h] + _data(rng, msg_size(h)) for h in heads]


def payload_bits(msg):
    """8 bits per byte: header plus message bytes (checksum excluded)."""
    return 8 * len(msg)


def checksum(msg):
    c = 0
    for b in msg:
        c ^= b
    return c


def expected(msgs):
    out = []
    for m in msgs:
        out += ["%02x" % b for b in m + [checksum(m)]]
    return out


CORNERS = ["fast", "slow"]


def _packet_bits(msg, pre):
    bits = [1] * pre
    for b in msg + [checksum(msg)]:
        data = [(b >> i) & 1 for i in range(8)]
        parity = 1 - (sum(data) & 1)               # odd parity
        bits += [0] + data + [parity, 1]
    return bits


def stimulus(msgs, rng, corner=None):
    assert corner in (None, "fast", "slow")
    edges = []          # absolute edge times, seconds
    t = 0.0
    k = [0]             # edge counter for corner jitter

    def jit():
        if corner is None:
            return rng.uniform(-JITTER, JITTER)
        k[0] += 1
        return JITTER if k[0] & 1 else -JITTER     # worst case: alternating

    def gap():
        if corner == "fast":
            return GAP_MIN
        if corner == "slow":
            return GAP_MAX
        return rng.uniform(GAP_MIN, GAP_MAX)

    t = gap()                                       # leading idle
    for m in msgs:
        if corner == "fast":
            f, pre = F_MAX, PRE_MIN
        elif corner == "slow":
            f, pre = F_MIN, PRE_MAX
        else:
            f, pre = rng.uniform(F_MIN, F_MAX), rng.randint(PRE_MIN, PRE_MAX)
        T = 1.0 / f
        n_before = len(edges)
        for bit in _packet_bits(m, pre):
            edges.append(t + jit())                 # transition at bit start
            if bit:
                edges.append(t + T / 2 + jit())     # ONE: mid-bit transition
            t += T
        edges.append(t + jit())                     # closing transition
        if (len(edges) - n_before) & 1:             # line left modulated:
            t += T / 2                              # released half a bit later
            edges.append(t + jit())
        t += gap()
    end = int(round(t * SAMPLERATE))

    out = []
    level = IDLE
    pos = 0
    for e in edges:
        s = int(round(e * SAMPLERATE))
        out += [level] * (s - pos)
        pos = s
        level ^= HI
    assert level == IDLE
    out += [level] * (end - pos)
    return out
