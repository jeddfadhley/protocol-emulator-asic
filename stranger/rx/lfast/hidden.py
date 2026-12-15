"""Receive-round hidden test for lfast (NXP LFAST / Infineon HSCT frames).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Clock: one sample per chip clock, 50 MHz. LFAST low-speed mode, 5 Mbit/s:
10 clocks per bit.

Signal bits: TXP (the positive leg of the LVDS pair, logic level) on
ui_in[0] (bit 16). The chip only listens: nothing waits for a reply.
"""
import math

DECODER = "lfast"
CHANNELS = {"data": 16}  # ui_in[0]
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "payload"   # one text per payload byte of data-channel frames
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000     # 1,000 bit times of idle: the decoder closes the last frame

N_MESSAGES = 12          # nominal; messages() draws 10..14

# ---- protocol constants (TC27x UM v2.2 ch. 20 HSCT; NXP AN5134) -------------
SYNC = 0xA84B                       # 16-bit sync field, sent MSB first
SIZE_CODES = {1: 0b000, 4: 0b001, 8: 0b010, 12: 0b011,
              16: 0b100, 32: 0b101, 64: 0b110, 36: 0b111}   # bytes -> header code
DATA_CHANNELS = list(range(4, 12))  # logical channel types 0100..1011 (data A..H)

# ---- timing (see NOTES.md) ---------------------------------------------------
BIT_RATE = 5e6                      # LFAST low-speed mode
NOMINAL_T = SAMPLERATE / BIT_RATE   # 10 clocks per bit
PPM = 100e-6                        # sender reference-clock tolerance, +-100 ppm
JITTER = 0.05                       # +-1 ns per edge (0.05 clock)
GAP_MIN, GAP_MAX = 16, 40           # idle bit times after the stop/sleep bit
PHASE_MIN, PHASE_MAX = 0.15, 0.85   # frame start, fraction of a clock (see NOTES)
LEAD = 1_000                        # idle clocks before the first frame's gap


def _frame_bits(msg):
    """The bits of one frame, in wire order: sync, header, payload, sleep bit."""
    bits = [(SYNC >> (15 - i)) & 1 for i in range(16)]
    header = SIZE_CODES[len(msg["payload"])] << 5 | msg["channel"] << 1 | msg["cts"]
    bits += [(header >> (7 - i)) & 1 for i in range(8)]
    for b in msg["payload"]:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    bits.append(0)                  # sleep bit: no LVDS sleep request
    return bits


def _decodable(msg):
    """The reference decoder times out after 9.4 bit times while it is
    between the sync field and the first payload bit: no run of equal bits
    that starts at bit 14..24 of the frame may be longer than 9 bits. The
    protocol has no such rule; it only limits which messages can be proven
    with sigrok's decoder (NOTES.md)."""
    bits = _frame_bits(msg)
    s = 0
    while s < len(bits):
        e = s
        while e < len(bits) and bits[e] == bits[s]:
            e += 1
        if 14 <= s <= 24 and e - s > 9:
            return False
        s = e
    return True


def _pattern(rng, kind, n):
    if kind == "random":
        return [rng.randrange(256) for _ in range(n)]
    if kind == "zeros":
        return [0x00] * n
    if kind == "ones":
        return [0xFF] * n
    if kind == "alt":
        a = rng.choice([0x55, 0xAA])
        return [a] * n
    if kind == "walk":
        return [(1 << (i % 8)) if rng.random() < 0.5 else (0xFF ^ (1 << (i % 8)))
                for i in range(n)]
    if kind == "edge":
        return [rng.choice([0x00, 0xFF, 0x01, 0x80, 0x7F, 0xFE]) for _ in range(n)]
    raise ValueError(kind)


def messages(rng):
    """10..14 data-channel frames. Every payload size (all 8 header codes),
    every data channel (4..11) and both CTS values appear; payloads are
    random, all-0x00/all-0xFF (after the first byte), alternating bits, walking
    bits and extreme bytes."""
    n = rng.randint(10, 14)
    sizes = list(SIZE_CODES)
    sizes += [rng.choice(list(SIZE_CODES)) for _ in range(n - len(sizes))]
    rng.shuffle(sizes)
    chans = DATA_CHANNELS[:]
    chans += [rng.choice(DATA_CHANNELS) for _ in range(n - len(chans))]
    rng.shuffle(chans)
    cts = [0, 1] + [rng.randrange(2) for _ in range(n - 2)]
    rng.shuffle(cts)
    kinds = ["random", "zeros", "ones", "alt", "walk", "edge"]
    kinds += [rng.choice(["random", "random", "edge", "walk"]) for _ in range(n - len(kinds))]
    rng.shuffle(kinds)
    msgs = []
    for size, ch, c, kind in zip(sizes, chans, cts, kinds):
        payload = _pattern(rng, kind, size)
        msg = {"channel": ch, "cts": c, "payload": payload}
        # only the first payload byte can make a frame undecodable by sigrok
        while not _decodable(msg):
            msg["payload"][0] = rng.randrange(256)
        msgs.append(msg)
    return msgs


def payload_bits(msg):
    """8 per payload byte, 4 for the channel type, 1 for CTS (the size code is
    implied by the number of bytes)."""
    return 8 * len(msg["payload"]) + 4 + 1


def expected(msgs):
    return ["{:02X}".format(b) for m in msgs for b in m["payload"]]


# fast: highest bit rate, shortest gap, '1' pulses widened by the jitter,
#       frame start early in the clock.  slow: the opposite.
# fast_narrow / slow_wide: the same rate and gap ends with the other
#       pulse-width distortion and frame phase.
CORNERS = ["fast", "slow", "fast_narrow", "slow_wide"]
_CORNER = {
    #             rate  gap      rise   fall   phase
    "fast":        (+1, GAP_MIN, -1, +1, PHASE_MIN),
    "fast_narrow": (+1, GAP_MIN, +1, -1, PHASE_MAX),
    "slow":        (-1, GAP_MAX, +1, -1, PHASE_MAX),
    "slow_wide":   (-1, GAP_MAX, -1, +1, PHASE_MIN),
}


def stimulus(msgs, rng, corner=None):
    if corner is not None:
        rate_s, gap_c, rise_s, fall_s, phase_c = _CORNER[corner]
        T = NOMINAL_T / (1 + rate_s * PPM)
    else:
        T = NOMINAL_T / (1 + rng.uniform(-PPM, PPM))   # one crystal per sender
    edges = []                      # (time in clocks, new level)
    t = float(LEAD)
    level = 0
    for msg in msgs:
        gap = gap_c if corner else rng.randint(GAP_MIN, GAP_MAX)
        phase = phase_c if corner else rng.uniform(PHASE_MIN, PHASE_MAX)
        t0 = math.floor(t + gap * T) + phase
        bits = _frame_bits(msg)
        for i, b in enumerate(bits):
            if b != level:
                if corner:
                    j = JITTER * (rise_s if b else fall_s)
                else:
                    j = rng.uniform(-JITTER, JITTER)
                edges.append((t0 + i * T + j, b))
                level = b
        if level:                   # sleep bit is 0, so the line is low here
            raise AssertionError("frame does not end low")
        t = t0 + len(bits) * T
    end = math.ceil(t + (gap_c if corner else rng.randint(GAP_MIN, GAP_MAX)) * T)
    sig = []
    lvl = 0
    hi = 1 << CHANNELS["data"]
    for when, b in edges:
        n = math.ceil(when)
        sig.extend([hi if lvl else 0] * (n - len(sig)))
        lvl = b
    sig.extend([hi if lvl else 0] * (end - len(sig)))
    return sig
