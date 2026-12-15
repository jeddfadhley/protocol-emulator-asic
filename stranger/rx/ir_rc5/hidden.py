"""Receive-round hidden test for ir_rc5 (Philips RC-5, extended / RC-5X form).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. NOTES.md beside it says what
was chosen and why.

The signal is the output of a standard IR receiver module (demodulated,
active low: line low while 36 kHz carrier is received, high when idle), as a
logic analyser on the module's output pin would see an RC-5 remote.

Clock: 50 MHz, one sample per clock. RC-5 frames repeat no faster than once
every 64 bit times (113.8 ms nominal), so at most 7 messages fit the
40,000,000-clock limit at the slow corner; N_MESSAGES = 7 (see NOTES.md).
"""

DECODER = "ir_rc5"
CHANNELS = {"ir": 16}            # ui_in[0]
OPTIONS = {"polarity": "active-low", "protocol": "extended"}
STACK = ()
ANNOTATION = "command"           # 7-bit command (plus the field-bit text in extended mode)
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 7

IDLE = 1 << CHANNELS["ir"]       # line high = no carrier
MARK = 0                         # line low = carrier burst received

# --- timing (see NOTES.md / TASK.md for the sources) ---------------------
BIT_NOMINAL = 64 / 36000.0       # 1.7778 ms: 64 carrier periods at 36 kHz
CLOCK_TOL = 0.10                 # sender oscillator: bit time (and carrier) +-10 %
FRAME_PERIOD_BITS = 64           # start-to-start distance of successive frames
MARK_MIN_CYC, MARK_MAX_CYC = -5.0, 6.0   # receiver-module pulse-width change, carrier periods
MARK_JITTER_CYC = 1.0            # per-burst extra wobble (kept inside the range above)
LEAD_MIN, LEAD_MAX = 0.2e-3, 10e-3       # idle before the first frame, seconds

CORNERS = ["fast", "slow", "fast_wide", "slow_narrow"]
_CORNER = {   # (bit-time factor, mark change in carrier periods, lead idle)
    "fast":        (1 - CLOCK_TOL, MARK_MIN_CYC, LEAD_MIN),
    "slow":        (1 + CLOCK_TOL, MARK_MAX_CYC, LEAD_MAX),
    "fast_wide":   (1 - CLOCK_TOL, MARK_MAX_CYC, LEAD_MIN),
    "slow_narrow": (1 + CLOCK_TOL, MARK_MIN_CYC, LEAD_MAX),
}

# Names the decoder appends to command numbers (sigrok ir_rc5 lists.py),
# copied so this file does not depend on where the decoder lives.
_DIG = {i: str(i) for i in range(10)}
_TV = dict(_DIG)
_TV.update({10: '-/--', 11: 'Channel/program', 12: 'Standby', 13: 'Mute',
            14: 'Personal preferences', 15: 'Display', 16: 'Volume up',
            17: 'Volume down', 18: 'Brightness up', 19: 'Brightness down',
            20: 'Saturation up', 21: 'Saturation down', 32: 'Program up',
            33: 'Program down'})
_VCR = dict(_DIG)
_VCR.update({10: '-/--', 12: 'Standby', 32: 'Program up', 33: 'Program down',
             50: 'Fast rewind', 52: 'Fast forward', 53: 'Play', 54: 'Stop',
             55: 'Recording'})
_VCR_ADDR = (5, 6)


def messages(rng):
    """N_MESSAGES frames as a remote sends them: each key press gives one
    frame or, held, two identical frames; the toggle bit flips on each new
    press. Addresses 0..31 and commands 0..127 with the extremes forced in."""
    n = N_MESSAGES
    # presses: how many frames each press gives (1 or 2), total n
    reps = []
    while sum(reps) < n:
        r = 2 if rng.random() < 0.3 and sum(reps) + 2 <= n and reps.count(2) < 2 else 1
        reps.append(r)
    k = len(reps)
    addrs = [0, 31] + [rng.randrange(32) for _ in range(k)]
    addrs = addrs[:k]
    rng.shuffle(addrs)
    cmds = [0, 127, 63, 64] + [rng.randrange(128) for _ in range(k)]
    cmds = cmds[:k]
    rng.shuffle(cmds)
    toggle = rng.randrange(2)
    out = []
    for i in range(k):
        for _ in range(reps[i]):
            out.append({"address": addrs[i], "command": cmds[i], "toggle": toggle})
        toggle ^= 1
    return out


def payload_bits(msg):
    """5 address bits + 7 command bits + 1 toggle bit."""
    return 13


def expected(msgs):
    out = []
    for m in msgs:
        a, c = m["address"], m["command"]
        field = 0 if c & 0x40 else 1          # second start bit = inverted command bit 6
        out.append("CMD[6]#: %d" % field)
        table = _VCR if a in _VCR_ADDR else _TV
        out.append("Command: %d (%s)" % (c, table.get(c, "Unknown")))
    return out


def _frame_bits(m):
    a, c, t = m["address"], m["command"], m["toggle"]
    bits = [1, 0 if c & 0x40 else 1, t]
    bits += [(a >> (4 - i)) & 1 for i in range(5)]
    bits += [(c >> (5 - i)) & 1 for i in range(6)]
    return bits


def stimulus(msgs, rng, corner=None):
    fs = SAMPLERATE
    runs = []          # (level, end time in seconds) in order
    if corner is not None:
        factor, mark_cyc, lead = _CORNER[corner]
    else:
        lead = rng.uniform(LEAD_MIN, LEAD_MAX)
    t0 = lead
    end = 0.0
    for i, m in enumerate(msgs):
        if corner is None:
            factor = rng.uniform(1 - CLOCK_TOL, 1 + CLOCK_TOL)     # per frame
            mark_cyc = rng.uniform(MARK_MIN_CYC, MARK_MAX_CYC)      # per frame
        bit = BIT_NOMINAL * factor
        half = bit / 2
        carrier = bit / 64                                         # one carrier period
        halves = []
        for b in _frame_bits(m):        # Manchester: 1 = space then mark, 0 = mark then space
            halves += [IDLE, MARK] if b else [MARK, IDLE]
        j = 0
        while j < len(halves):
            k = j
            while k < len(halves) and halves[k] == halves[j]:
                k += 1
            if halves[j] == MARK:
                d = mark_cyc
                if corner is None:
                    d = min(MARK_MAX_CYC, max(MARK_MIN_CYC,
                            d + rng.uniform(-MARK_JITTER_CYC, MARK_JITTER_CYC)))
                start = t0 + j * half
                stop = t0 + k * half + d * carrier
                runs.append((IDLE, start))
                runs.append((MARK, stop))
            j = k
        end = t0 + 14 * bit
        t0 += FRAME_PERIOD_BITS * bit
    runs.append((IDLE, max(end, runs[-1][1]) + 1e-6))
    sig = []
    pos = 0
    for level, tend in runs:
        n = int(round(tend * fs)) - pos
        if n > 0:
            sig += [level] * n
            pos += n
    return sig
