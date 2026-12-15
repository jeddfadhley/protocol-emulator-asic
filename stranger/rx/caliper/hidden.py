"""Receive-round hidden test for caliper (cheap generic digital calipers,
24-bit serial output).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Clock: one sample per chip clock, 50 MHz. The protocol's natural frame
repetition (one frame every 100-150 ms) limits the test to 6 messages so
the longest corner fits 40,000,000 clocks (NOTES.md).

Signal bits: CLK on ui_in[0] (bit 16), DATA on ui_in[1] (bit 17), as seen
by a monitor behind the usual inverting level shifter: CLK idles low and
gives one high pulse per bit; DATA is sampled on the CLK rising edge.
"""

DECODER = "caliper"
CHANNELS = {"clk": 16, "data": 17}
OPTIONS = {"timeout_ms": 10, "unit": "keep", "changes": "no"}
STACK = ()
ANNOTATION = "measurement"
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 6

CLK_BIT = 1 << CHANNELS["clk"]
DATA_BIT = 1 << CHANNELS["data"]

US = SAMPLERATE / 1e6          # clocks per microsecond

# Timing ranges (NOTES.md, "Timing"); all in microseconds unless noted.
PERIOD_US = (10.0, 16.0)       # bit clock period, per frame (RC oscillator)
HIGH_FRAC = (0.25, 0.50)       # CLK high (pulse) time as a fraction of the period
DATA_FRAC = (0.10, 0.50)       # DATA changes this fraction of the low time after CLK falls
JITTER_US = 0.2                # per-edge jitter, +-
FRAME_MS = (100.0, 150.0)      # frame repetition period (start to start)
LEAD_US = (20.0, 1000.0)       # idle before the first frame


def messages(rng):
    """Six frames: value 0..65535 (counts), negative and inch flags."""
    def m(v, neg, inch):
        return {"value": v, "negative": bool(neg), "inch": bool(inch)}
    msgs = [
        m(65535, rng.random() < 0.5, True),                    # full scale, inch
        m(0, False, rng.random() < 0.5),                       # zero
        m(rng.randrange(1, 65535, 2), True, True),             # odd count, negative inch
        m(rng.randrange(0x8000, 0xFFFF), True, False),         # high bit set, negative mm
        m(rng.randrange(1, 0x8000), False, False),             # positive mm
        m(rng.choice([0x5555, 0xAAAA, 0x00FF, 0xFF00, 0x0F0F, 0xF0F0])
          ^ rng.randrange(0, 4), rng.random() < 0.5, rng.random() < 0.5),
    ]
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    """16 value bits + sign flag + unit flag."""
    return 18


def expected(msgs):
    out = []
    for msg in msgs:
        n = msg["value"]
        if msg["negative"]:
            n = -n
        if msg["inch"]:
            out.append("{}in".format(n / 2000))
        else:
            out.append("{}mm".format(n / 100))
    return out


def frame_bits(msg):
    """The 24 bits of one frame in wire order (bit 0 first)."""
    word = msg["value"] & 0xFFFF
    if msg["negative"]:
        word |= 1 << 20
    if msg["inch"]:
        word |= 1 << 23
    return [(word >> i) & 1 for i in range(24)]


CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    def pick(rng_range, fast_end, slow_end):
        if corner == "fast":
            return fast_end
        if corner == "slow":
            return slow_end
        return rng.uniform(*rng_range)

    def jit():
        if corner:
            return 0.0
        return rng.uniform(-JITTER_US, JITTER_US) * US

    sig = []

    def hold(value, clocks):
        n = max(1, int(round(clocks)))
        sig.extend([value] * n)

    idle = 0
    lead = pick(LEAD_US, LEAD_US[0], LEAD_US[1]) * US
    hold(idle, max(1000, lead))
    for k, msg in enumerate(msgs):
        start = len(sig)
        period = pick(PERIOD_US, PERIOD_US[0], PERIOD_US[1]) * US
        hi_frac = pick(HIGH_FRAC, HIGH_FRAC[0], HIGH_FRAC[1])
        d_frac = pick(DATA_FRAC, DATA_FRAC[1], DATA_FRAC[0])
        data = 0
        for b in frame_bits(msg):
            high = period * hi_frac
            low = period - high
            # low phase: DATA changes d_frac into it, then held until CLK rises
            t_change = low * d_frac + jit()
            t_change = min(max(t_change, 0.05 * low), 0.9 * low)
            hold(data, t_change)
            data = DATA_BIT if b else 0
            hold(data, low - t_change + jit())
            hold(data | CLK_BIT, high + jit())
        # after the last pulse: CLK low, DATA returns to idle
        hold(data, period * (1 - hi_frac) * d_frac)
        if k + 1 < len(msgs):
            frame = pick(FRAME_MS, FRAME_MS[0], FRAME_MS[1]) * 1000 * US
            hold(idle, frame - (len(sig) - start))
        else:
            hold(idle, 1000)
    return sig
