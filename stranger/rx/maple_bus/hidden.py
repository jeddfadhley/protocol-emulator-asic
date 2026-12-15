"""Receive-round hidden test for maple_bus (SEGA Dreamcast Maple bus).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly the names below.

Spec used (public, by Marcus Comstedt): "Maple bus" (http://mc.pp.se/dc/maplebus.html:
frame layout, header word, command codes, addressing, checksum) and "Maple
wire protocol" (http://mc.pp.se/dc/maplewire.html: the two lines, start and
end patterns, the alternating clock/data phases, byte and bit order).
See NOTES.md for every decision.

Clock: one sample per chip clock, 50 MHz.

Signal: SDCKA on ui_in[0] (bit 16), SDCKB on ui_in[1] (bit 17); both idle
high (the bus is pulled up). The chip only listens.
"""
import math

DECODER = "maple_bus"
CHANNELS = {"sdcka": 16, "sdckb": 17}    # ui_in[0], ui_in[1]
OPTIONS = {}                             # the decoder has no options
STACK = ()
ANNOTATION = "data"                      # the data bytes: by far most of the content
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

A = 1 << CHANNELS["sdcka"]
B = 1 << CHANNELS["sdckb"]
IDLE = A | B
NS = SAMPLERATE / 1e9                    # clocks per ns

# Timing (NOTES.md "Timing"): all in ns.
BIT_MIN, BIT_MAX = 480.0, 1000.0         # one bit (clock fall to next clock fall)
BIT_STEP = 0.10                          # a bit may differ by up to 10 % from the frame's nominal
HOLD_MIN, HOLD_MAX = 0.25, 0.50          # lines change this fraction of a bit after a clock fall
GAP_MIN, GAP_MAX = 2_000.0, 200_000.0    # idle (both high) between frames
LEAD_NS = 40_000.0                       # idle before the first frame (2,000 clocks)

COMMANDS = [0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C,
            0x0D, 0x0E, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF]


def messages(rng):
    """Each message: {"command": 0-255, "recipient": 0-255, "sender": 0-255,
    "data": [32-bit words, 0..255 of them]}. The length byte is len(data);
    the checksum is a check field and is not part of the message."""
    lengths = [0, 255, 1] + [rng.choice([rng.randint(2, 8), rng.randint(2, 48)])
                             for _ in range(N_MESSAGES - 3)]
    rng.shuffle(lengths)
    special_words = [0x00000000, 0xFFFFFFFF, 0x80000001, 0x7FFFFFFE, 0x55AA55AA]
    msgs = []
    for i, n in enumerate(lengths):
        if i % 3 == 0:
            cmd = rng.randrange(256)                 # any 8-bit value
        else:
            cmd = rng.choice(COMMANDS)               # a defined command or error code
        if i == 0:
            rcp, snd = 0x00, 0xFF
        elif i == 1:
            rcp, snd = 0xFF, 0x00
        else:
            rcp, snd = rng.randrange(256), rng.randrange(256)
        words = []
        for _ in range(n):
            if rng.random() < 0.1:
                words.append(rng.choice(special_words))
            else:
                words.append(rng.getrandbits(32))
        msgs.append({"command": cmd, "recipient": rcp, "sender": snd, "data": words})
    return msgs


def payload_bits(msg):
    """The header word (command, recipient, sender, length: 32 bits) plus 32
    bits per data word. The checksum is not counted."""
    return 32 + 32 * len(msg["data"])


def frame_bytes(msg):
    """The bytes in wire order: every 32-bit word least significant byte
    first; the header word is command<<24 | recipient<<16 | sender<<8 |
    length; then the data words; then the XOR of all preceding bytes."""
    words = [msg["command"] << 24 | msg["recipient"] << 16 | msg["sender"] << 8
             | len(msg["data"])] + list(msg["data"])
    out = []
    for w in words:
        out += [w & 0xFF, w >> 8 & 0xFF, w >> 16 & 0xFF, w >> 24 & 0xFF]
    x = 0
    for b in out:
        x ^= b
    return out + [x]


