"""Receive-round hidden test for dsi (Tridonic DSI, Digital Serial Interface).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Clock: one sample per chip clock, 50 MHz.

Signal: one line, DSI, on ui_in[0] (bit 16). The line idles HIGH (bus
voltage present); the sender pulls it low. One DSI frame = start bit +
8 data bits (the dimming level, MSB first), biphase (Manchester) coded,
half-bit time TE = 833.3 us (1200 half-bits/s, 600 bit/s), then the line
stays high (stop condition + settling time) until the next frame.
Bit coding on the wire: a 1 is low then high (rising edge mid-bit), a 0 is
high then low (falling edge mid-bit); the start bit is a 0, so a frame
starts with the line's first falling edge in the middle of the start bit.
"""

DECODER = "dsi"
CHANNELS = {"dsi": 16}                  # ui_in[0]
OPTIONS = {"polarity": "active-low"}    # line idles high, low = bus pulled down
STACK = ()
ANNOTATION = "raw"                      # start bit and the full data byte in hex
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 9

IDLE, ACTIVE = 1 << 16, 0               # line high / line pulled low
TE = SAMPLERATE * 833.333e-6 / 1.0      # nominal half-bit, clocks (41,666.7)
TE_TOL = 0.10                           # each half-bit 0.9 .. 1.1 TE
JITTER = 0.02                           # per half-bit variation around the frame's TE
GAP_MIN_TE, GAP_MAX_TE = 22, 30         # idle from end of last data bit to next frame
LEAD = 2_000                            # idle clocks before the first frame


def messages(rng):
    """Nine DSI forward frames; one message = the 8-bit level (int 0..255)."""
    fixed = [0x00, 0xFF, rng.choice([0x55, 0xAA]), rng.choice([0x01, 0x80]),
             rng.choice([0x7F, 0xFE])]
    msgs = fixed + [rng.randrange(256) for _ in range(N_MESSAGES - len(fixed))]
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    return 8


def expected(msgs):
    out = []
    for m in msgs:
        out += ["Startbit: 0", "Data: %02X" % m]
    return out


CORNERS = ["fast", "slow"]


def _halves(level):
    """The 18 half-bit line levels of one frame (start bit 0, data MSB first)."""
    bits = [0] + [(level >> (7 - i)) & 1 for i in range(8)]
    out = []
    for b in bits:
        out += [ACTIVE, IDLE] if b else [IDLE, ACTIVE]
    return out


def stimulus(msgs, rng, corner=None):
    if corner not in (None, "fast", "slow"):
        raise ValueError(corner)
    sig = [IDLE] * LEAD
    t = float(LEAD)            # exact time (clocks) of the current position
    n = LEAD                   # samples emitted

    def emit_until(level, t_end):
        nonlocal n
        k = int(round(t_end)) - n
        if k > 0:
            sig.extend([level] * k)
            n += k

    for m in msgs:
        if corner == "fast":
            te = TE * (1 - TE_TOL)
        elif corner == "slow":
            te = TE * (1 + TE_TOL)
        else:
            te = TE * rng.uniform(1 - TE_TOL + JITTER, 1 + TE_TOL - JITTER)
        for lv in _halves(m):
            if corner is None:
                d = te * (1 + rng.uniform(-JITTER, JITTER))
                d = min(max(d, TE * (1 - TE_TOL)), TE * (1 + TE_TOL))
            else:
                d = te
            t += d
            emit_until(lv, t)
        # stop condition + settling time: line high until the next frame
        if corner == "fast":
            g = GAP_MIN_TE * TE
        elif corner == "slow":
            g = GAP_MAX_TE * TE
        else:
            g = rng.uniform(GAP_MIN_TE, GAP_MAX_TE) * TE
        t += g
        emit_until(IDLE, t)
    return sig
