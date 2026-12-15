"""Receive-round hidden test for aud (Renesas/Hitachi AUD, branch trace mode).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Sender model (SH7058 Hardware Manual REJ09B0046, section "Advanced User
Debugger (AUD)", branch trace mode): the MCU drives AUDCK, AUDSYNC# and
AUDATA[3:0]. While nothing is being output, AUDSYNC# = 1 and AUDATA = 0011.
For each branch it outputs one command nibble with AUDSYNC# = 1 (1000: 4
address bits follow, 1001: 8, 1010: 16, 1011: 32), then the low 4/8/16/32
bits of the branch destination, least significant nibble first, with
AUDSYNC# = 0. The size is the shortest that, combined with the previously
output destination's upper bits, gives the new destination. Outputs change
after the falling edge of AUDCK and are taken on its rising edge.

The test signal: the pins hold the idle level with AUDCK low (trace not
running), then AUDCK starts, a few idle cycles, the messages with 0 or more
idle cycles between them, a few idle cycles, AUDCK stops low.
"""
import math

DECODER = "aud"
# AUDATA0..3 on ui_in[0..3] (one nibble, bit 0 lowest), AUDCK on ui_in[7],
# AUDSYNC# on uio[0].
CHANNELS = {"audata0": 16, "audata1": 17, "audata2": 18, "audata3": 19,
            "audck": 23, "naudsync": 0}
OPTIONS = {}             # the decoder has none
STACK = ()
ANNOTATION = "dest"      # the decoder's only class: the full destination address
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12          # messages() draws 10-16

SIZES = (4, 8, 16, 32)
CMD = {4: 0x8, 8: 0x9, 16: 0xA, 32: 0xB}
IDLE_NIB = 0x3

# Timing (NOTES.md): AUDCK nominal 5 MHz (200 ns), +-2 %; high time 40-60 %
# of the period; per-edge jitter +-2 ns; output change 0-40 ns after the
# AUDCK falling edge; 0-8 idle cycles between messages; 1-16 idle cycles
# after AUDCK starts, 1-8 before it stops.
F_NOM = 5e6
F_TOL = 0.02
DUTY_MIN, DUTY_MAX = 0.40, 0.60
JITTER = 2e-9
DELAY_MIN, DELAY_MAX = 0.0, 40e-9
GAP_MIN, GAP_MAX = 0, 8
LEAD_MIN, LEAD_MAX = 1, 16
TRAIL_MIN, TRAIL_MAX = 1, 8
IDLE_CLOCKS = 1_200      # constant idle level before AUDCK starts / after it stops


def min_size(prev, dest):
    """Shortest output size for dest after prev (None: nothing output yet)."""
    if prev is None:
        return 32
    for bits in (4, 8, 16):
        if prev >> bits == dest >> bits:
            return bits
    return 32


def _dest_with_size(rng, prev, bits, extreme=None):
    """A destination whose shortest output after prev is exactly bits."""
    if bits == 32:
        if extreme is not None and (prev is None or extreme >> 16 != prev >> 16):
            return extreme
        while True:
            d = rng.getrandbits(32)
            if prev is None or d >> 16 != prev >> 16:
                return d
    lowmask = (1 << bits) - 1
    while True:
        low = rng.getrandbits(bits)
        if extreme is not None:
            low = extreme & lowmask
        d = (prev & ~lowmask & 0xFFFFFFFF) | low
        if min_size(prev, d) == bits:
            return d
        extreme = None


def messages(rng):
    n = rng.randint(10, 16)
    # every size at least twice, one repeated destination, the rest random
    sizes = [4, 4, 8, 8, 16, 16, 32, 32]
    sizes += [rng.choice(SIZES) for _ in range(n - 2 - len(sizes))]
    rng.shuffle(sizes)
    extremes = [0x00000000, 0xFFFFFFFF, 0xFFFF0000, 0x0000FFFF, 0x80000001,
                0x7FFFFFFE, 0xF0F0F0F0, 0x0F0F0F0F]
    rng.shuffle(extremes)
    first = rng.choice([0xFFFFFFFF, 0x00000000, rng.getrandbits(32)])
    msgs = [{"dest": first, "bits": 32}]
    repeat_at = rng.randrange(1, n)
    k = 0
    for i in range(1, n):
        prev = msgs[-1]["dest"]
        if i == repeat_at:
            msgs.append({"dest": prev, "bits": 4})   # branch to the same address
            continue
        bits = sizes[k]
        k += 1
        ex = extremes.pop() if extremes and rng.random() < 0.5 else None
        d = _dest_with_size(rng, prev, bits, ex)
        msgs.append({"dest": d, "bits": bits})
    for i, m in enumerate(msgs):
        assert m["bits"] == min_size(msgs[i - 1]["dest"] if i else None, m["dest"])
    return msgs


