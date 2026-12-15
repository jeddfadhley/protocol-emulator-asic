"""Receive-round hidden test for ir_rc6 (Philips RC-6, mode 0).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Clock: one sample per chip clock, 50 MHz. The slowest signal (12 messages at
the "slow" corner, 14 ms gaps) is about 23 M clocks, under the 40 M limit.

Signal: one line, the demodulated output of an IR receiver module (the
envelope of the 36 kHz bursts), active low: idle high, low while carrier is
present. It enters on ui_in[0] (bit 16). The chip only listens; RC-6 has no
reply of any kind.

RC-6 mode 0 frame (time unit t = 16 carrier periods = 444.44 us at 36 kHz):
  leader      6t mark, 2t space
  start bit   "1", 2t
  mode bits   3 bits, 2t each, MSB first (000 for mode 0)
  trailer     the toggle bit, 4t (double length)
  control     8-bit address, MSB first, 2t per bit
  information 8-bit command, MSB first, 2t per bit
  then at least 6t signal-free time.
Bit coding (Manchester, RC-6 convention): "1" = mark then space, "0" = space
then mark, each half one unit (two units for the trailer bit).
"""

DECODER = "ir_rc6"
CHANNELS = {"ir": 16}            # ui_in[0]
OPTIONS = {"polarity": "active-low"}
STACK = ()
ANNOTATION = "command"           # the 8-bit information field (key code)
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12                  # at most; messages() draws 10 to 12

# ---- timing (see NOTES.md) ------------------------------------------------
CARRIER_HZ = 36_000.0            # RC-6 carrier
CYCLES_PER_T = 16                # t = 16 carrier periods = 444.44 us
CLOCK_TOL = 0.03                 # sender time base: +-3 % (per message)
STRETCH_MAX = 3.0                # receiver-module mark stretch: 0..3 carrier periods (per message)
JITTER = 0.5                     # per edge: +-0.5 carrier period
GAP_MIN_S = 7.0e-3                # signal-free time after a frame (spec min 6t = 2.667 ms; see NOTES)
GAP_MAX_S = 14.0e-3               # longest drawn signal-free time
LEAD_IDLE = 2_000                # idle clocks before the first frame


def messages(rng):
    """10-12 RC-6 mode-0 frames: {"toggle": 0/1, "address": 0-255,
    "command": 0-255}. The toggle behaves as a remote's: it stays the same
    for a repeated frame of a held key and flips for a new key press."""
    n = rng.randint(10, N_MESSAGES)
    extremes = [0x00, 0xFF, 0x80, 0x01, 0x7F, 0xAA, 0x55]
    msgs = []
    toggle = rng.randint(0, 1)
    for i in range(n):
        if i > 0 and rng.random() < 0.25:
            # held key: the same frame again, toggle unchanged
            msgs.append(dict(msgs[-1]))
            continue
        toggle ^= 1 if i > 0 else 0
        if i < 2:
            addr = [0x00, 0xFF][i] if rng.random() < 0.8 else rng.randint(0, 255)
            cmd = [0xFF, 0x00][i] if rng.random() < 0.8 else rng.randint(0, 255)
        elif rng.random() < 0.3:
            addr, cmd = rng.choice(extremes), rng.choice(extremes)
        else:
            addr, cmd = rng.randint(0, 255), rng.randint(0, 255)
        msgs.append({"toggle": toggle, "address": addr, "command": cmd})
    # make sure both toggle values appear
    if len({m["toggle"] for m in msgs}) < 2:
        msgs[-1] = dict(msgs[-1], toggle=1 - msgs[-1]["toggle"])
    return msgs


def payload_bits(msg):
    """1 toggle bit + 8 address bits + 8 command bits."""
    return 17


def expected(msgs):
    return ["Data: %02X" % m["command"] for m in msgs]


CORNERS = ["fast", "slow", "fast_wide", "slow_narrow"]
_CORNER = {
    # name: (clock factor, stretch in carrier periods, jitter sign on marks, gap)
    "fast": (1 - CLOCK_TOL, 0.0, -1, GAP_MIN_S),
    "slow": (1 + CLOCK_TOL, STRETCH_MAX, +1, GAP_MAX_S),
    "fast_wide": (1 - CLOCK_TOL, STRETCH_MAX, +1, GAP_MIN_S),
    "slow_narrow": (1 + CLOCK_TOL, 0.0, -1, GAP_MAX_S),
}


def _halves(msg):
    """The frame as (level, units) with level 1 = mark, in units of t."""
    seq = [(1, 6), (0, 2)]

    def bit(b, w):
        seq.extend([(1, w), (0, w)] if b else [(0, w), (1, w)])

    bit(1, 1)                                   # start bit
    for b in (0, 0, 0):                          # mode 0
        bit(b, 1)
    bit(msg["toggle"], 2)                        # trailer bit, double length
    for v in (msg["address"], msg["command"]):
        for k in range(7, -1, -1):
            bit((v >> k) & 1, 1)
    # merge equal neighbours into marks and spaces
    out = []
    for lv, u in seq:
        if out and out[-1][0] == lv:
            out[-1] = (lv, out[-1][1] + u)
        else:
            out.append((lv, u))
    return out


def stimulus(msgs, rng, corner=None):
    idle, active = 1 << CHANNELS["ir"], 0
    fs = SAMPLERATE
    marks = []                                   # (start, end) in seconds
    t0 = LEAD_IDLE / fs
    if corner is None:
        t0 += rng.uniform(0, 1e-3)
    for msg in msgs:
        if corner is None:
            k = rng.uniform(1 - CLOCK_TOL, 1 + CLOCK_TOL)
            stretch = rng.uniform(0, STRETCH_MAX)
            gap = rng.uniform(GAP_MIN_S, GAP_MAX_S)
        else:
            k, stretch, jsign, gap = _CORNER[corner]
        cyc = k / CARRIER_HZ                     # one carrier period of this sender
        unit = CYCLES_PER_T * cyc
        t = t0
        last_end = t0
        for lv, u in _halves(msg):
            if lv == 1:
                if corner is None:
                    js, je = rng.uniform(-JITTER, JITTER), rng.uniform(-JITTER, JITTER)
                else:
                    js, je = -jsign * JITTER, jsign * JITTER
                s = t + js * cyc
                e = t + u * unit + (stretch + je) * cyc
                marks.append((s, e))
                last_end = e
            t += u * unit
        # signal-free time, measured on the pin from the end of the last mark
        t0 = max(t, last_end) + gap
    total = int(round(t0 * fs)) + 1
    sig = [idle] * total
    for s, e in marks:
        a, b = int(round(s * fs)), int(round(e * fs))
        sig[a:b] = [active] * (b - a)
    return sig
