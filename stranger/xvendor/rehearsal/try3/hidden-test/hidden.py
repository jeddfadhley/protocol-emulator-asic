"""Receive-round hidden test for wiegand (Wiegand reader interface, receive side).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

The sender is a Wiegand card/keypad reader (SIA AC-01-1996.10, "Access
Control Standard Protocol for the 26-Bit Wiegand Reader Interface"): two
open-collector data lines, DATA0 and DATA1, pulled up (idle high). A 0 bit
is a low pulse on DATA0, a 1 bit a low pulse on DATA1. Pulse width Tpw is
20-100 us, pulse interval Tpi (leading edge to leading edge) 200 us-20 ms.
A message ends when the lines stay idle; messages are separated by 40-60 ms
of idle (no spec value; see NOTES.md).

Clock: the slow corner (Tpi = 20 ms) makes one 26-bit card frame half a
second long, so even 4 card frames cannot fit 40,000,000 clocks at 50 MHz
(0.8 s). 10 MHz does not fit the 10 messages below either (5.6 s at the
slow corner), so SAMPLERATE = 5 MHz (one clock = 200 ns; the shortest pulse,
20 us, is 100 clocks).
"""

DECODER = "wiegand"
CHANNELS = {"d0": 16, "d1": 17}          # DATA0 on ui_in[0], DATA1 on ui_in[1]
OPTIONS = {"active": "low", "bitwidth_ms": 32}   # 32 ms > Tpi max 20 ms; < gap min 40 ms
STACK = ()
ANNOTATION = "state"                     # "<n> bits <bitstring>": the whole frame
SAMPLERATE = 5e6
TAIL_CLOCKS = 1_000                      # the signal already ends with >= 40 ms of idle

N_MESSAGES = 10

IDLE = (1 << 16) | (1 << 17)
D0_LOW = 1 << 17                         # DATA0 pulled low, DATA1 idle high
D1_LOW = 1 << 16                         # DATA1 pulled low, DATA0 idle high

# Timing (seconds). SIA AC-01 timing table: Tpw 20-100 us, Tpi 200 us-20 ms.
TPW_MIN, TPW_MAX = 20e-6, 100e-6
TPI_MIN, TPI_MAX = 200e-6, 20e-3
GAP_MIN, GAP_MAX = 40e-3, 60e-3          # idle from last leading edge to next first edge
LEAD_MIN, LEAD_MAX = 1e-3, 5e-3          # idle before the first message
JITTER = 0.05                            # per-pulse variation of Tpw and Tpi (+-5 %)


def _bits(value, width):
    return format(value, "0%db" % width) if width else ""


def _parity_frame(data_bits):
    """Card frame: even parity over the first half of the data bits, the data
    (MSB first), odd parity over the second half (H10301 for 26 bits, and the
    same scheme for 34 and 37 bits; for an odd data length the halves share
    the middle bit, as in H10304)."""
    n = len(data_bits)
    half = (n + 1) // 2
    first, second = data_bits[:half], data_bits[n - half:]
    pe = first.count("1") % 2                 # makes the first half + pe even
    po = 1 - second.count("1") % 2            # makes the second half + po odd
    return str(pe) + data_bits + str(po)


def card26(fc, cn):
    return _parity_frame(_bits(fc, 8) + _bits(cn, 16))


def card34(fc, cn):
    return _parity_frame(_bits(fc, 16) + _bits(cn, 16))


def card37(fc, cn):
    return _parity_frame(_bits(fc, 16) + _bits(cn, 19))


def key4(k):
    return _bits(k, 4)


def key8(k):
    return _bits(15 - k, 4) + _bits(k, 4)    # complement nibble, then the key


def messages(rng):
    """10 frames as bit strings ('0'/'1', in the order sent): four 26-bit
    (all-zero fields, all-ones fields, two random), two 34-bit, two 37-bit
    (one each at extreme fields), one 4-bit and one 8-bit keypad burst."""
    m = [
        card26(0, 0),
        card26(255, 65535),
        card26(rng.randrange(256), rng.randrange(65536)),
        card26(rng.randrange(1, 255), rng.randrange(1, 65535)),
        card34(rng.choice([0, 65535]), rng.choice([0, 65535])),
        card34(rng.randrange(65536), rng.randrange(65536)),
        card37(rng.choice([0, 65535]), rng.choice([0, 524287])),
        card37(rng.randrange(65536), rng.randrange(524288)),
        key4(rng.randrange(12)),               # 0-9, * = 10, # = 11
        key8(rng.randrange(12)),
    ]
    rng.shuffle(m)
    return m


def payload_bits(msg):
    return len(msg)


def expected(msgs):
    return ["%d bits %s" % (len(m), m) for m in msgs]


CORNERS = ["fast", "slow", "fast_wide", "slow_narrow"]
_CORNER = {  # (Tpi, Tpw, gap, lead)
    "fast": (TPI_MIN, TPW_MIN, GAP_MIN, LEAD_MIN),
    "slow": (TPI_MAX, TPW_MAX, GAP_MAX, LEAD_MAX),
    "fast_wide": (TPI_MIN, TPW_MAX, GAP_MIN, LEAD_MIN),     # 50 % duty
    "slow_narrow": (TPI_MAX, TPW_MIN, GAP_MAX, LEAD_MAX),   # 0.1 % duty
}


def stimulus(msgs, rng, corner=None):
    clk = lambda t: int(round(t * SAMPLERATE))    # noqa: E731

    def clamp(x, lo, hi):
        return min(hi, max(lo, x))

    def jit(nom, lo, hi):
        return clamp(nom * rng.uniform(1 - JITTER, 1 + JITTER), lo, hi)

    if corner is not None:
        tpi, tpw, gap, lead = _CORNER[corner]
    sig = []
    lead_t = lead if corner else rng.uniform(LEAD_MIN, LEAD_MAX)
    sig += [IDLE] * clk(lead_t)
    for m in msgs:
        if corner is None:
            # one reader's settings, drawn per message; Tpi log-uniform over
            # its 100:1 range (real readers cluster around 0.5-2 ms)
            tpi_nom = TPI_MIN * (TPI_MAX / TPI_MIN) ** rng.random()
            tpw_nom = rng.uniform(TPW_MIN, TPW_MAX)
            gap_t = rng.uniform(GAP_MIN, GAP_MAX)
        for i, b in enumerate(m):
            if corner is None:
                w = jit(tpw_nom, TPW_MIN, TPW_MAX)
                p = jit(tpi_nom, TPI_MIN, TPI_MAX)
            else:
                w, p, gap_t = tpw, tpi, gap
            period = gap_t if i == len(m) - 1 else p
            nw, np_ = clk(w), clk(period)
            sig += [D1_LOW if b == "1" else D0_LOW] * nw
            sig += [IDLE] * (np_ - nw)
    return sig
