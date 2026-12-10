"""Receive-round hidden test for sae_j1850_vpw.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

Protocol: SAE J1850 VPW (Variable Pulse Width), 1X (10.4 kbit/s average),
consolidated three-byte header, CRC-8, no in-frame response (K bit = 1).
The bus idles passive (low); "active" is high. See NOTES.md for the
choices and the spec sections relied on.

Clock: 50 MHz, one sample per clock. Signal: the single bus line on
ui_in[0] (bit 16).
"""

DECODER = "sae_j1850_vpw"
CHANNELS = {"data": 16}      # ui_in[0]
OPTIONS = {}                 # the decoder has no options (active-high, 1X/4X auto)
STACK = ()
ANNOTATION = "byte"          # every frame byte, header through CRC
SAMPLERATE = 50e6
TAIL_CLOCKS = 20_000         # 400 us idle: more than an EOF (> 239 us) for the last frame

N_MESSAGES = 12

US = 50                      # clocks per microsecond at 50 MHz
BIT = 1 << CHANNELS["data"]

# SAE J1850 VPW 1X transmitter symbol timing (min, max) in microseconds,
# SAE J1850 VPW symbol timing table (Tv1..Tv6).
TV1_SHORT = (49, 79)         # short symbol, nominal 64
TV2_LONG = (112, 145)        # long symbol, nominal 128
TV3_SOF = (182, 218)         # SOF, nominal 200
# Passive time from the end of a frame's last bit to the next SOF: at least
# IFS (Tv6, transmitter min 300 us). The spec sets no maximum (the bus may
# idle for ever); 600 us is the examiner's bound for a busy bus.
GAP = (300, 600)

CORNERS = ["fast", "slow", "narrow", "skew"]


def crc8_j1850(data):
    """SAE J1850 CRC: x^8 + x^4 + x^3 + x^2 + 1, preset 0xFF, inverted."""
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1D) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc ^ 0xFF


def _header0(rng, prio=None):
    """First header byte: priority (bits 7-5), H=0 (three-byte header),
    K=1 (no in-frame response), Y (bit 2) and ZZ (bits 1-0) any."""
    if prio is None:
        prio = rng.randrange(8)
    return prio << 5 | 0 << 4 | 1 << 3 | rng.randrange(8)


def messages(rng):
    """N_MESSAGES frames as {"header": [3 bytes], "data": [1..8 bytes]}.
    The CRC is not part of the message (a check field)."""
    n = N_MESSAGES
    lengths = [1, 8, 8, 1] + [rng.randint(1, 8) for _ in range(n - 4)]
    rng.shuffle(lengths)
    special = list(range(n))
    rng.shuffle(special)
    zero_i, ones_i, p0_i, p7_i, ext_i = special[:5]
    msgs = []
    for i, ln in enumerate(lengths):
        prio = 0 if i == p0_i else 7 if i == p7_i else None
        hdr = [_header0(rng, prio), rng.randrange(256), rng.randrange(256)]
        if i == ext_i:                       # extreme address values
            hdr[1:] = rng.choice([[0x00, 0xFF], [0xFF, 0x00]])
        if i == zero_i:
            data = [0x00] * ln
        elif i == ones_i:
            data = [0xFF] * ln
        else:
            data = [rng.randrange(256) for _ in range(ln)]
        msgs.append({"header": hdr, "data": data})
    return msgs


def payload_bits(msg):
    """8 bits per header byte and per data byte (the CRC is not counted)."""
    return 8 * (len(msg["header"]) + len(msg["data"]))


def _frame(msg):
    b = list(msg["header"]) + list(msg["data"])
    return b + [crc8_j1850(b)]


def expected(msgs):
    """Every frame byte (header, data, CRC) as two lower-case hex digits."""
    return ["{:02x}".format(b) for m in msgs for b in _frame(m)]


def _pick(rng, rng_us, end):
    lo, hi = rng_us
    if end == "min":
        return lo * US
    if end == "max":
        return hi * US
    return rng.randint(lo * US, hi * US)


# For each corner: which end of each range (short active, short passive,
# long active, long passive, SOF, gap).
_CORNER_ENDS = {
    "fast":   dict(sa="min", sp="min", la="min", lp="min", sof="min", gap="min"),
    "slow":   dict(sa="max", sp="max", la="max", lp="max", sof="max", gap="max"),
    # shorts as long and longs as short as allowed: hardest to tell apart
    "narrow": dict(sa="max", sp="max", la="min", lp="min", sof="min", gap="min"),
    # active symbols stretched, passive ones shrunk (asymmetric wave shaping)
    "skew":   dict(sa="max", sp="min", la="max", lp="min", sof="max", gap="min"),
}


def stimulus(msgs, rng, corner=None):
    """The bus as a monitor sees it: idle low, then for each frame SOF
    (active) and 8 VPW symbols per byte, MSB first, alternating passive /
    active, then passive EOF + IFS until the next frame. Every symbol's
    width is drawn independently inside its transmitter window (or held at
    the corner's end); every inter-frame gap likewise."""
    ends = _CORNER_ENDS[corner] if corner else dict.fromkeys(
        ("sa", "sp", "la", "lp", "sof", "gap"))
    out = []
    lo, hi = 0, BIT
    out.extend([lo] * _pick(rng, GAP, ends["gap"]))          # bus idle before the first SOF
    for m in msgs:
        out.extend([hi] * _pick(rng, TV3_SOF, ends["sof"]))
        active = False                                       # the first bit after SOF is passive
        for byte in _frame(m):
            for k in range(7, -1, -1):
                bit = byte >> k & 1
                if active:       # active: 1 short, 0 long
                    w = _pick(rng, TV1_SHORT, ends["sa"]) if bit else _pick(rng, TV2_LONG, ends["la"])
                    out.extend([hi] * w)
                else:            # passive: 0 short, 1 long
                    w = _pick(rng, TV2_LONG, ends["lp"]) if bit else _pick(rng, TV1_SHORT, ends["sp"])
                    out.extend([lo] * w)
                active = not active
        assert not active        # every byte ends on an active symbol
        out.extend([lo] * _pick(rng, GAP, ends["gap"]))      # EOF + IFS
    return out
