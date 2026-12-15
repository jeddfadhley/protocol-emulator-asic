"""Receive-round hidden test for spdif (S/PDIF, IEC 60958 consumer).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names. See NOTES.md for every choice made here.

The signal: one S/PDIF line (biphase-mark coded, IEC 60958-1 clause 4.2 /
5.2 and 5.3, 48 kHz frame rate, IEC 60958-3 consumer, clock accuracy
Level II). The sender starts from idle (low) at the first frame of a
channel-status block (preamble Z / "B"), sends one frame per message, and
then stops: the next preamble's first 3-UI pulse, then the line goes low
and stays low.

One message = one frame = two subframes (channel 1, channel 2), each with a
24-bit audio word (time slots 4-27, LSB first; aux + 20-bit sample), the
validity bit V, the user bit U and the channel-status bit C. The parity bit
and the preambles are framing/check, not message content.
"""

DECODER = "spdif"
CHANNELS = {"data": 16}          # ui_in[0]
OPTIONS = {}                     # the decoder has no options
STACK = ()
ANNOTATION = "sample"            # the 24-bit audio word of each subframe
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 16                  # at most; messages() draws 10..16

FS_NOMINAL = 48_000.0            # frames per second (IEC 60958-3 / IEC 60958-1)
UI_PER_FRAME = 128               # 64 time slots x 2 unit intervals
PPM = 1000.0                     # Level II clock accuracy, IEC 60958-3
JITTER_UI = 0.025                # peak edge displacement (0.05 UI peak-to-peak)
LEAD_MIN, LEAD_MAX = 1000, 1500  # idle clocks before the first edge

# Preamble half-cell patterns for a preceding line level of 0
# (IEC 60958-1, preambles X, Y, Z).
PRE_Z = "11101000"   # channel 1, first frame of a block
PRE_X = "11100010"   # channel 1, other frames
PRE_Y = "11100100"   # channel 2

AUDIO_EXTREMES = [0x000000, 0xFFFFFF, 0x800000, 0x7FFFFF, 0x000001,
                  0xFFFFF0, 0x00000F, 0x555555, 0xAAAAAA, 0x80000F]


def _channel_status(rng):
    """Consumer channel-status bits 0..23 (IEC 60958-3 clause 5.2), as a real
    consumer sender would set them: bit 0 = 0 (consumer), bit 1 = 0 (linear
    PCM), bit 2 copyright, bits 3-5 emphasis, bits 6-7 mode 0, bits 8-15
    category code, bits 16-19 source number, bits 20-23 channel number."""
    bits = [0] * 192
    bits[2] = rng.randint(0, 1)
    if rng.randint(0, 1):
        bits[3] = 1                                   # 50/15 us pre-emphasis
    cat = rng.randrange(256)
    for k in range(8):
        bits[8 + k] = cat >> k & 1
    src = rng.randrange(16)
    for k in range(4):
        bits[16 + k] = src >> k & 1
    # bits 24-27: sampling frequency 48 kHz = 0100 (bit 25 = 1); 28-29 = 00 Level II
    bits[25] = 1
    return bits


def messages(rng):
    """The test messages: one per frame, in order, the frames of one block
    starting at its first frame. Each is
    {"ch1": {"audio", "v", "u", "c"}, "ch2": {...}} with audio 0..0xFFFFFF."""
    n = rng.randint(10, N_MESSAGES)
    cs = _channel_status(rng)
    audios = [rng.randrange(1 << 24) for _ in range(2 * n)]
    # some 20-bit samples with aux = 0, and the extremes, at random places
    for k in rng.sample(range(2 * n), 3):
        audios[k] = rng.randrange(1 << 20) << 4
    spots = rng.sample(range(2 * n), len(AUDIO_EXTREMES))
    for k, v in zip(spots, AUDIO_EXTREMES):
        audios[k] = v
    vs = [1 if rng.random() < 0.25 else 0 for _ in range(2 * n)]
    vs[rng.randrange(2 * n)] = 1
    vs[rng.randrange(2 * n)] = 0
    us = [rng.randint(0, 1) for _ in range(2 * n)]
    msgs = []
    for i in range(n):
        m = {}
        for j, ch in enumerate(("ch1", "ch2")):
            k = 2 * i + j
            m[ch] = {"audio": audios[k], "v": vs[k], "u": us[k], "c": cs[i]}
        msgs.append(m)
    return msgs


