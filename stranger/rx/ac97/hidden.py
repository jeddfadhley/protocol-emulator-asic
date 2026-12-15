"""Receive-round hidden test for ac97 (AC'97 AC-link, controller -> codec).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The sender is an AC'97 digital controller driving SYNC and SDATA_OUT; the
primary codec drives BIT_CLK (12.288 MHz). The chip monitors the three
lines. One message = one AC-link output frame whose slot-0 "Valid Frame"
bit is 1. Frames follow each other with no gap (SYNC is periodic, 256
BIT_CLKs per frame); there are no empty frames between messages. Spec: Intel Audio
Codec '97 Component Specification, Revision 2.3 (see NOTES.md).

Clock: one sample per chip clock, 50 MHz. One BIT_CLK period is ~4.07
samples; the whole test is ~40,000 clocks.
"""

DECODER = "ac97"
CHANNELS = {"sync": 16, "clk": 17, "out": 18}   # ui_in[0], ui_in[1], ui_in[2]
OPTIONS = {}                 # the decoder has no options
STACK = ()
ANNOTATION = "slot-out-raw"  # every slot of every output frame, as hex
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

SLOT_BITS = [16] + [20] * 12          # slot 0 (tag) then slots 1..12
FRAME_BITS = sum(SLOT_BITS)            # 256

# ---------------------------------------------------------------- messages


def _sample(rng):
    """A 20-bit slot value of an audio / modem slot (3..11), MSB first."""
    kind = rng.randrange(6)
    if kind == 0:
        return rng.choice([0x00000, 0xFFFFF, 0x80000, 0x7FFFF, 0x00001, 0xFFFF0, 0x80010])
    if kind == 1:                       # 16-bit sample, left-justified in 20 bits
        return rng.getrandbits(16) << 4
    if kind == 2:                       # 18-bit sample
        return rng.getrandbits(18) << 2
    return rng.getrandbits(20)


def _gpio(rng):
    """Slot 12 (GPIO control): bits 19:4 carry 16 GPIO outputs, 3:0 are 0."""
    if rng.random() < 0.3:
        return rng.choice([0x0000, 0xFFFF, 0x8000, 0x0001]) << 4
    return rng.getrandbits(16) << 4


def _frame(rng, kind):
    """One message of the given kind (dict: codec, valid, slots)."""
    codec = 0
    slots = [0] * 12
    valid = 0                            # bit 11 = slot 1 ... bit 0 = slot 12

    def setv(n):
        nonlocal valid
        valid |= 1 << (12 - n)

    # command part: kinds "wr", "rd", "sec_wr", "sec_rd", "none", "all"
    cmd = kind
    if kind == "all":
        cmd = "wr"
    if cmd in ("wr", "rd", "sec_wr", "sec_rd"):
        addr = rng.choice([0x00, 0x7E, 0x02, 0x7C, rng.randrange(0, 0x80, 2),
                           rng.randrange(0, 0x80, 2)])
        is_read = cmd.endswith("rd")
        slots[0] = (1 if is_read else 0) << 19 | addr << 12
        if not is_read:
            data = rng.choice([0x0000, 0xFFFF, 0x8000, 0x0001,
                               rng.getrandbits(16), rng.getrandbits(16)])
            slots[1] = data << 4
        if cmd.startswith("sec"):
            # secondary codec access: Codec ID != 0, tag bits for slots 1/2 = 0
            codec = rng.randrange(1, 4)
        else:
            setv(1)
            if not is_read:
                setv(2)
    # data slots 3..12
    if kind == "all":
        picks = list(range(3, 13))
    else:
        r = rng.random()
        if r < 0.25:
            picks = []
        elif r < 0.5:
            picks = [rng.randrange(3, 13)]
        elif r < 0.75:
            picks = [3, 4]                                   # stereo PCM out
        else:
            picks = [n for n in range(3, 13) if rng.random() < 0.5]
    if not picks and cmd == "none":
        picks = [rng.randrange(3, 13)]
    for n in picks:
        setv(n)
        slots[n - 1] = _gpio(rng) if n == 12 else _sample(rng)
    return {"codec": codec, "valid": valid, "slots": slots}


def messages(rng):
    kinds = ["all", "wr", "rd", "sec_wr", "sec_rd", "none", "none"]
    n = rng.randrange(10, 15)
    while len(kinds) < n:
        kinds.append(rng.choice(["wr", "rd", "sec_wr", "sec_rd", "none", "none", "all"]))
    rng.shuffle(kinds)
    msgs = [_frame(rng, k) for k in kinds]
    # make sure the edge slots appear alone somewhere: slot 3 only, slot 12 only
    for n in (3, 12):
        if not any(m["valid"] == 1 << (12 - n) for m in msgs):
            m = {"codec": 0, "valid": 1 << (12 - n), "slots": [0] * 12}
            m["slots"][n - 1] = _gpio(rng) if n == 12 else _sample(rng)
            msgs.insert(rng.randrange(len(msgs) + 1), m)
    return msgs


def payload_bits(msg):
    """12 slot-valid bits + 2 Codec ID bits, plus the information each slot
    carries: slot 1 (command address) 8 bits (R/W + 7-bit address) when it
    carries a command, slot 2 (command data) 16 bits when it carries write
    data, slots 3-11 20 bits each when valid, slot 12 (GPIO) 16 bits."""
    bits = 14
    has_cmd = msg["valid"] >> 11 & 1 or msg["codec"]
    if has_cmd:
        bits += 8
        if not msg["slots"][0] >> 19 & 1:
            bits += 16
    for n in range(3, 13):
        if msg["valid"] >> (12 - n) & 1:
            bits += 16 if n == 12 else 20
    return bits


