"""Receive-round hidden test for miller (ISO/IEC 14443 Type A, PCD -> PICC,
modified Miller coding at fc/128, about 106 kbit/s).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Clock: one sample per chip clock, 50 MHz.

Signal: one line, the demodulated envelope of the reader's (PCD's) field on
ui_in[0] (bit 16): 1 = carrier on (idle), 0 = pause (100 % ASK). Every
sequence X or Z is one low pause; sequence Y has none.
"""

DECODER = "miller"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {"baudrate": 105938,     # fc / 128 = 13.56 MHz / 128 = 105,937.5 bit/s
           "edge": "falling"}      # modified Miller: a pause begins with a falling edge
STACK = ()
ANNOTATION = "bitstring"           # the whole frame's bits, one text per frame
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

BIT = 1 << 16                      # the data line's bit in a sample

# ---- timing limits (ISO/IEC 14443-2, ISO/IEC 14443-3; see NOTES.md) ----
FC_NOM = 13.56e6                   # carrier, 14443-2 sec. 6: 13.56 MHz +- 7 kHz
FC_TOL = 7e3
PAUSE_MIN, PAUSE_MAX = 2.0e-6, 3.0e-6      # t1, 14443-2 sec. 8.1.2 (106 kbit/s pause)
JITTER = 0.2e-6                    # per-edge jitter of the pause start (no spec value)
GAP_MIN_FC = 1172                  # 14443-3 sec. 6.2.1.2: min frame delay 1172/fc
GAP_MAX = 1.0e-3                   # longest idle between frames we use (no spec max)
LEAD_IDLE = 1000                   # idle samples before the first gap


# ---- messages ---------------------------------------------------------------

def _bits_lsb(byte, n=8):
    return "".join(str(byte >> i & 1) for i in range(n))


def _odd_parity(byte):
    return "0" if bin(byte).count("1") % 2 else "1"


def _crc_a(data):
    crc = 0x6363                   # ISO/IEC 14443-3 Annex B, CRC_A
    for b in data:
        b ^= crc & 0xFF
        b = (b ^ (b << 4)) & 0xFF
        crc = ((crc >> 8) ^ (b << 8) ^ (b << 3) ^ (b >> 4)) & 0xFFFF
    return [crc & 0xFF, crc >> 8]


def _standard(data):
    """Standard frame: each byte LSB first followed by its odd parity bit."""
    return "".join(_bits_lsb(b) + _odd_parity(b) for b in data)


def _short(cmd):
    """Short frame: 7 bits, LSB first, no parity."""
    return _bits_lsb(cmd, 7)


def messages(rng):
    """Each message is the string of bits between start and end of
    communication, in transmission order ('0'/'1')."""
    m = []
    m.append(_short(0x26))                                   # REQA
    m.append(_short(0x52))                                   # WUPA
    m.append(_short(rng.randrange(0x80)))                    # any 7-bit short frame
    sel = rng.choice([0x93, 0x95, 0x97])
    m.append(_standard([sel, 0x20]))                         # ANTICOLLISION
    # bit-oriented anticollision frame: SEL, NVB, k whole UID bytes, j bits
    k, j = rng.randrange(0, 4), rng.randrange(1, 8)
    uid = [rng.randrange(256) for _ in range(5)]
    nvb = (2 + k) << 4 | j
    m.append(_standard([sel, nvb] + uid[:k]) + _bits_lsb(uid[k], j))
    uid[4] = uid[0] ^ uid[1] ^ uid[2] ^ uid[3]               # BCC
    d = [sel, 0x70] + uid
    m.append(_standard(d + _crc_a(d)))                       # SELECT
    d = [0x50, 0x00]
    m.append(_standard(d + _crc_a(d)))                       # HLTA
    d = [0xE0, rng.randrange(256)]
    m.append(_standard(d + _crc_a(d)))                       # RATS
    # extreme bytes: long runs of zeros and ones, alternating patterns
    d = [0x00] * rng.randrange(2, 6) + [0xFF] * rng.randrange(2, 6)
    m.append(_standard(d))
    d = [rng.choice([0x55, 0xAA, 0x00, 0xFF, 0x01, 0x80]) for _ in range(rng.randrange(3, 9))]
    m.append(_standard(d))
    # I-blocks with random payload, one long
    for n in (rng.randrange(1, 16), rng.randrange(48, 65)):
        d = [rng.choice([0x02, 0x03])] + [rng.randrange(256) for _ in range(n)]
        m.append(_standard(d + _crc_a(d)))
    rng.shuffle(m)
    return m


def payload_bits(msg):
    """Every bit between start and end of communication (parity bits are
    on the wire and the receiver returns them)."""
    return len(msg)


def expected(msgs):
    out = []
    for bits in msgs:
        allbits = "0" + bits + "0"       # start of communication, frame, end of communication
        s = ""
        for i, b in enumerate(allbits, 1):
            s += b
            if i % 4 == 0:
                s += " "
        out.append(s)
    return out


# ---- signal -------------------------------------------------------------------

CORNERS = ["fast", "slow"]


def _pick(rng, corner, lo, hi, fast_is_lo):
    if corner == "fast":
        return lo if fast_is_lo else hi
    if corner == "slow":
        return hi if fast_is_lo else lo
    return rng.uniform(lo, hi)


def _pauses(bits):
    """Pause positions in bit periods from the frame start (14443-2 sec. 8.1.3):
    start = Z; 1 = X; 0 = Y after a 1, else Z; end = logic 0 then Y."""
    pos = [0.0]                          # start of communication: Z
    prev = "0"
    for i, b in enumerate(bits + "0", 1):
        if b == "1":
            pos.append(i + 0.5)          # X: pause in the middle
        elif prev == "0":
            pos.append(float(i))         # Z: pause at the start
        prev = b                         # Y after a 1: no pause
    return pos, len(bits) + 3            # SoC + bits + EoC 0 + Y


def stimulus(msgs, rng, corner=None):
    fs = SAMPLERATE
    edges = []                           # (start_clock, end_clock) of every pause
    t = LEAD_IDLE / fs
    sign = 1
    for bits in msgs:
        fc = _pick(rng, corner, FC_NOM - FC_TOL, FC_NOM + FC_TOL, fast_is_lo=False)
        gap = _pick(rng, corner, GAP_MIN_FC / fc, GAP_MAX, fast_is_lo=True)
        t += gap
        T = 128 / fc
        pos, nslots = _pauses(bits)
        for p in pos:
            if corner:
                jit = sign * JITTER
                sign = -sign
            else:
                jit = rng.uniform(-JITTER, JITTER)
            width = _pick(rng, corner, PAUSE_MIN, PAUSE_MAX, fast_is_lo=True)
            a = t + p * T + jit
            edges.append((round(a * fs), round((a + width) * fs)))
        t += nslots * T
    fc = _pick(rng, corner, FC_NOM - FC_TOL, FC_NOM + FC_TOL, fast_is_lo=False)
    t += _pick(rng, corner, GAP_MIN_FC / fc, GAP_MAX, fast_is_lo=True)
    n = round(t * fs)
    sig = [BIT] * n
    for a, b in edges:
        for k in range(a, b):
            sig[k] = 0
    return sig
