"""Receive-round hidden test for tdm_audio.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Setting (NOTES.md): TDM8, eight 32-bit slots per frame, 48 kHz frame rate,
bit clock 256 x fs = 12.288 MHz, data and frame sync launched on the bit
clock's falling edge and captured on its rising edge, frame sync asserted
one bit clock before slot 0's MSB (the "1-bit delay" / DSP-mode framing),
MSB first. One message = one frame = 8 slot values.

Clock: one sample per chip clock, 50 MHz.

Signal bits: bit clock on ui_in[0] (16), frame sync on ui_in[1] (17),
data on ui_in[2] (18). All idle low. The chip only listens.
"""
import math

DECODER = "tdm_audio"
CHANNELS = {"clock": 16, "frame": 17, "data": 18}   # ui_in[0], ui_in[1], ui_in[2]
# bps = slot width; channels = slots per frame; edge = the capture edge.
# (The decoder, at the pinned commit, never reads "channels": it is always
# 8, so the 1-based slot number n of a frame goes to class "ch<n>" for
# n < 8 and to "ch0" for n >= 8.)
OPTIONS = {"bps": 32, "channels": 8, "edge": "rising"}
STACK = ()
# Every class carries one slot per frame. ch0 carries slot 8 (the last) of
# every frame and also any slot counted past the 8th, so a frame that ran
# long or a frame sync that was missed shows up in it. NOTES.md says why.
ANNOTATION = "ch0"
SAMPLERATE = 50e6
TAIL_CLOCKS = 1_000

N_MESSAGES = 12
SLOTS = 8
SLOT_BITS = 32
FRAME_BITS = SLOTS * SLOT_BITS                 # 256 bit clocks per frame

# Timing (NOTES.md has the source of each).
NS = 1e9 / SAMPLERATE                          # 20 ns per sample
T_NOM = 1e9 / (48_000 * FRAME_BITS)            # 81.380 ns, 12.288 MHz
PPM = 100                                      # bit clock frequency error, +-
HIGH_MIN, HIGH_MAX = 0.35, 0.65                # bit clock high time / period
LATEST = 0.80                                  # data/FS change at most 0.8 T after rise
PROP_MAX = 20.0                                # ns, falling edge to data/FS change
JITTER = 0.5                                   # ns, per rising edge, +-
LEAD_MAX = 64                                  # bit clocks before slot 0 of frame 1 (>= 1)
FS_WIDTH_MAX = FRAME_BITS // 2                 # frame sync high, 1 .. 128 bit clocks
TRAIL_MAX = 8                                  # bit clocks after the last frame
IDLE_MIN, IDLE_MAX = 1_000, 1_500              # idle samples before the clock starts

SPECIAL = [0x00000000, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, 0x00000001,
           0xFFFFFFFE, 0xAAAAAAAA, 0x55555555, 0x00800000, 0xFF800000]


def messages(rng):
    """N_MESSAGES frames; each is a list of 8 ints (slot 0 first), each the
    32-bit slot word read MSB first as an unsigned integer."""
    msgs = []
    for _ in range(N_MESSAGES):
        frame = []
        for _ in range(SLOTS):
            r = rng.random()
            if r < 0.3:
                frame.append(rng.choice(SPECIAL))
            elif r < 0.5:                       # 24-bit audio, left-justified, signed
                frame.append((rng.randrange(-(1 << 23), 1 << 23) << 8) & 0xFFFFFFFF)
            else:
                frame.append(rng.getrandbits(32))
        msgs.append(frame)
    # the extremes, at random places: a silent frame and an all-ones frame
    a, b = rng.sample(range(N_MESSAGES), 2)
    msgs[a] = [0] * SLOTS
    msgs[b] = [0xFFFFFFFF] * SLOTS
    # the very first and very last bits on the wire carry a 1 at least once
    if a != 0 and b != 0:
        msgs[0][0] |= 0x80000000
    if a != N_MESSAGES - 1 and b != N_MESSAGES - 1:
        msgs[-1][-1] |= 1
    return msgs


def payload_bits(msg):
    return SLOT_BITS * len(msg)


