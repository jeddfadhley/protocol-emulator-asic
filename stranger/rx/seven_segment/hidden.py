"""Receive-round hidden test for seven_segment (a single static 7-segment
digit with decimal point, common-cathode / active-high segment lines).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

One message = one segment pattern shown on the digit: an int 0..255,
bit 0 = segment a, bit 1 = b, ... bit 6 = g, bit 7 = dp (1 = lit). The
blank pattern (0) is the idle state and is never a message. A message is
one maximal stretch of a constant non-blank pattern; the sender either
switches straight to the next pattern or blanks the digit for a short
interval first (it must blank when the next pattern equals the current one).
"""

DECODER = "seven_segment"
# Segments a-d on ui_in[0..3], e on ui_in[7], f, g, dp on uio[0..2].
CHANNELS = {"a": 16, "b": 17, "c": 18, "d": 19, "e": 23, "f": 0, "g": 1, "dp": 2}
SEG_ORDER = ["a", "b", "c", "d", "e", "f", "g", "dp"]
OPTIONS = {"polarity": "common-cathode", "show_unknown": "yes"}
STACK = ()
ANNOTATION = "decoded-digit"
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 14          # nominal; messages() draws 12..16

US = 50                  # clocks per microsecond at 50 MHz

# Timing (examiner's choice, see NOTES.md: no formal spec gives tolerances).
HOLD_MIN, HOLD_MAX = 500 * US, 2000 * US      # each pattern is shown 0.5 .. 2 ms
GAP_MIN, GAP_MAX = 1 * US, 50 * US            # blanking, where used: 1 .. 50 us
LEAD_MIN, LEAD_MAX = 1000, 100 * US           # idle (blank) before first message
TRAIL_MIN, TRAIL_MAX = 1 * US, 100 * US       # blank after last message

# The decoder's character table, A..G -> text (for expected() only).
_D = {
    (0, 0, 0, 0, 0, 0, 0): ' ', (0, 1, 0, 0, 0, 1, 0): '"', (1, 1, 0, 1, 1, 1, 1): "&",
    (0, 0, 0, 0, 0, 1, 0): "'", (0, 1, 0, 0, 0, 0, 0): "'", (0, 0, 1, 1, 0, 0, 0): ',',
    (0, 0, 0, 0, 0, 0, 1): '-', (0, 0, 0, 0, 1, 0, 0): '.', (1, 1, 1, 1, 1, 1, 0): '0',
    (0, 1, 1, 0, 0, 0, 0): '1', (1, 1, 0, 1, 1, 0, 1): '2', (1, 1, 1, 1, 0, 0, 1): '3',
    (0, 1, 1, 0, 0, 1, 1): '4', (1, 0, 1, 1, 0, 1, 1): '5', (1, 0, 1, 1, 1, 1, 1): '6',
    (1, 1, 1, 0, 0, 1, 0): '7', (1, 1, 1, 0, 0, 0, 0): '7', (1, 1, 1, 1, 1, 1, 1): '8',
    (1, 1, 1, 1, 0, 1, 1): '9', (1, 0, 0, 0, 0, 0, 1): '=', (0, 0, 0, 1, 0, 0, 1): '=',
    (1, 1, 0, 0, 1, 0, 1): '?', (1, 1, 1, 0, 1, 1, 1): 'A', (1, 1, 1, 1, 1, 0, 1): 'a',
    (0, 0, 1, 1, 1, 1, 1): 'b', (1, 0, 0, 1, 1, 1, 0): 'C', (0, 0, 0, 1, 1, 0, 1): 'c',
    (0, 1, 1, 1, 1, 0, 1): 'd', (1, 0, 0, 1, 1, 1, 1): 'E', (1, 0, 0, 0, 1, 1, 1): 'F',
    (1, 0, 1, 1, 1, 1, 0): 'G', (0, 1, 1, 0, 1, 1, 1): 'H', (0, 0, 1, 0, 1, 1, 1): 'h',
    (0, 0, 0, 0, 1, 1, 0): 'I', (1, 0, 0, 0, 1, 0, 0): 'i', (0, 0, 1, 0, 0, 0, 0): 'i',
    (0, 1, 1, 1, 1, 0, 0): 'J', (0, 1, 1, 1, 0, 0, 0): 'J', (1, 0, 1, 1, 0, 0, 0): 'j',
    (1, 0, 1, 0, 1, 1, 1): 'K', (0, 0, 0, 1, 1, 1, 0): 'L', (1, 0, 1, 0, 1, 0, 0): 'M',
    (1, 0, 1, 0, 1, 0, 1): 'M', (1, 1, 1, 0, 1, 1, 0): 'N', (0, 0, 1, 0, 1, 0, 1): 'n',
    (0, 0, 1, 1, 1, 0, 1): 'o', (1, 1, 0, 0, 1, 1, 1): 'p', (1, 1, 1, 0, 0, 1, 1): 'q',
    (1, 1, 0, 0, 1, 1, 0): 'R', (0, 0, 0, 0, 1, 0, 1): 'r', (0, 0, 0, 1, 1, 1, 1): 't',
    (0, 0, 1, 1, 1, 0, 0): 'u', (0, 1, 0, 1, 0, 1, 0): 'V', (0, 1, 0, 0, 1, 1, 1): 'V',
    (0, 1, 1, 1, 1, 1, 0): 'V', (0, 1, 0, 0, 0, 1, 1): 'v', (0, 1, 0, 1, 0, 1, 1): 'W',
    (0, 0, 1, 0, 1, 0, 0): 'x', (0, 1, 1, 1, 0, 1, 1): 'y', (1, 1, 0, 1, 1, 0, 0): 'Z',
    (1, 1, 0, 0, 0, 1, 0): '^', (0, 0, 0, 1, 0, 0, 0): '_',
}