def _tag(msg):
    return 0x8000 | msg["valid"] << 3 | msg["codec"]


def _frame_texts(tag, slots):
    return ["{:04x}".format(tag)] + ["{:05x}".format(s) for s in slots]


def expected(msgs):
    out = []
    for m in msgs:
        out += _frame_texts(_tag(m), m["slots"])
    return out


# ---------------------------------------------------------------- timing
#
# All in ns. Spec AC'97 r2.3, AC timing characteristics, Clocks and Data
# Setup and Hold (see NOTES.md).

F_NOM = 12.288e6
PPM = 100.0                  # BIT_CLK frequency tolerance (crystal), +/-
HIGH_MIN, HIGH_MAX = 32.56, 48.84   # BIT_CLK high (and low) pulse width
JITTER = 0.375               # 750 ps peak-to-peak per edge
T_SETUP = 10.0               # SYNC/SDATA_OUT setup to BIT_CLK falling edge
LEAD = (4, 64)               # BIT_CLK cycles with SYNC low before frame 1
TAIL = (1, 16)               # BIT_CLK cycles after the last frame
IDLE0 = 1000                 # samples, all lines low, before BIT_CLK starts
IDLE1 = 200                  # samples, all lines low, after BIT_CLK stops
TS = 1e9 / SAMPLERATE        # 20 ns per sample

CORNERS = ["fast", "slow"]


def _layout(msgs, rng, corner):
    """The frames (tag, slots) and the lead and tail cycle counts
    (fast: shortest, slow: longest)."""
    def pick(rng_range):
        lo, hi = rng_range
        if corner == "fast":
            return lo
        if corner == "slow":
            return hi
        return rng.randint(lo, hi)
    lead = pick(LEAD)
    frames = []
    for m in msgs:                  # frames are back to back: SYNC is periodic
        frames.append((_tag(m), list(m["slots"])))
    tail = pick(TAIL)
    return lead, frames, tail


def stimulus(msgs, rng, corner=None):
    lead, frames, tail = _layout(msgs, rng, corner)
    # the bit sequence, one value of (sync, data) per BIT_CLK cycle
    seq = [(0, 0)] * lead
    for tag, slots in frames:
        bits = [tag >> (15 - k) & 1 for k in range(16)]
        for s in slots:
            bits += [s >> (19 - k) & 1 for k in range(20)]
        assert len(bits) == FRAME_BITS
        # SYNC goes high one cycle before bit 15 of slot 0 and stays high
        # for 16 cycles; that first cycle is the last bit of the previous
        # frame (or a lead cycle), so it is set on seq[-1].
        seq[-1] = (1, seq[-1][1])
        for k, b in enumerate(bits):
            seq.append((1 if k < 15 else 0, b))
    seq += [(0, 0)] * tail

    # parameters
    if corner == "fast":
        ppm, high_of = +PPM, (lambda p: HIGH_MIN)
    elif corner == "slow":
        ppm, high_of = -PPM, (lambda p: min(HIGH_MAX, p - HIGH_MIN))
    else:
        ppm = rng.uniform(-PPM, PPM)
        base = rng.uniform(HIGH_MIN, HIGH_MAX)    # this clock's duty
        high_of = None
    period = 1e9 / (F_NOM * (1 + ppm * 1e-6))

    # BIT_CLK rising edges (with jitter), then each cycle's high time
    n = len(seq) + 1
    phase = 0.0 if corner else rng.uniform(0, TS)
    t0 = IDLE0 * TS + phase + TS / 2
    if corner:
        rise = [t0 + k * period + (JITTER if k % 2 else -JITTER) for k in range(n)]
    else:
        rise = [t0 + k * period + rng.uniform(-JITTER, JITTER) for k in range(n)]
    events = []                                  # (time, bit, value)
    clk, syn, dat = 1 << CHANNELS["clk"], 1 << CHANNELS["sync"], 1 << CHANNELS["out"]
    prev = (0, 0)
    for k, (s, d) in enumerate(seq):
        p = rise[k + 1] - rise[k]
        hmax = min(HIGH_MAX, p - HIGH_MIN)
        if high_of is not None:
            h = max(HIGH_MIN, min(high_of(p), hmax))
        else:
            h = max(HIGH_MIN, min(base + rng.uniform(-JITTER, JITTER), hmax))
        fall = rise[k] + h
        events.append((rise[k], clk, 1))
        events.append((fall, clk, 0))
        # controller drives SYNC / SDATA_OUT off the rising edge, >= 10 ns
        # before the falling edge (setup); hold is then automatic (the next
        # change follows the next rising edge, > 32 ns after this fall)
        dmax = h - T_SETUP
        for bit, new, old in ((syn, s, prev[0]), (dat, d, prev[1])):
            if new == old:
                continue
            if corner == "fast":
                dly = dmax
            elif corner == "slow":
                dly = 0.0
            else:
                dly = rng.uniform(0.0, dmax)
            events.append((rise[k] + dly, bit, new))
        prev = (s, d)
    t_end = rise[len(seq)]                       # clock stays low from here
    nsamp = int(t_end / TS) + IDLE1
    events.sort(key=lambda e: e[0])
    out = []
    v = 0
    ei = 0
    for i in range(nsamp):
        t = i * TS
        while ei < len(events) and events[ei][0] <= t:
            _, bit, val = events[ei]
            v = (v | bit) if val else (v & ~bit)
            ei += 1
        out.append(v)
    assert v == 0
    return out
