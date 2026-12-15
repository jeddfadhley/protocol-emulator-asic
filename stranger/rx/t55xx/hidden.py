"""Receive-round hidden test for t55xx (reader -> tag downlink, T5557/ATA5577).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The signal is the reader's 125 kHz carrier as a logic line on ui_in[0]:
it toggles while the field is on and is held low while the field is off
(field off before the first and after the last frame, and during every
gap). A downlink frame is a start gap followed, for every bit, by a
field-on time (the bit: about 24 field clocks for 0, about 56 for 1) and a
write gap; more than 64 field clocks without a gap ends the frame
(Atmel T5557 datasheet "Writing data into the T5557" / ATA5577C
"Downlink protocol", fixed-bit-length mode). See NOTES.md.

Clock: one sample per chip clock, 50 MHz. One field clock (FC) is 400
clocks at the nominal 125 kHz.
"""

DECODER = "t55xx"
CHANNELS = {"data": 16}            # ui_in[0]
# Every option fixed; the gap thresholds are the spec's minimum gaps
# (Sgap >= 10 FC, Wgap >= 8 FC); the bit windows are the spec's (16-31 FC
# for 0, 48-63 FC for 1); the coil frequency is the nominal 125 kHz.
OPTIONS = {"coilfreq": 125000, "start_gap": 10, "w_gap": 8,
           "w_one_min": 48, "w_one_max": 63, "w_zero_min": 16, "w_zero_max": 31,
           "em4100_decode": "off"}
STACK = ()
ANNOTATION = "bit_value"           # one text per bit: every bit of every frame
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 10

FC_NOM = 400.0                      # clocks per field clock at 125 kHz, 50 MHz

# ---- timing ranges (units: field clocks unless said otherwise) --------------
PERIOD = (398.0, 402.0)             # carrier period in clocks: 125 kHz +-0.5 %
DUTY = (0.45, 0.55)                 # high part of each carrier cycle
JITTER = 4                          # +- clocks on every edge (random timing only)
ON0 = (17, 31)                      # whole carrier cycles of field-on for a 0
ON1 = (49, 63)                      # ... for a 1
SGAP = (10.0, 50.0)                 # start gap, field off
WGAP = (8.0, 30.0)                  # write gap, field off
POWER_UP_MS = (2.5, 4.0)            # field on before the first frame
AFTER_WRITE_MS = (5.6, 7.0)         # field on after a write frame (Tprog)
AFTER_OTHER_MS = (0.6, 1.0)         # field on after any other frame
IDLE_OFF = (1000, 2000)             # clocks of field off at the very start
END_OFF = (1000, 2000)              # clocks of field off at the end

CORNERS = ["fast", "slow", "short_on_long_gap", "long_on_short_gap"]
# corner -> (end for period/duty/on-times/inter-frame, end for gaps)
_CORNER_ENDS = {
    "fast": (0, 0),
    "slow": (1, 1),
    "short_on_long_gap": (0, 1),
    "long_on_short_gap": (1, 0),
}


def _bits(v, n):
    return format(v, "0%db" % n)


def _write38(rng, page, lock, data, addr):
    return "1" + str(page) + str(lock) + _bits(data, 32) + _bits(addr, 3)


def _write70(rng, page, pwd, lock, data, addr):
    return "1" + str(page) + _bits(pwd, 32) + str(lock) + _bits(data, 32) + _bits(addr, 3)


def messages(rng):
    """Each message is one downlink frame: the string of its bits ('0'/'1')
    in the order sent (opcode first, fields MSB first)."""
    r32 = lambda: rng.getrandbits(32)
    p = lambda: rng.randrange(2)
    msgs = [
        "00",                                               # reset command
        "1" + str(p()),                                     # page read
        "1" + str(p()) + "0" + _bits(rng.randrange(8), 3),  # direct access read
        "10" + _bits(r32(), 32),                            # AOR wake-up (password)
        _write38(rng, 0, 0, r32(), 0),                      # config block write
        _write38(rng, p(), 1, 0xFFFFFFFF, 7),               # all ones, lock, addr 7
        _write38(rng, p(), 0, 0x00000000, rng.randrange(8)),  # all zeros
        _write70(rng, 0, r32(), p(), r32(), rng.randrange(8)),  # protected write
        _write70(rng, p(), rng.choice([0, 0xFFFFFFFF]), p(), r32(),
                 rng.choice([0, 7])),                       # extreme password
        rng.choice([_write38(rng, p(), p(), r32(), rng.randrange(8)),
                    _write70(rng, p(), r32(), p(), r32(), rng.randrange(8))]),
    ]
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    """Every bit of the frame (opcode, password, lock, data, address)."""
    return len(msg)


def expected(msgs):
    return [b for m in msgs for b in m]


def _is_write(msg):
    return len(msg) in (38, 70)


def stimulus(msgs, rng, corner=None):
    ends = _CORNER_ENDS[corner] if corner is not None else None

    def pick(rng_range, which, integer=False):
        lo, hi = rng_range
        if ends is not None:
            return (lo, hi)[ends[which]]
        if integer:
            return rng.randint(lo, hi)
        return rng.uniform(lo, hi)

    period = pick(PERIOD, 0)
    duty = pick(DUTY, 0)
    jit = 0 if ends is not None else JITTER
    ms = SAMPLERATE / 1000.0

    edges = []          # (time in clocks, level after edge)
    t = float(pick(IDLE_OFF, 0, True) if ends is None else IDLE_OFF[0])

    def carrier(t, cycles):
        """field on for `cycles` whole carrier cycles starting at t."""
        for k in range(cycles):
            edges.append((t + k * period, 1))
            edges.append((t + k * period + duty * period, 0))
        return t + cycles * period

    def cycles_for(clocks):
        return max(1, int(round(clocks / period)))

    # power-up: field on before the first frame
    t = carrier(t, cycles_for(pick(POWER_UP_MS, 0) * ms))
    for m in msgs:
        t += pick(SGAP, 1) * FC_NOM                         # start gap
        for b in m:
            t = carrier(t, pick(ON1 if b == "1" else ON0, 0, True))
            t += pick(WGAP, 1) * FC_NOM                     # write gap
        after = AFTER_WRITE_MS if _is_write(m) else AFTER_OTHER_MS
        t = carrier(t, cycles_for(pick(after, 0) * ms))
    t_end = t + (pick(END_OFF, 0, True) if ends is None else END_OFF[0])

    n = int(t_end) + 1
    sig = [0] * n
    bit = 1 << CHANNELS["data"]
    times = [int(round(et + (rng.randint(-jit, jit) if jit else 0))) for et, _ in edges]
    for i in range(0, len(times), 2):
        a, b = times[i], times[i + 1]
        sig[a:b] = [bit] * (b - a)
    return sig