_KNOWN = sorted(sum(b << i for i, b in enumerate(k)) for k in _D)   # 7-bit codes


def _text(code):
    t = _D.get(tuple((code >> i) & 1 for i in range(7)), '#')
    return t + '.' if code & 0x80 else t


def messages(rng):
    """12..16 segment patterns (ints 1..255). Always includes all segments
    lit with dp (0xFF), all a-g without dp (0x7F), dp alone (0x80), single
    segments, a pattern that is no known character, digits, and one pattern
    repeated back-to-back."""
    n = rng.randint(12, 16)
    unknown = [c for c in range(1, 128) if c not in _KNOWN]
    digits = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x6F]
    must = [0xFF, 0x7F, 0x80,
            1 << rng.randrange(7),                       # one lone segment
            (1 << rng.randrange(7)) | 0x80,              # lone segment + dp
            rng.choice(unknown) | (0x80 * rng.randrange(2)),
            rng.choice(digits),
            rng.choice(_KNOWN[1:]) | 0x80]
    rest = [rng.randint(1, 255) for _ in range(n - len(must) - 1)]
    pool = must + rest
    rng.shuffle(pool)
    k = rng.randrange(len(pool))
    pool.insert(k, pool[k])                              # a back-to-back repeat
    return pool


def payload_bits(msg):
    return 8          # 7 segments + decimal point


def expected(msgs):
    # Where the sender blanks is fixed by the messages (_blank_before); only
    # the lengths vary with timing. A blank period shows as ' '.
    out = [' ']                      # the idle blank before the first message
    for i, m in enumerate(msgs):
        if i and _blank_before(msgs, i):
            out.append(' ')
        out.append(_text(m))
    return out


def _blank_before(msgs, i):
    """Whether the sender blanks between message i-1 and i. Decided by the
    messages only (so expected() is independent of timing): always before a
    repeat, and before every third message otherwise."""
    return msgs[i] == msgs[i - 1] or i % 3 == 0


CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    def word(code):
        v = 0
        for i, name in enumerate(SEG_ORDER):
            if (code >> i) & 1:
                v |= 1 << CHANNELS[name]
        return v

    def pick(lo, hi):
        if corner == "fast":
            return lo
        if corner == "slow":
            return hi
        return rng.randint(lo, hi)

    sig = [0] * pick(LEAD_MIN, LEAD_MAX)
    for i, m in enumerate(msgs):
        if i and _blank_before(msgs, i):
            sig += [0] * pick(GAP_MIN, GAP_MAX)
        sig += [word(m)] * pick(HOLD_MIN, HOLD_MAX)
    sig += [0] * pick(TRAIL_MIN, TRAIL_MAX)
    return sig
