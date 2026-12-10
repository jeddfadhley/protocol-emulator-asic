"""Receive-round hidden test for tlc5620 (TI TLC5620 quad 8-bit DAC serial interface).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. Spec: TI TLC5620C/TLC5620I
data sheet (SLAS081): principles of operation (data interface, serial input
decode, range bit), timing requirements, recommended operating conditions,
figures "LOAD-controlled update (LDAC = low)" and "LOAD-controlled update
using 8-bit serial word (LDAC = low)". See NOTES.md.

Clock: one sample per chip clock, 50 MHz (20 ns).

Signal bits: CLK ui_in[0] (16), DATA ui_in[1] (17), LOAD ui_in[2] (18),
LDAC ui_in[3] (19, tied low: LOAD-controlled update, every word updates its
DAC output on LOAD).
"""

DECODER = "tlc5620"
CHANNELS = {"clk": 16, "data": 17, "load": 18, "ldac": 19}
# Reference voltage on every REF pin: 3.0 V (REF may be at most VDD - 1.5 V,
# 3.5 V at VDD = 5 V; recommended operating conditions). Only shapes the
# decoder's texts; the receiver never sees it.
OPTIONS = {"vref_a": 3.0, "vref_b": 3.0, "vref_c": 3.0, "vref_d": 3.0}
STACK = ()
ANNOTATION = "voltage-update"   # DAC letter + value x range: the most message content
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

CLK, DATA, LOAD, LDAC = 1 << 16, 1 << 17, 1 << 18, 1 << 19
IDLE = LOAD                     # CLK low, DATA low, LOAD high, LDAC low

# Timing, in 20 ns clocks (spec minimums rounded up to whole clocks).
T_MIN = 3                       # 50 ns setup/hold/pulse minimums -> 60 ns
P_MIN, P_MAX = 50, 500          # nominal CLK period: 1 MHz (spec max) .. 100 kHz
JITTER = 0.2                    # each cycle lasts nominal x (1 .. 1.2)
DUTY_MIN, DUTY_MAX = 0.05, 0.95 # CLK high share of a cycle (both phases >= 60 ns)
GAP_MIN, GAP_MAX = 3, 1000      # LOAD rise -> first CLK rise of next word: 60 ns .. 20 us
SU_LOAD_MIN, SU_LOAD_MAX = 3, 500    # last CLK fall -> LOAD fall: 60 ns .. 10 us
W_LOAD_MIN, W_LOAD_MAX = 13, 100     # LOAD low: 260 ns (spec 250) .. 2 us
BYTE_PAUSE_MAX = 500            # extra pause between the two 8-bit bytes: 0 .. 10 us
LEAD_MIN, LEAD_MAX = 1000, 2000 # idle before the first word


def messages(rng):
    """N_MESSAGES words {"dac": 0-3, "rng": 0/1, "value": 0-255}: every DAC,
    both ranges, the extreme and alternating values, the rest random."""
    n = N_MESSAGES
    dacs = [0, 1, 2, 3] + [rng.randrange(4) for _ in range(n - 4)]
    rngs = [0, 1] + [rng.randrange(2) for _ in range(n - 2)]
    vals = [0, 255, 0x55, 0xAA, 0x01, 0x80] + [rng.randrange(256) for _ in range(n - 6)]
    rng.shuffle(dacs)
    rng.shuffle(rngs)
    rng.shuffle(vals)
    return [{"dac": d, "rng": r, "value": v} for d, r, v in zip(dacs, rngs, vals)]


def payload_bits(msg):
    """2 address bits + 1 range bit + 8 data bits."""
    return 11


def expected(msgs):
    out = []
    for m in msgs:
        s = "DAC" + "ABCD"[m["dac"]]
        vref = OPTIONS["vref_" + s[3].lower()]
        g = 1 + m["rng"]
        out.append("Setting %s voltage to %s" % (s, "%.2fV" % (vref * (m["value"] / 256) * g)))
    return out


# fast: 1 MHz, 50 % duty, shortest gaps/pulses, data changes right after hold.
# slow: ~83 kHz (100 kHz nominal + 20 % stretch), longest gaps and pulses,
#       data changes at the last moment (setup minimum).
# narrow_high: 1 MHz, CLK high only 60 ns, data changes at setup minimum.
# narrow_low: 1 MHz, CLK low only 60 ns, data changes at hold minimum.
CORNERS = ["fast", "slow", "narrow_high", "narrow_low"]


