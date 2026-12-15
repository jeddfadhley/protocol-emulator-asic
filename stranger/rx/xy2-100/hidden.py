"""Receive-round hidden test for xy2-100 (sigrok decoder "xy2-100").

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

The sender is an XY2-100 galvo controller driving one axis channel (X):
CLK, SYNC and the X data line. Standard 20-bit position frames
(control bits 0 0 1, 16 position bits MSB first, even parity), sent back to
back, as the XY2-100 interface description specifies. The STATUS line is
driven by the galvo (the receiver), so it is not part of the signal.

Signal bits: clk = ui_in[0] (16), sync = ui_in[1] (17), data = ui_in[2] (18).
"""

DECODER = "xy2-100"
CHANNELS = {"clk": 16, "sync": 17, "data": 18}
OPTIONS = {}
STACK = ()
ANNOTATION = "position"
SAMPLERATE = 50e6
TAIL_CLOCKS = 1_000

N_MESSAGES = 16          # at most; messages() draws 12..16

CLK, SYNC, DATA = 1 << 16, 1 << 17, 1 << 18
IDLE = CLK               # CLK high, SYNC low, DATA low

NS = 1e9 / SAMPLERATE    # 20 ns per sample

# Timing (ns). Spec: 2 MHz bit clock, data changed on the rising edge,
# latched by the receiver on the falling edge. Tolerances: see NOTES.md.
T_NOM = 500.0
T_MIN, T_MAX = 1e9 / 2.1e6, 1e9 / 1.9e6      # 2 MHz +/- 5 %
HIGH_MIN, HIGH_MAX = 0.45, 0.55               # clock high fraction
JITTER = 10.0                                  # +/- ns per clock edge
SKEW_MIN, SKEW_MAX = 0.0, 30.0                 # DATA/SYNC change after the rising edge
LEAD_MIN, LEAD_MAX = 1_000, 1_500              # idle samples before the clock starts
TRAIL_MIN, TRAIL_MAX = 100, 500                # idle samples after the clock stops

EXTREMES = [0x0001, 0xFFFE, 0x5555, 0xAAAA, 0x00FF, 0xFF00, 0x8001, 0x7FFE]


def messages(rng):
    """One message = the 16-bit position value of one frame, an int
    0..65535 (D15 is the first position bit on the wire)."""
    n = rng.randint(12, 16)
    msgs = [0x0000, 0xFFFF, 0x8000, 0x7FFF] + rng.sample(EXTREMES, 3)
    while len(msgs) < n:
        msgs.append(rng.getrandbits(16))
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    return 16


def expected(msgs):
    return ["%d" % (m - 65536 if m >= 32768 else m) for m in msgs]


def frame_bits(m):
    bits = [0, 0, 1] + [(m >> (15 - i)) & 1 for i in range(16)]
    bits.append(sum(bits) & 1)          # even parity over the 19 bits before it
    return bits


# Corners: (period, high fraction, jitter mode, skew, lead, trail)
#   jitter mode "high": rising edges +J late, falling -J early (high phase shortest)
#   jitter mode "low":  falling +J late, rising -J early (low phase shortest)
#   jitter mode None:   no jitter
CORNERS = ["fast", "fast_short_low", "slow", "slow_short_high"]
_CORNER = {
    "fast":            (T_MIN, HIGH_MIN, "high", SKEW_MAX, LEAD_MIN, TRAIL_MIN),
    "fast_short_low":  (T_MIN, HIGH_MAX, "low", SKEW_MAX, LEAD_MIN, TRAIL_MIN),
    "slow":            (T_MAX, HIGH_MAX, None, SKEW_MIN, LEAD_MAX, TRAIL_MAX),
    "slow_short_high": (T_MAX, HIGH_MIN, None, SKEW_MIN, LEAD_MAX, TRAIL_MAX),
}


def stimulus(msgs, rng, corner=None):
    if corner is None:
        period = rng.uniform(T_MIN, T_MAX)
        high = rng.uniform(HIGH_MIN, HIGH_MAX)
        lead = rng.randint(LEAD_MIN, LEAD_MAX)
        trail = rng.randint(TRAIL_MIN, TRAIL_MAX)

        def jit(edge):
            return rng.uniform(-JITTER, JITTER)

        def skew():
            return rng.uniform(SKEW_MIN, SKEW_MAX)
    else:
        period, high, mode, sk, lead, trail = _CORNER[corner]

        def jit(edge):
            if mode == "high":
                return JITTER if edge == "rise" else -JITTER
            if mode == "low":
                return -JITTER if edge == "rise" else JITTER
            return 0.0

        def skew():
            return sk

    t_high = high * period
    t_low = period - t_high
    bits = []
    for m in msgs:
        fb = frame_bits(m)
        bits += [(b, 1 if i < 19 else 0) for i, b in enumerate(fb)]

    # events: (time ns, mask, value)
    ev = []
    t0 = lead * NS
    ev.append((t0, CLK, 0))                      # the clock starts with a low phase
    for k, (b, s) in enumerate(bits):
        r = t0 + t_low + k * period + jit("rise")
        ev.append((r, CLK, CLK))
        d = r + skew()
        ev.append((d, DATA, DATA if b else 0))
        ev.append((d, SYNC, SYNC if s else 0))
        f = t0 + t_low + k * period + t_high + jit("fall")
        ev.append((f, CLK, 0))
    # final rising edge closes the last parity bit; then the sender stops
    r = t0 + t_low + len(bits) * period + jit("rise")
    ev.append((r, CLK, CLK))
    d = r + skew()
    ev.append((d, DATA, 0))
    ev.append((d, SYNC, 0))

    ev = [(int(round(t / NS)), mask, val) for t, mask, val in ev]
    ev.sort(key=lambda e: e[0])
    end = ev[-1][0] + trail
    out = []
    state = IDLE
    i = 0
    for n in range(end):
        while i < len(ev) and ev[i][0] <= n:
            _, mask, val = ev[i]
            state = (state & ~mask) | val
            i += 1
        out.append(state)
    assert out[-1] == IDLE and out[0] == IDLE
    return out