def payload_bits(msg):
    """The address bits on the wire for this message (4, 8, 16 or 32)."""
    return int(msg["bits"])


def expected(msgs):
    return ["0x%08X" % m["dest"] for m in msgs]


CORNERS = ["fast", "slow"]


def _cycles(msgs, gaps, lead, trail):
    """(sync, nibble) for each AUDCK cycle."""
    cyc = [(1, IDLE_NIB)] * lead
    for m, gap in zip(msgs, gaps):
        bits, d = m["bits"], m["dest"]
        cyc.append((1, CMD[bits]))
        for j in range(bits // 4):
            cyc.append((0, d >> (4 * j) & 0xF))
        cyc += [(1, IDLE_NIB)] * gap
    cyc += [(1, IDLE_NIB)] * trail
    return cyc


def _word(clk, sync, nib):
    v = (nib & 0xF) << 16
    if clk:
        v |= 1 << 23
    if sync:
        v |= 1
    return v


def stimulus(msgs, rng, corner=None):
    if corner not in (None, "fast", "slow"):
        raise ValueError(corner)
    if corner == "fast":
        freq = F_NOM * (1 + F_TOL)
    elif corner == "slow":
        freq = F_NOM * (1 - F_TOL)
    else:
        freq = rng.uniform(F_NOM * (1 - F_TOL), F_NOM * (1 + F_TOL))
    period = 1.0 / freq

    def pick(lo, hi, fast_end, slow_end, integer=False):
        if corner == "fast":
            return fast_end
        if corner == "slow":
            return slow_end
        return rng.randint(lo, hi) if integer else rng.uniform(lo, hi)

    gaps = [pick(GAP_MIN, GAP_MAX, GAP_MIN, GAP_MAX, True) for _ in msgs]
    gaps[-1] = 0                               # the trail follows the last message
    lead = pick(LEAD_MIN, LEAD_MAX, LEAD_MIN, LEAD_MAX, True)
    trail = pick(TRAIL_MIN, TRAIL_MAX, TRAIL_MIN, TRAIL_MAX, True)
    cycles = _cycles(msgs, gaps, lead, trail)

    # events in seconds: (time, kind, value); kind 'c' = AUDCK level,
    # 'd' = (sync, nibble). AUDCK starts low; each cycle: the outputs change
    # a delay after the falling edge, the rising edge takes them.
    t0 = IDLE_CLOCKS / SAMPLERATE + (0 if corner else rng.uniform(0, 1 / SAMPLERATE))
    ev = []
    t = t0                                     # a falling edge (clock starts low)
    for sync, nib in cycles:
        duty = pick(DUTY_MIN, DUTY_MAX, DUTY_MAX, DUTY_MIN)        # high fraction
        delay = pick(DELAY_MIN, DELAY_MAX, DELAY_MAX, DELAY_MIN)
        jit = 0.0 if corner else rng.uniform(-JITTER, JITTER)
        low = period * (1 - duty)
        ev.append((t + delay, "d", (sync, nib)))
        rise = t + low + jit
        ev.append((rise, "c", 1))
        t = t + period
        ev.append((t + (0.0 if corner else rng.uniform(-JITTER, JITTER)), "c", 0))
    # outputs return to idle after the last falling edge (already idle: trail)
    end = t + IDLE_CLOCKS / SAMPLERATE
    n = int(math.ceil(end * SAMPLERATE))

    ev.sort(key=lambda e: e[0])
    out = []
    clk, sync, nib = 0, 1, IDLE_NIB
    k = 0
    for s in range(n):
        ts = s / SAMPLERATE
        while k < len(ev) and ev[k][0] <= ts:
            _, kind, val = ev[k]
            if kind == "c":
                clk = val
            else:
                sync, nib = val
            k += 1
        out.append(_word(clk, sync, nib))
    assert out[0] == out[-1] == _word(0, 1, IDLE_NIB)
    return out
