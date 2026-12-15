"""Receive-round hidden test for cec (HDMI-CEC, CEC 1.4 / HDMI 1.4b Supplement 1).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Clock: one sample per chip clock, 50 MHz. One CEC message is long (a data
bit is ~2.4 ms = 120,000 clocks), so the test carries 5 messages (1, 2, 3,
3 and 16 blocks) to stay under 40,000,000 clocks at the slow corner; see
NOTES.md.

The CEC line is on ui_in[0] (bit 16), idle high (open-drain bus, pull-up).
The chip only listens: the follower's acknowledge is already in the signal,
as a bus monitor would see it.
"""

DECODER = "cec"
CHANNELS = {"cec": 16}   # ui_in[0]
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "frame"     # every block of the frame, in hex
SAMPLERATE = 50e6
# The decoder closes the last frame 4.1 ms after the rising edge of its
# final acknowledge bit; 5 ms of idle covers that.
TAIL_CLOCKS = 250_000

N_MESSAGES = 5
LENGTHS = [1, 2, 3, 3, 16]          # blocks per message (header included)

MS = 50_000                         # clocks per millisecond at 50 MHz
NOMINAL_BIT = 2.4                   # ms, CEC 1.4 sec. 5.2.2 (signal free time unit)

# Sender timing limits in ms, CEC 1.4 sec. 5.2.1 (start bit) and 5.2.2 (data bit).
LIM = {
    "start_low":   (3.5, 3.9),      # 3.7 +- 0.2
    "start_total": (4.3, 4.7),      # 4.5 +- 0.2
    "low0":        (1.3, 1.7),      # logical 0: 1.5 +- 0.2
    "low1":        (0.4, 0.8),      # logical 1: 0.6 +- 0.2
    "ack_low":     (1.3, 1.7),      # follower's ACK = logical 0 asserted from the initiator's edge
    "total":       (2.05, 2.75),    # data bit period, nominal 2.4
    "gap_extra":   (0.0, 1.2),      # wait beyond the signal free time (sec. 9.1 gives only a minimum)
}
JITTER = 0.02                       # ms, per-edge timer jitter around the sender's per-message setting

CORNERS = ["fast", "slow", "short_low", "long_low"]
_CORNER_END = {
    # parameter group -> which end ("lo"/"hi") each corner holds
    "fast":      {"low": "lo", "total": "lo", "gap": "lo"},
    "slow":      {"low": "hi", "total": "hi", "gap": "hi"},
    "short_low": {"low": "lo", "total": "hi", "gap": "lo"},
    "long_low":  {"low": "hi", "total": "lo", "gap": "lo"},
}
_GROUP = {"start_low": "low", "low0": "low", "low1": "low", "ack_low": "low",
          "start_total": "total", "total": "total", "gap_extra": "gap"}


def _rand_byte_list(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def messages(rng):
    """5 CEC frames. One message = {"initiator": 0-15, "destination": 0-15,
    "opcode": 0-255 or None (header-only polling message), "operands":
    [0-255, ...]} (0 to 14 operands)."""
    lengths = LENGTHS[:]
    rng.shuffle(lengths)
    # extremes of the header, one per non-polling frame: initiator 0 (TV),
    # initiator 15 (unregistered), destination 0 (TV), destination 15 (broadcast)
    roles = ["src0", "src15", "dst0", "dst15"]
    rng.shuffle(roles)
    opcodes = [0x00, 0xFF, rng.randrange(256), rng.randrange(256)]   # Feature Abort, Abort, any
    rng.shuffle(opcodes)
    msgs = []
    k = 0
    for n in lengths:
        if n == 1:
            src = rng.randrange(15)
            # polling message: either a logical-address allocation poll
            # (initiator == destination) or a ping of another device
            dst = src if rng.random() < 0.5 else rng.choice([d for d in range(15) if d != src])
            msgs.append({"initiator": src, "destination": dst, "opcode": None, "operands": []})
            continue
        role = roles[k]
        if role == "src0":
            src, dst = 0, rng.randrange(1, 16)
        elif role == "src15":
            src, dst = 15, rng.randrange(15)
        elif role == "dst0":
            src, dst = rng.randrange(1, 16), 0
        else:
            src, dst = rng.randrange(15), 15
        ops = _rand_byte_list(rng, n - 2)
        if n == 16:
            i, j = rng.sample(range(14), 2)
            ops[i], ops[j] = 0x00, 0xFF
        msgs.append({"initiator": src, "destination": dst, "opcode": opcodes[k], "operands": ops})
        k += 1
    return msgs


def _blocks(msg):
    b = [(msg["initiator"] << 4) | msg["destination"]]
    if msg["opcode"] is not None:
        b.append(msg["opcode"])
    return b + list(msg["operands"])


def payload_bits(msg):
    """8 bits per block: 4 + 4 header bits, 8 for the opcode, 8 per operand."""
    return 8 * len(_blocks(msg))


def expected(msgs):
    return [":".join("{:02x}".format(v) for v in _blocks(m)) for m in msgs]


def _ack_is_low(msg):
    """What the follower puts in the ACK bit (CEC 1.4 sec. 5.2.3 / 6.1.2):
    directly addressed frames are acknowledged by a 0 (follower pulls low);
    broadcast frames carry a 1 (nobody rejects); a logical-address
    allocation poll (initiator == destination) is answered by nobody: 1."""
    if msg["destination"] == 15:
        return False
    if msg["opcode"] is None and msg["initiator"] == msg["destination"]:
        return False
    return True


def stimulus(msgs, rng, corner=None):
    ends = _CORNER_END[corner] if corner else None

    def clk(ms):
        return int(round(ms * MS))

    def lim(name):
        lo, hi = LIM[name]
        # one clock inside the limit, so sample rounding never crosses it
        return lo + 1 / MS, hi - 1 / MS

    def base(name):
        lo, hi = lim(name)
        if ends:
            return lo if ends[_GROUP[name]] == "lo" else hi
        return rng.uniform(lo, hi)

    def edge(name, b):
        if ends:
            return b
        lo, hi = lim(name)
        return min(hi, max(lo, b + rng.uniform(-JITTER, JITTER)))

    out = []
    H, L = 1 << 16, 0

    def put(level, ms):
        out.extend([level] * clk(ms))

    out.extend([H] * 1000)
    prev_src = None
    for m in msgs:
        # per message: the initiator's (and follower's) timer settings
        p = {name: base(name) for name in LIM}
        if prev_src is not None:
            n_free = 7 if m["initiator"] == prev_src else 5    # sec. 9.1 signal free time
            put(H, n_free * NOMINAL_BIT + p["gap_extra"])
        prev_src = m["initiator"]
        sl, st = edge("start_low", p["start_low"]), edge("start_total", p["start_total"])
        put(L, sl)
        put(H, st - sl)
        blocks = _blocks(m)
        for i, byte in enumerate(blocks):
            eom = 1 if i == len(blocks) - 1 else 0
            bits = [(byte >> (7 - k)) & 1 for k in range(8)] + [eom]
            for bit in bits:
                lo = edge("low1", p["low1"]) if bit else edge("low0", p["low0"])
                tot = edge("total", p["total"])
                put(L, lo)
                put(H, tot - lo)
            # ACK bit: the initiator sends a 1; the follower may stretch the low
            lo = edge("low1", p["low1"])
            if _ack_is_low(m):
                lo = edge("ack_low", p["ack_low"])
            tot = edge("total", p["total"])
            put(L, lo)
            put(H, tot - lo)
    return out