def all_texts(msgs):
    """Every slot's text, in wire order (all classes; used in NOTES.md's check)."""
    return ["Channel %d: %08x" % (i + 1, v) for frame in msgs for i, v in enumerate(frame)]


def expected(msgs):
    """Class ch0: the last slot (slot 8) of every frame."""
    return ["Channel %d: %08x" % (SLOTS, frame[-1]) for frame in msgs]


CORNERS = ["fast", "slow"]


def _params(rng, corner):
    if corner == "fast":    # highest rate, shortest high, earliest change (least hold),
        return dict(ppm=+PPM, high=HIGH_MIN, prop=0.0, jitter=0.0, lead=1,   # shortest
                    fsw=1, trail=0, idle=IDLE_MIN, phase=0.0)                 # framing
    if corner == "slow":    # lowest rate, longest high, latest change (least setup),
        return dict(ppm=-PPM, high=HIGH_MAX, prop=PROP_MAX, jitter=0.0,      # longest
                    lead=LEAD_MAX, fsw=FS_WIDTH_MAX, trail=TRAIL_MAX,         # framing
                    idle=IDLE_MAX, phase=0.0)
    if corner is not None:
        raise ValueError(f"unknown corner {corner!r}")
    return dict(ppm=rng.uniform(-PPM, PPM), high=rng.uniform(HIGH_MIN, HIGH_MAX),
                prop=rng.uniform(0.0, PROP_MAX), jitter=JITTER,
                lead=rng.randint(1, LEAD_MAX), fsw=rng.randint(1, FS_WIDTH_MAX),
                trail=rng.randint(0, TRAIL_MAX), idle=rng.randint(IDLE_MIN, IDLE_MAX),
                phase=rng.uniform(0.0, NS))


def stimulus(msgs, rng, corner=None):
    p = _params(rng, corner)
    T = T_NOM / (1 + p["ppm"] * 1e-6)
    L, F = p["lead"], len(msgs)
    K = L + F * FRAME_BITS + p["trail"]                 # rising edges in all

    # what the receiver must capture at rising edge k: (frame sync, data)
    bits = []
    for k in range(K):
        j = k - L                                        # bit index in the frame stream
        fs = any(0 <= k - (L - 1 + f * FRAME_BITS) < p["fsw"] for f in range(F))
        if 0 <= j < F * FRAME_BITS:
            f, r = divmod(j, FRAME_BITS)
            s, b = divmod(r, SLOT_BITS)
            d = msgs[f][s] >> (SLOT_BITS - 1 - b) & 1
        else:
            d = 0
        bits.append((int(fs), d))

    t0 = p["idle"] * NS + p["phase"] + T                 # first rising edge, ns
    rise = [t0 + k * T + (rng.uniform(-p["jitter"], p["jitter"]) if p["jitter"] else 0.0)
            for k in range(K)]
    fall = [r + p["high"] * T for r in rise]

    def change(k):          # when the value captured at edge k appears (k = K: back to idle)
        prev_r = rise[k - 1] if k > 0 else rise[0] - T
        prev_f = fall[k - 1] if k > 0 else prev_r + p["high"] * T
        return min(prev_f + p["prop"], prev_r + LATEST * T)

    q = lambda t: math.ceil(t / NS)                      # first sample at or after t
    R, Fl = [q(t) for t in rise], [q(t) for t in fall]
    C = [q(change(k)) for k in range(K + 1)]
    for k in range(K):
        assert R[k] < Fl[k] and (k + 1 == K or Fl[k] < R[k + 1]), "clock pulse lost"
        assert (k == 0 or R[k - 1] < C[k]) and C[k] <= R[k], "data hold/setup lost"
    n = max(Fl[-1], C[K]) + 1
    sig = [0] * n
    CLK, FS, DAT = 1 << CHANNELS["clock"], 1 << CHANNELS["frame"], 1 << CHANNELS["data"]
    for k in range(K):
        for i in range(R[k], Fl[k]):
            sig[i] |= CLK
        fs, d = bits[k]
        v = (FS if fs else 0) | (DAT if d else 0)
        if v:
            for i in range(C[k], C[k + 1]):
                sig[i] |= v
    return sig
