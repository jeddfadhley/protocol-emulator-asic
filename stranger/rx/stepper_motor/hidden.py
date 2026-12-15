"""Receive-round hidden test for stepper_motor (STEP/DIR stepper-driver interface).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

Protocol (no single standard; the de-facto spec is the STEP/DIR input of
common stepper drivers): one rising edge on STEP = one microstep, in the
direction given by the level of DIR at that edge. Timing limits follow the
TI DRV8825 datasheet, "Timing Requirements" (STEP high >= 1.9 us, STEP low
>= 1.9 us, f_STEP <= 250 kHz, DIR setup/hold around the STEP rising edge
>= 650 ns); they also satisfy the looser Allegro A4988 limits (1 us / 1 us /
200 ns).

One message = one move: a burst of steps at one DIR level, at most 50 us
between consecutive rising edges, separated from the next move by a dwell of
200 us to 1 ms (rising edge to rising edge). The message is a signed int:
+n for n steps with DIR high, -n for n steps with DIR low, 1 <= n <= 1023.

Clock: one sample per chip clock, 50 MHz.
"""

DECODER = "stepper_motor"
CHANNELS = {"step": 16, "dir": 17}          # ui_in[0], ui_in[1]
OPTIONS = {"unit": "steps", "steps_per_mm": 100.0}
STACK = ()
ANNOTATION = "position"     # cumulative position: carries every step's direction
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12             # nominal; messages() draws 10..14

STEP_BIT = 1 << CHANNELS["step"]
DIR_BIT = 1 << CHANNELS["dir"]

MAX_STEPS = 1023            # steps in one move (10 bits) + 1 direction bit

# Timing, in clocks of 20 ns.
T_MIN, T_MAX = 200, 2500            # step interval inside a move: 4 us (250 kHz) .. 50 us (20 kHz)
PW_MIN = 95                         # STEP high >= 1.9 us and STEP low >= 1.9 us
SETUP = HOLD = 33                   # DIR setup/hold around STEP rise >= 650 ns
GAP_MIN, GAP_MAX = 10_000, 50_000   # dwell between moves, rise to rise: 200 us .. 1 ms
LEAD_MIN, LEAD_MAX = 2_000, 10_000  # idle before the first step
JITTER = 0.05                       # +-5 % on each step interval (timer/ISR latency)
IDLE = 1_000                        # samples that must stay idle at the start


def messages(rng):
    """Signed step counts, one per move. Includes the extremes 1 and 1023,
    a 2-step move, a long-ish move, and log-uniform others; at least two
    consecutive moves in the same direction (split only by the dwell) and at
    least one direction reversal."""
    k = rng.randint(10, 14)
    mags = [1, MAX_STEPS, 2, rng.randint(300, MAX_STEPS)]
    while len(mags) < k:
        mags.append(int(round(2 ** rng.uniform(0, 8.2))))     # 1 .. ~300
    rng.shuffle(mags)
    signs = [rng.choice((1, -1)) for _ in mags]
    i = rng.randrange(k - 1)
    signs[i + 1] = signs[i]                     # same direction, back to back
    j = rng.choice([x for x in range(k - 1) if x != i])
    signs[j + 1] = -signs[j]                    # a reversal
    if all(s == signs[0] for s in signs):
        signs[-1] = -signs[0]
    return [s * m for s, m in zip(signs, mags)]


def payload_bits(msg):
    """1 direction bit + 10 bits of step count (1..1023)."""
    return 11


def expected(msgs):
    """The decoder shows, between each step and the next, the position
    reached after the earlier step (start 0, DIR high = +1, low = -1); the
    last step has no successor and shows nothing."""
    dirs = []
    for m in msgs:
        dirs += [1 if m > 0 else -1] * abs(m)
    out, pos = [], 0
    for d in dirs[:-1]:
        pos += d
        out.append("%0.0f steps" % pos)
    return out


CORNERS = ["fast", "slow"]


def _pick(rng, corner, lo, hi, fast_is_lo=True):
    """An int in [lo, hi]: uniform, or the corner's end."""
    if corner == "fast":
        return lo if fast_is_lo else hi
    if corner == "slow":
        return hi if fast_is_lo else lo
    return rng.randint(lo, hi)


def _intervals(n, rng, corner):
    """The n-1 rise-to-rise intervals of one move: a trapezoid speed
    profile (ramp from a start interval to the cruise interval and back),
    with per-step jitter; held at the cruise rate in a corner."""
    if n < 2:
        return []
    tc = _pick(rng, corner, T_MIN, T_MAX)
    if corner:
        return [tc] * (n - 1)
    ts = rng.randint(tc, T_MAX)
    r = rng.randint(0, (n - 1) // 2)
    out = []
    for i in range(n - 1):
        d = min(i, n - 2 - i)
        nom = ts + (tc - ts) * d / r if r and d < r else tc
        t = nom * (1 + rng.uniform(-JITTER, JITTER))
        out.append(max(T_MIN, min(T_MAX, int(round(t)))))
    return out


def stimulus(msgs, rng, corner=None):
    """STEP (idle low, rising edge = step) and DIR (idle low) for msgs."""
    events = []                     # (time, bit, level)
    dir_level = 0
    prev_rise = IDLE                # earliest moment a DIR change may happen
    t = _pick(rng, corner, LEAD_MIN, LEAD_MAX)
    for mi, m in enumerate(msgs):
        n, want = abs(m), (1 if m > 0 else 0)
        if mi:
            t = prev_rise + _pick(rng, corner, GAP_MIN, GAP_MAX)
        first = t
        if want != dir_level:
            lo = prev_rise + (HOLD if mi else 0)
            hi = first - SETUP
            # fast: DIR changes as late as setup allows; slow: as early as hold allows
            tc = _pick(rng, corner, lo, hi, fast_is_lo=False)
            events.append((tc, DIR_BIT, want))
            dir_level = want
        ivs = _intervals(n, rng, corner)
        span = min(ivs) if ivs else T_MAX
        h = _pick(rng, corner, PW_MIN, span - PW_MIN)
        rise = first
        for k in range(n):
            if k:
                rise += ivs[k - 1]
            events.append((rise, STEP_BIT, 1))
            events.append((rise + h, STEP_BIT, 0))
        prev_rise = rise
    end = prev_rise + _pick(rng, corner, GAP_MIN, GAP_MAX)
    if dir_level:
        lo, hi = prev_rise + HOLD, end - 1
        events.append((_pick(rng, corner, lo, hi, fast_is_lo=False), DIR_BIT, 0))
    events.sort(key=lambda e: e[0])
    sig = []
    v, cur = 0, 0
    for when, bit, lvl in events:
        if when > cur:
            sig.extend([v] * (when - cur))
            cur = when
        v = (v | bit) if lvl else (v & ~bit)
    sig.extend([v] * (end - cur))
    assert v == 0 and len(sig) == end
    return sig
