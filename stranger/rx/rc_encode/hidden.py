"""Receive-round hidden test for rc_encode (EV1527-type learning-code remote
encoder, "xx1527" line coding).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Clock: one sample per chip clock, 50 MHz. The longest signal (slow corner,
10 messages, T = 400 us) is about 28 M clocks, inside 40 M.

Signal bits: the encoder's DOUT line enters on ui_in[0] (bit 16), idle low.
The chip only listens: an EV1527 never waits for any reply.

What one code word looks like on the wire (EV1527 datasheet, "code word" /
"code bits"; T = one bit unit, a fixed number of encoder oscillator cycles):
    bit 0 : high 1T, low 3T          bit 1 : high 3T, low 1T
    24 bits: address C0..C19 (C0 first), then data D0..D3 (D0 first)
    sync   : high 1T, low 31T
The encoder repeats code words back to back while a key is held, so on a
continuous stream every word is bounded by sync pulses; the stream here
starts at the first data bit after idle and every word is followed by its
sync pulse (the sync of a back-to-back word is the next word's preamble).
"""

import math

DECODER = "rc_encode"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {"linecoding": "xx1527", "remote": "none"}
STACK = ()
ANNOTATION = "code-word-addr"      # the 20-bit address: most of the 24 bits
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 10

# Timing (see NOTES.md for the reasons)
T_MIN_US, T_MAX_US = 300.0, 400.0  # bit unit T; nominal 350 us
DUTY_DIST = 0.05                   # every high pulse widened/narrowed by up to 0.05 T
JITTER_US = 0.5                    # independent jitter of every edge, +-0.5 us
EXTRA_GAP_MAX_US = 4000.0          # extra idle after a sync low (new key press), 0..4 ms
LEAD_MIN, LEAD_MAX = 1000, 50_000  # idle clocks before the first word

CORNERS = ["fast", "slow"]


def messages(rng):
    """N_MESSAGES code words: {"address": 20-bit int, bit i = C_i (C0 sent
    first), "data": 4-bit int, bit i = D_i (D0 sent first)}."""
    special_addr = [0x00000, 0xFFFFF, 0x55555, 0xAAAAA, 0x00001, 0x80000]
    special_data = [0x0, 0xF, 0x1, 0x8, 0x5, 0xA, 0x2, 0x4]
    msgs = []
    # two extremes, chosen per seed
    a1, a2 = rng.sample(special_addr, 2)
    msgs.append({"address": a1, "data": rng.choice(special_data)})
    msgs.append({"address": a2, "data": rng.choice(special_data)})
    while len(msgs) < N_MESSAGES:
        if rng.random() < 0.2 and len(msgs) < N_MESSAGES:
            msgs.append(dict(msgs[-1]))          # key held: same word again
            continue
        msgs.append({"address": rng.getrandbits(20), "data": rng.getrandbits(4)})
    # one learnt remote pressing several keys: same address, different data
    k = rng.randrange(2, N_MESSAGES - 1)
    msgs[k + 1] = {"address": msgs[k]["address"], "data": (msgs[k]["data"] ^ 0x9) & 0xF}
    return msgs


def payload_bits(msg):
    """20 address bits + 4 data bits."""
    return 24


def expected(msgs):
    out = []
    for m in msgs:
        a = m["address"]
        out.append("Address 0x%X %X %X" % (a & 0xFF, (a >> 8) & 0xFF, a >> 16))
    return out


def _word_bits(m):
    return [(m["address"] >> i) & 1 for i in range(20)] + \
           [(m["data"] >> i) & 1 for i in range(4)]


def stimulus(msgs, rng, corner=None):
    clk_us = 1e6 / SAMPLERATE
    hi, lo = 1 << CHANNELS["data"], 0

    if corner == "fast":
        lead = LEAD_MIN
    elif corner == "slow":
        lead = LEAD_MAX
    else:
        lead = rng.randint(LEAD_MIN, LEAD_MAX)

    # edges as (time in clocks, level after edge); time 0 = start of first word
    edges = []
    t_us = 0.0
    for n, m in enumerate(msgs):
        if corner == "fast":
            T, dist = T_MIN_US, -DUTY_DIST
        elif corner == "slow":
            T, dist = T_MAX_US, DUTY_DIST
        else:
            T = rng.uniform(T_MIN_US, T_MAX_US)
            dist = rng.uniform(-DUTY_DIST, DUTY_DIST)
        d = dist * T
        pulses = []                               # (high units, low units)
        for b in _word_bits(m):
            pulses.append((3, 1) if b else (1, 3))
        pulses.append((1, 31))                    # sync
        for hu, lu in pulses:
            rise = t_us
            fall = t_us + hu * T + d
            t_us += (hu + lu) * T
            if corner == "fast":                  # highs shortest
                jr, jf = JITTER_US, -JITTER_US
            elif corner == "slow":                # highs longest
                jr, jf = -JITTER_US, JITTER_US
            else:
                jr = rng.uniform(-JITTER_US, JITTER_US)
                jf = rng.uniform(-JITTER_US, JITTER_US)
            edges.append((rise + jr, hi))
            edges.append((fall + jf, lo))
        # idle after the sync low: back to back (key held) or a new press
        if n < len(msgs) - 1:
            if corner == "fast":
                extra = 0.0
            elif corner == "slow":
                extra = EXTRA_GAP_MAX_US
            else:
                extra = 0.0 if rng.random() < 0.5 else rng.uniform(0.0, EXTRA_GAP_MAX_US)
            t_us += extra
    end_us = t_us

    total = lead + int(math.ceil(end_us / clk_us)) + 1
    sig = [lo] * total
    # paint levels between edges
    pos = [lead + int(round(e / clk_us)) for e, _ in edges]
    for i, (p, (_, lev)) in enumerate(zip(pos, edges)):
        q = pos[i + 1] if i + 1 < len(pos) else total
        if lev:
            sig[p:q] = [hi] * (q - p)
    assert sig[-1] == lo and all(v == lo for v in sig[:1000])
    return sig