def expected(msgs):
    out = []
    for m in msgs:
        for b in frame_bytes(m)[4:-1]:
            out.append("Data: %02X" % b)
    return out


CORNERS = ["fast", "slow"]


def _params(rng, corner):
    """Per-frame timing: nominal bit time, hold fraction; per-bit draw."""
    if corner == "fast":
        return BIT_MIN, HOLD_MIN, (lambda: BIT_MIN), (lambda: HOLD_MIN), (lambda: GAP_MIN)
    if corner == "slow":
        return BIT_MAX, HOLD_MAX, (lambda: BIT_MAX), (lambda: HOLD_MAX), (lambda: GAP_MAX)
    if corner is not None:
        raise ValueError(f"unknown corner {corner!r}")
    nom = rng.uniform(BIT_MIN, BIT_MAX)
    hold = rng.uniform(HOLD_MIN, HOLD_MAX)

    def bit():
        return min(BIT_MAX, max(BIT_MIN, nom * rng.uniform(1 - BIT_STEP, 1 + BIT_STEP)))

    def hld():
        return min(HOLD_MAX, max(HOLD_MIN, hold + rng.uniform(-0.05, 0.05)))

    def gap():
        # log-uniform: short and long turnarounds both occur
        return math.exp(rng.uniform(math.log(GAP_MIN), math.log(GAP_MAX)))
    return nom, hold, bit, hld, gap


def stimulus(msgs, rng, corner=None):
    """Both lines as a sender on the Maple bus drives them (maplewire.html):
    start pattern (SDCKA low, SDCKB pulses low 4 times, SDCKA high), the
    frame's bits MSB first alternating SDCKA-clock/SDCKB-data and
    SDCKB-clock/SDCKA-data, end pattern (SDCKB low, SDCKA pulses low twice,
    SDCKB high), then idle with both lines high."""
    events = []                     # (time in ns, line mask, value)
    t = LEAD_NS
    for idx, m in enumerate(msgs):
        _, _, bit_t, hold_f, gap = _params(rng, corner)   # each frame: its own sender timing
        # --- start pattern: SDCKA falls with SDCKB high; SDCKB pulses low 4x
        events.append((t, A, 0))
        for _ in range(4):
            t += bit_t() / 2
            events.append((t, B, 0))
            t += bit_t() / 2
            events.append((t, B, 1))
        t += bit_t() / 2
        events.append((t, A, 1))     # start pattern ends: SDCKA rises, SDCKB high
        tp = t                       # reference: the last clock edge
        bits = []
        for byte in frame_bytes(m):
            bits += [byte >> (7 - k) & 1 for k in range(8)]
        for k, v in enumerate(bits):
            clk, dat = (A, B) if k % 2 == 0 else (B, A)
            T = bit_t()
            h = T * hold_f()
            # after the hold time: the old clock line takes the new data bit,
            # the old data line goes high to become the clock
            events.append((tp + h, dat, v))
            events.append((tp + h, clk, 1))
            tp += T
            events.append((tp, clk, 0))  # data sampled on this falling edge
        # --- end pattern: the last clock was SDCKB (low). SDCKB stays low,
        # SDCKA goes high, then pulses low twice, then SDCKB rises.
        T = bit_t()
        events.append((tp + T * hold_f(), A, 1))
        t = tp + T
        for _ in range(2):
            events.append((t, A, 0))
            t += bit_t() / 2
            events.append((t, A, 1))
            t += bit_t() / 2
        events.append((t, B, 1))
        t += gap()
    t += LEAD_NS / 4
    # render: one sample per clock
    events.sort(key=lambda e: e[0])
    total = int(round(t * NS)) + 1
    out = []
    state = IDLE
    pos = 0
    for when, line, val in events:
        c = int(round(when * NS))
        if c > pos:
            out.extend([state] * (c - pos))
            pos = c
        state = (state | line) if val else (state & ~line)
    out.extend([state] * (total - pos))
    assert out[0] == IDLE and out[-1] == IDLE
    return out
