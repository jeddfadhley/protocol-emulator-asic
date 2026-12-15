"""Receive-round hidden test for pjdl (PJDL, the PJON "Padded Jittering Data Link").

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Spec: PJDL v4.1 (https://www.pjon.org/PJDL-specification-v4.1.php):
communication modes (mode 1: data bit 44 us, padding bit 116 us), byte
transmission (synchronization pad = padding bit high + one data bit low,
then 8 data bits LSB first), frame transmission (frame initializer of 3
synchronization pads, then the bytes, each with its own synchronization
pad), medium access (the line idles low; a sender starts only after the
line was low for one byte time plus a small random time), synchronous
response (optional; not requested here, so no reply is on the wire).

Clock: one sample per chip clock, 50 MHz. Signal: single wire on
ui_in[0] (bit 16), idle low.
"""

DECODER = "pjdl"
CHANNELS = {"data": 16}                      # ui_in[0]
OPTIONS = {"mode": 1, "idle_add_us": 4}      # mode 1: the spec's default mode
STACK = ()
ANNOTATION = "frame_bytes"                   # one text per frame, every byte in it
SAMPLERATE = 50e6
TAIL_CLOCKS = 50_000     # 1 ms more idle: the decoder closes a frame only after
#                          the line has been low for more than one byte time

N_MESSAGES = 12

# Mode 1 nominal durations (PJDL v4.1, "Communication modes"), microseconds.
DATA_US = 44.0
PAD_US = 116.0
BYTE_US = PAD_US + 9 * DATA_US              # sync pad (pad + low bit) + 8 bits = 512 us

# Sender timing tolerance (the spec gives none; see NOTES.md).
RATE_TOL = 0.015         # every duration of one frame scaled by 1 +- 1.5 %
JITTER_US = 1.0          # each edge independently displaced by +- 1 us
GAP_EXTRA_US = (0.0, 500.0)   # idle before a frame = one byte time + this random delay

SPECIALS = [0x00, 0xFF, 0x01, 0x80, 0x55, 0xAA, 0x7F, 0xFE]
MAX_LEN = 50             # PJON's default maximum packet length


def messages(rng):
    """Each message is one PJDL frame: the list of its data bytes (ints
    0..255) in wire order. The frame initializer and the synchronization pads
    are framing, not part of the message."""
    msgs = []
    msgs.append([rng.choice(SPECIALS)])                              # shortest frame
    msgs.append([rng.randrange(256) for _ in range(MAX_LEN)])        # longest frame
    msgs.append([0x00] * rng.randint(2, 8))                          # long low runs
    msgs.append([0xFF] * rng.randint(2, 8))                          # high bit runs into pads
    sp = SPECIALS[:]
    rng.shuffle(sp)
    msgs.append(sp)                                                  # every extreme byte
    while len(msgs) < N_MESSAGES:
        n = rng.randint(2, 24)
        msgs.append([rng.randrange(256) for _ in range(n)])
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    return 8 * len(msg)


def expected(msgs):
    return ["INIT " + " ".join("{:02x}".format(b) for b in m) for m in msgs]


# corner: (rate factor sign, jitter sign of rising edges, idle delay end)
#   fast        shortest bit times, high pulses 2 us shorter, shortest idle
#   slow        longest bit times, high pulses 2 us longer, longest idle
#   fast-wide   shortest bit times, high pulses 2 us longer (lows shortest)
#   slow-narrow longest bit times, high pulses 2 us shorter (lows longest)
_CORNER = {"fast": (-1, +1, 0), "slow": (+1, -1, 1),
           "fast-wide": (-1, -1, 0), "slow-narrow": (+1, +1, 1)}
CORNERS = list(_CORNER)


def _slots(msg):
    """(level, nominal duration in us) for one frame, PJDL v4.1."""
    out = []
    for _ in range(3):                       # frame initializer: 3 sync pads
        out += [(1, PAD_US), (0, DATA_US)]
    for b in msg:
        out += [(1, PAD_US), (0, DATA_US)]   # sync pad of this byte
        out += [((b >> i) & 1, DATA_US) for i in range(8)]   # LSB first
    return out


def stimulus(msgs, rng, corner=None):
    """The line as a bus monitor sees it while one PJDL mode-1 sender sends
    msgs, one frame each, no synchronous response requested. Per frame: a
    rate factor (the sender's clock and delay calibration; frames on a
    multi-master bus may come from different devices) and the idle delay
    before it; per edge: jitter. Corners: see _CORNER."""
    hi = 1 << CHANNELS["data"]
    edges = []          # (time_us, level after the edge)
    t = 0.0
    frames = list(msgs)
    for k in range(len(frames) + 1):
        if corner:
            rs, rj, ge = _CORNER[corner]
            s, extra = 1 + rs * RATE_TOL, GAP_EXTRA_US[ge]
        else:
            s = 1 + rng.uniform(-RATE_TOL, RATE_TOL)
            extra = rng.uniform(*GAP_EXTRA_US)
        t += BYTE_US * s + extra             # idle low: one byte time + random delay
        if k == len(frames):
            break                            # trailing idle after the last frame
        level = 0
        for lv, dur in _slots(frames[k]):
            if lv != level:
                if corner:      # rising edges moved by rj, falling edges the other way
                    j = rj * JITTER_US if lv else -rj * JITTER_US
                else:
                    j = rng.uniform(-JITTER_US, JITTER_US)
                edges.append((t + j, lv))
                level = lv
            t += dur * s
        if level:
            j = -rj * JITTER_US if corner else rng.uniform(-JITTER_US, JITTER_US)
            edges.append((t + j, 0))         # last data bit high: line falls at its end
    end = int(round(t * SAMPLERATE / 1e6))
    sig = []
    pos, val = 0, 0
    for tu, lv in edges:
        n = int(round(tu * SAMPLERATE / 1e6))
        sig.extend([val] * (n - pos))
        pos, val = n, (hi if lv else 0)
    sig.extend([val] * (end - pos))
    return sig