def payload_bits(msg):
    """2 subframes x (24 audio + V + U + C) = 54."""
    return 2 * (24 + 3)


def expected(msgs):
    """The decoder needs the first frame's channel-1 subframe to find the
    three pulse widths (it locks on the first 2-UI pulse in that subframe,
    which always exists: channel-status bit 0 of a consumer block is 0), so
    it shows every subframe's audio word except that first one."""
    out = []
    for m in msgs:
        for ch in ("ch1", "ch2"):
            out.append("Audio 0x%x" % m[ch]["audio"])
    return out[1:]


def _subframe_bits(sf):
    """Time slots 4..31: audio LSB first, V, U, C, even parity."""
    bits = [sf["audio"] >> k & 1 for k in range(24)] + [sf["v"], sf["u"], sf["c"]]
    bits.append(sum(bits) & 1)
    return bits


def _halves(msgs):
    """The line level for every unit interval (half time slot) of the
    stream, from the first preamble to the lead-out, starting from level 0."""
    out = []
    level = 0
    for i, m in enumerate(msgs):
        for j, ch in enumerate(("ch1", "ch2")):
            pre = PRE_Y if j else (PRE_Z if i == 0 else PRE_X)
            for h in pre:
                out.append(level ^ int(h))
            level = out[-1]           # preambles end on the preceding level
            for b in _subframe_bits(m[ch]):
                level ^= 1            # transition at every cell start
                out.append(level)
                if b:
                    level ^= 1        # and in the middle for a 1
                out.append(level)
    assert level == 0
    # the sender stops: the next preamble's first 3-UI pulse, then low
    out += [1, 1, 1]
    return out


CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    """Biphase-mark stream at 48 kHz frame rate (6.144 MUI/s), clock off by
    up to +-1000 ppm (Level II), each edge displaced by up to +-0.025 UI
    (jitter), sampled at 50 MHz. corner "fast": +1000 ppm, edges alternately
    +-0.025 UI, shortest lead-in; "slow": -1000 ppm, edges alternately
    -+0.025 UI, longest lead-in."""
    if corner is None:
        ppm = rng.uniform(-PPM, PPM)
        lead = rng.randint(LEAD_MIN, LEAD_MAX)
        phase = rng.random()
        jit = lambda k: rng.uniform(-JITTER_UI, JITTER_UI)
    elif corner == "fast":
        ppm, lead, phase = PPM, LEAD_MIN, 0.0
        jit = lambda k: JITTER_UI if k % 2 == 0 else -JITTER_UI
    elif corner == "slow":
        ppm, lead, phase = -PPM, LEAD_MAX, 0.5
        jit = lambda k: -JITTER_UI if k % 2 == 0 else JITTER_UI
    else:
        raise ValueError(f"unknown corner {corner!r}")
    ui = SAMPLERATE / (FS_NOMINAL * (1 + ppm * 1e-6) * UI_PER_FRAME)   # clocks per UI
    halves = _halves(msgs)
    edges = []                    # sample index of each transition
    prev = 0
    k = 0
    for n, lvl in enumerate(halves + [0]):
        if lvl != prev:
            t = lead + phase + (n + jit(k)) * ui
            k += 1
            idx = int(-(-t // 1))  # first sample at or after the edge
            edges.append(idx)
            prev = lvl
    end = edges[-1] + int(8 * ui)
    sig = [0] * end
    bit = CHANNELS["data"]
    level = 0
    for a, b in zip(edges, edges[1:] + [end]):
        level ^= 1
        if level:
            v = 1 << bit
            for s in range(a, b):
                sig[s] = v
    return sig