def _word_bits(m):
    return [m["dac"] >> 1 & 1, m["dac"] & 1, m["rng"] & 1] + \
           [m["value"] >> (7 - k) & 1 for k in range(8)]


def stimulus(msgs, rng, corner=None):
    if corner is not None and corner not in CORNERS:
        raise ValueError(corner)
    events = []                 # (time, mask, level)

    def pick(lo, hi, which):
        """A timing parameter: random in [lo, hi], or held at a corner end."""
        if corner is None:
            return rng.randint(lo, hi)
        return lo if which == "lo" else hi

    t = rng.randint(LEAD_MIN, LEAD_MAX) if corner is None else \
        (LEAD_MIN if corner != "slow" else LEAD_MAX)
    s = t                       # LOAD rise (or start) before this word
    last_rise = last_fall = -10 * P_MAX
    for idx, m in enumerate(msgs):
        # framing: the 11-bit word alone, or as two 8-bit bytes with five
        # leading don't-care bits (data sheet, 8-bit serial word figure)
        if corner is None:
            sixteen = rng.random() < 0.5
        else:
            sixteen = idx % 2 == 1
        bits = ([rng.randrange(2) for _ in range(5)] if sixteen else []) + _word_bits(m)

        # per-word clock: nominal period, duty
        if corner is None:
            pn = rng.randint(P_MIN, P_MAX)
            duty = rng.uniform(DUTY_MIN, DUTY_MAX)
            early = None        # data change point drawn per bit
        else:
            pn = P_MAX if corner == "slow" else P_MIN
            duty = {"fast": 0.5, "slow": 0.5, "narrow_high": 0.0, "narrow_low": 1.0}[corner]
            early = corner in ("fast", "narrow_low")

        def period():
            if corner is None:
                return int(round(pn * (1 + rng.uniform(0, JITTER))))
            return int(round(pn * (1 + (JITTER if corner == "slow" else 0))))

        def high(p):
            return min(max(int(round(p * duty)), T_MIN), p - T_MIN)

        gap = pick(GAP_MIN, GAP_MAX, "hi" if corner == "slow" else "lo")
        rises, falls = [], []
        p0 = period()
        # the 1 MHz clock limit also holds across the LOAD pulse: the first
        # CLK edges of a word come at least one period after the last ones
        r = max(s + gap, last_rise + P_MIN)
        f = max(r + high(p0), last_fall + P_MIN)
        rises.append(r)
        falls.append(f)
        for i in range(1, len(bits)):
            p = period()
            if sixteen and i == 8:
                p += pick(0, BYTE_PAUSE_MAX, "hi" if corner == "slow" else "lo")
            f = falls[-1] + p
            h = min(high(p), f - rises[-1] - P_MIN)   # rise-to-rise >= 1 us too
            h = max(h, T_MIN)
            rises.append(f - h)
            falls.append(f)
        for r, f in zip(rises, falls):
            events.append((r, CLK, 1))
            events.append((f, CLK, 0))
        # DATA for bit i changes inside [previous fall + hold, this fall - setup]
        for i, b in enumerate(bits):
            lo = (falls[i - 1] if i else s) + T_MIN
            hi = falls[i] - T_MIN
            if early is None:
                c = rng.randint(lo, hi)
            else:
                c = lo if early else hi
            events.append((c, DATA, b))
        last_rise, last_fall = rises[-1], falls[-1]
        su = pick(SU_LOAD_MIN, SU_LOAD_MAX, "hi" if corner == "slow" else "lo")
        w = pick(W_LOAD_MIN, W_LOAD_MAX, "hi" if corner == "slow" else "lo")
        lf = falls[-1] + su
        events.append((lf, LOAD, 0))
        s = lf + w
        events.append((s, LOAD, 1))
    # DATA back to its idle level, then a short idle stretch
    end_data = s + pick(T_MIN, 50, "hi" if corner == "slow" else "lo")
    events.append((end_data, DATA, 0))
    end = end_data + 100

    events.sort(key=lambda e: e[0])
    out = []
    cur = IDLE
    k = 0
    for tt in range(end):
        while k < len(events) and events[k][0] == tt:
            _, mask, lvl = events[k]
            cur = (cur | mask) if lvl else (cur & ~mask)
            k += 1
        out.append(cur)
    assert k == len(events)
    return out
