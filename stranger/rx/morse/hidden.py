"""Receive-round hidden test for sigrok's "morse" decoder.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Clock: one sample per chip clock. A Morse transmission at the standard
amateur speed of 20 words per minute (PARIS) has a 60 ms unit; the test
transmission below lasts about 70 s, which cannot fit 40,000,000 clocks at
50 MHz (0.8 s, about 13 units) even with 4 one-letter messages (about 80
units = 4.8 s). The clock is therefore lowered to 500 kHz, the highest
round clock (1-2-5 steps) at which the longest possible signal of this test
fits (about 27 million clocks at the slow corner, 54 s; at 1 MHz it would need 54 million, see NOTES.md).

Signal bits: the keyed line ("data", 1 = key down / tone on, idle 0) is on
ui_in[0] (bit 16). The chip only listens: Morse has no reply.
"""

DECODER = "morse"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {"timeunit": 0.06}       # nominal unit at 20 WPM (PARIS): 1.2 s / 20
STACK = ()
ANNOTATION = "word"                # whole words: every character of a message
SAMPLERATE = 500e3
TAIL_CLOCKS = 10_000

N_MESSAGES = 10

# ITU-R M.1677-1, section 1.1: the characters a message may contain, in the
# message's own spelling (uppercase ASCII, plus E-acute), with their codes.
CODES = {
    # 1.1.1 letters
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "É": "..-..",
    "F": "..-.", "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-",
    "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-",
    "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--",
    "X": "-..-", "Y": "-.--", "Z": "--..",
    # 1.1.2 figures
    "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....",
    "6": "-....", "7": "--...", "8": "---..", "9": "----.", "0": "-----",
    # 1.1.3 punctuation marks and miscellaneous signs (characters only)
    ".": ".-.-.-", ",": "--..--", ":": "---...", "?": "..--..", "'": ".----.",
    "-": "-....-", "/": "-..-.", "(": "-.--.", ")": "-.--.-", '"': ".-..-.",
    "=": "-...-", "+": ".-.-.", "@": ".--.-.",
}
START = "-.-.-"        # 1.1.3 starting signal (to precede every transmission)
END_OF_WORK = "...-.-"  # 1.1.3 end of work

# How sigrok's decoder spells each character (its own alphabet table).
_SHOWN = {"'": "’", '"': "“ ”", "É": "é"}

# Timing (NOTES.md): ITU-R M.1677-1 section 2 fixes the ratios; real senders
# vary speed, weighting and per-element timing within these limits.
WPM_MIN, WPM_MAX = 19.0, 21.0      # speed, per transmission (PARIS: unit = 1.2 s / WPM)
WEIGHT = 0.10                      # marks +w units, spaces -w units, |w| <= 0.10
JITTER = 0.05                      # each element x (1 + j), |j| <= 5 %
LEAD_UNITS = 7.0                   # idle before the first mark: 1,000 clocks + 0..7 units

CORNERS = ["fast-heavy", "fast-light", "slow-heavy", "slow-light"]


def messages(rng):
    """Ten words that together use every character of ITU-R M.1677-1 1.1
    exactly once (52 characters): one word of a single character, one of
    twelve, the other eight of 1 to 8 characters, in random order."""
    chars = sorted(CODES)
    rng.shuffle(chars)
    while True:
        rest = [rng.randint(1, 8) for _ in range(N_MESSAGES - 3)]
        last = len(chars) - 13 - sum(rest)
        if 1 <= last <= 8:
            break
    sizes = [1, 12] + rest + [last]
    rng.shuffle(sizes)
    out, k = [], 0
    for n in sizes:
        out.append("".join(chars[k:k + n]))
        k += n
    return out


def payload_bits(msg):
    """6 bits per character: each is one of the 52 characters of ITU-R
    M.1677-1 1.1 (ceil(log2 52) = 6)."""
    return 6 * len(msg)


def expected(msgs):
    """The decoder shows one word per word space: the starting signal, each
    message, the end-of-work signal."""
    words = ["START"]
    for m in msgs:
        words.append("".join(_SHOWN.get(c, c.lower()) for c in m))
    words.append("EOW")
    return words


def _corner(corner):
    speed, weight = corner.split("-")
    return (WPM_MAX if speed == "fast" else WPM_MIN,
            WEIGHT if weight == "heavy" else -WEIGHT,
            -JITTER if speed == "fast" else JITTER,
            0.0 if speed == "fast" else LEAD_UNITS)


def _elements(msgs):
    """(level, units) for the whole transmission, nominal ITU timing (section 2):
    dot 1, dash 3, 1 between elements, 3 between letters, 7 between words."""
    words = [[START]] + [[CODES[c] for c in m] for m in msgs] + [[END_OF_WORK]]
    els = []
    for wi, word in enumerate(words):
        if wi:
            els.append((0, 7))
        for li, code in enumerate(word):
            if li:
                els.append((0, 3))
            for ei, sym in enumerate(code):
                if ei:
                    els.append((0, 1))
                els.append((1, 1 if sym == "." else 3))
    els.append((0, 7))      # the transmission ends with a word space of silence
    return els


def stimulus(msgs, rng, corner=None):
    """The keyed line for one transmission: starting signal, the messages as
    words, end of work. Speed is one value per transmission (a keyer set to
    about 20 WPM); weighting shifts every mark longer (and every space
    shorter) by the same amount; each element then gets its own jitter."""
    if corner is None:
        wpm = rng.uniform(WPM_MIN, WPM_MAX)
        w = rng.uniform(-WEIGHT, WEIGHT)
        lead = rng.uniform(0, LEAD_UNITS)
    else:
        wpm, w, j, lead = _corner(corner)
    unit = 1.2 / wpm * SAMPLERATE          # clocks per unit
    hi = 1 << CHANNELS["data"]
    out = [0] * (1000 + round(lead * unit))
    t = float(len(out))
    for level, n in _elements(msgs):
        d = n + w if level else n - w
        jj = rng.uniform(-JITTER, JITTER) if corner is None else j
        t += d * (1 + jj) * unit
        out.extend([hi if level else 0] * (round(t) - len(out)))
    return out
