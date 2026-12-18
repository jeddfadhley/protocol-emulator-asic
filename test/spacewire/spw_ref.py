"""Reference SpaceWire character and Data-Strobe codec (host side), written
from ECSS-E-ST-50-12C (31 July 2008):

- 6.3.1 Data-strobe: "The Data signal shall follow the data bit stream ...
  The Strobe signal shall change state whenever the Data does not change from
  one bit to the next."
- 7.2 Data characters: parity bit, data-control flag = 0, eight data bits,
  least significant bit first.
- 7.3 Control characters: parity bit, flag = 1, a two-bit control code.
  NULL = ESC followed by FCT; Time-Code = ESC followed by a data character.
  The codes, in sending order after P and the flag (Figure 7-2):
  FCT 0 0, EOP 0 1, EEP 1 0, ESC 1 1.
- 7.4 Parity: covers the previous character's data (8) or control (2) bits,
  the current parity bit and the current flag; odd parity.
- 7.5 After reset D = S = 0, and the first bit sent is a parity bit of 0, so
  the first transition is on Strobe.

No chip code here: this is what the host does, and what the tests compare
the chip with.
"""

CTRL = {"FCT": (0, 0), "EOP": (0, 1), "EEP": (1, 0), "ESC": (1, 1)}
CTRL_BY_BITS = {v: k for k, v in CTRL.items()}


def expand(chars):
    """Characters with NULL and ('TIME', t) expanded into ESC + FCT and
    ESC + data. Items: ('D', byte), 'FCT', 'EOP', 'EEP', 'ESC', 'NULL',
    ('TIME', t)."""
    out = []
    for c in chars:
        if c == "NULL":
            out += ["ESC", "FCT"]
        elif isinstance(c, tuple) and c[0] == "TIME":
            out += ["ESC", ("D", c[1] & 0xFF)]
        else:
            out.append(c)
    return out


def char_bits(chars):
    """Bits in sending order for a list of characters, from link start
    (the first parity bit covers only itself and its flag: P = 0 for a
    control character, clause 7.5)."""
    bits = []
    prev = []                       # data or control bits of the previous character
    for c in expand(chars):
        if isinstance(c, tuple):
            flag, body = 0, [(c[1] >> i) & 1 for i in range(8)]
        else:
            flag, body = 1, list(CTRL[c])
        p = (1 + sum(prev) + flag) & 1          # makes prev + P + flag odd
        bits += [p, flag] + body
        prev = body
    return bits


def ds_encode(bits, d=0, s=0):
    """(D, S) per bit, starting from levels (d, s) (0, 0 after reset)."""
    out = []
    for b in bits:
        if b == d:
            s ^= 1
        d = b
        out.append((d, s))
    return out


def ds_decode(levels, d=0, s=0):
    """Bits from a sequence of (D, S) wire states sampled at every change
    (repeats removed). Returns (bits, errors): an error is a step where both
    wires changed at once."""
    bits, errors = [], []
    for i, (nd, ns) in enumerate(levels):
        if (nd, ns) == (d, s):
            continue
        if nd != d and ns != s:
            errors.append(i)
        bits.append(nd)
        d, s = nd, ns
    return bits, errors


def decode_chars(bits):
    """Characters from a bit stream starting at a character boundary.
    Returns (chars, parity_errors, leftover_bits). NULL and Time-Codes are
    folded back (ESC + FCT -> 'NULL', ESC + data -> ('TIME', t))."""
    raw, perr = [], []
    i, prev = 0, []
    while True:
        if i + 2 > len(bits):
            break
        p, flag = bits[i], bits[i + 1]
        n = 2 if flag else 8
        if i + 2 + n > len(bits):
            break
        body = bits[i + 2:i + 2 + n]
        if (sum(prev) + p + flag) & 1 != 1:
            perr.append(len(raw))
        raw.append(CTRL_BY_BITS[tuple(body)] if flag
                   else ("D", sum(b << k for k, b in enumerate(body))))
        prev = body
        i += 2 + n
    out, k = [], 0
    while k < len(raw):
        c = raw[k]
        if c == "ESC" and k + 1 < len(raw) and raw[k + 1] == "FCT":
            out.append("NULL")
            k += 2
        elif c == "ESC" and k + 1 < len(raw) and isinstance(raw[k + 1], tuple):
            out.append(("TIME", raw[k + 1][1]))
            k += 2
        else:
            out.append(c)
            k += 1
    return out, perr, len(bits) - i


def pack_tx(levels):
    """TX FIFO words for spw_tx: 8 level pairs a word, pair k in bits 2k (D)
    and 2k+1 (S). The last word is filled with the last levels (no
    transition, so no extra bit)."""
    last = levels[-1] if levels else (0, 0)
    lv = list(levels) + [last] * (-len(levels) % 8)
    words = []
    for w in range(0, len(lv), 8):
        v = 0
        for k, (d, s) in enumerate(lv[w:w + 8]):
            v |= d << (2 * k) | s << (2 * k + 1)
        words.append(v)
    return words


def unpack_rx(words):
    """Bits from spw_rx words (16 a word, first bit in bit 0)."""
    return [(w >> i) & 1 for w in words for i in range(16)]


def selftest():
    """Checks the codec against the clauses on hand-worked cases."""
    # 7.5 / Figure 7-4: link start sends NULLs; the first bit is P = 0 and
    # the first transition is on Strobe.
    b = char_bits(["NULL"])
    assert b[:4] == [0, 1, 1, 1], b          # ESC: P=0, flag 1, 1 1
    assert b[4:] == [0, 1, 0, 0], b          # FCT: P=0 (prev 1 1 even + 1), 1, 0 0
    lv = ds_encode(b)
    assert lv[0] == (0, 1)                   # first change on S
    # one wire changes per bit, both directions
    bits, err = ds_decode(lv)
    assert bits == b and not err
    # data character parity: prev FCT bits 00, flag 0 -> P = 1
    b2 = char_bits(["NULL", ("D", 0x01)])
    assert b2[8:10] == [1, 0] and b2[10:] == [1, 0, 0, 0, 0, 0, 0, 0]
    c, pe, left = decode_chars(b2)
    assert c == ["NULL", ("D", 1)] and not pe and left == 0
    # a flipped bit is a parity error in the next character
    bad = list(b2) + char_bits(["NULL", ("D", 1), "EOP"])[18:]
    bad[12] ^= 1
    assert decode_chars(bad)[1]
    # pack/unpack
    assert pack_tx([(1, 0)]) == [0x5555]     # padded with (1, 0): D at even bits
    return True


if __name__ == "__main__":
    print("spw_ref selftest", selftest())
