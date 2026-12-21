"""squish: SQUISH. The reference (written by the organiser from the owner's
spec, SPEC.md): messages, encoder, broken encoders, strict decoder.

Samples: a list of ints, one per 20 ns (50 MHz); bit 0 is DATA.
Standard library only.
"""
import random   # noqa: F401  (encode gets an rng; do not use the global one)

NAME = "SQUISH"
WIRES = ["DATA"]
IDLE = [0]                         # the encoder starts low; the spec lets the wire rest at either level
RATE_TOL = 0.0125                  # 20 ns on the longest symbol (1.6 us); the spec's tolerance is per symbol
CORNERS = ["nominal", "short", "long", "alternate"]

U = 5                              # samples per unit
GAP = 250                          # idle: 5 us
REF, LO, HI = 12, 8, 16
NMSG = 12


def messages(rng):
    """12 messages of 1-16 bytes. Extremes in every set: a 1-byte and a
    16-byte message, one all 0xFF (most snaps), one all 0x00."""
    out = [[rng.randrange(256)], [rng.randrange(256) for _ in range(16)],
           [255] * rng.randint(1, 16), [0] * rng.randint(1, 16)]
    while len(out) < NMSG:
        out.append([rng.randrange(256) for _ in range(rng.randint(1, 16))])
    rng.shuffle(out)
    return out


def payload_bits(msg):
    return 8 * len(msg)


def lengths(msg, msb_first=True, snap=True, final_snap=True):
    """The symbol lengths (units) of one message."""
    bits = []
    for b in msg:
        order = range(7, -1, -1) if msb_first else range(8)
        bits += [(b >> k) & 1 for k in order]
    out = [REF]
    for i, bit in enumerate(bits):
        p = out[-1]
        out.append(p + 1 if bit else p - 1)
        if snap and out[-1] in (LO, HI) and (final_snap or i < len(bits) - 1):
            out.append(REF)
    return out


def _jit(rng, corner, i):
    if corner == "nominal":
        return 0
    if corner == "short":
        return -1
    if corner == "long":
        return 1
    if corner == "alternate":
        return -1 if i % 2 else 1
    return rng.choice((-1, 0, 1))


def _gap(rng, corner):
    if corner == "nominal":
        return 2 * GAP                            # 10 us
    if corner in ("short", "alternate"):
        return GAP
    if corner == "long":
        return 4 * GAP
    return rng.randint(GAP, 4 * GAP)


def _render(symbol_lists, rng, corner=None, unit=U, gap=None, jit=True, close=True, extra=0):
    """symbol_lists: per message a list of lengths in units. Each symbol
    lasts n * unit + extra samples, plus its jitter (-1, 0 or +1)."""
    t, flips, i = 1000, [], 0
    for k, syms in enumerate(symbol_lists):
        if k:
            t += gap if gap is not None else _gap(rng, corner)
        flips.append(t)                           # opening flip
        for j, n in enumerate(syms):
            t += n * unit + extra + (_jit(rng, corner, i) if jit else 0)
            i += 1
            if close or j < len(syms) - 1:
                flips.append(t)                   # closing flip of this symbol
    length = t + 1000
    s, lvl, fi = [], 0, 0
    fs = set(flips)
    for x in range(length):
        if x in fs:
            lvl ^= 1
        s.append(lvl)
    return s


def encode(msgs, rng, corner=None):
    return _render([lengths(m) for m in msgs], rng, corner)


def _b_lsb_first(msgs, rng):
    return _render([lengths(m, msb_first=False) for m in msgs], rng)


def _b_no_final_snap(msgs, rng):
    # a sender that leaves out the snap after a wall that ends the message;
    # make sure at least one message ends on a wall
    msgs = [list(m) for m in msgs]
    msgs[0] = msgs[0][:-1] + [255]
    return _render([lengths(m, final_snap=False) for m in msgs], rng)


def _b_unit_120ns(msgs, rng):
    return _render([lengths(m) for m in msgs], rng, unit=6, jit=False)


def _b_two_clocks_long(msgs, rng):
    return _render([lengths(m) for m in msgs], rng, jit=False, extra=2)


def _b_inverted_bits(msgs, rng):
    return _render([lengths([b ^ 0xFF for b in m]) for m in msgs], rng)


def _b_gap_4us(msgs, rng):
    return _render([lengths(m) for m in msgs], rng, gap=200)


def _b_no_reference(msgs, rng):
    return _render([lengths(m)[1:] for m in msgs], rng)


def _b_no_closing_flip(msgs, rng):
    return _render([lengths(m) for m in msgs], rng, close=False)


BROKEN = {"lsb_first": _b_lsb_first, "no_final_snap": _b_no_final_snap,
          "unit_120ns": _b_unit_120ns, "two_clocks_long": _b_two_clocks_long,
          "inverted_bits": _b_inverted_bits, "gap_4us": _b_gap_4us,
          "no_reference": _b_no_reference, "no_closing_flip": _b_no_closing_flip}


def decode(samples):
    """Strict receiver (SPEC.md, "Receiver (normative)")."""
    msgs, problems = [], []
    try:
        flips = [i for i in range(1, len(samples)) if (samples[i] ^ samples[i - 1]) & 1]
    except Exception as e:                       # noqa: BLE001
        return [], [f"not a signal: {e!r}"]
    if any((x & ~1) for x in set(samples)):
        problems.append("bits set outside wire 0")
    if not flips:
        return [], problems
    groups, cur = [], [flips[0]]
    for a, b in zip(flips, flips[1:]):
        d = b - a
        if d >= GAP:
            groups.append(cur)
            cur = [b]
        else:
            cur.append(b)
    groups.append(cur)
    if len(samples) - 1 - flips[-1] < GAP - 1:
        problems.append(f"message cut off: {len(samples) - 1 - flips[-1]} samples after the last flip")
    for g in groups:
        t0 = g[0]
        syms = []
        bad = None
        for a, b in zip(g, g[1:]):
            d = b - a
            n = int(d / U + 0.5)
            if not (LO <= n <= HI and abs(d - U * n) <= 1):
                bad = f"t={a}: spacing {d} samples is not a symbol"
                break
            syms.append(n)
        if bad:
            problems.append(bad)
            continue
        if not syms:
            problems.append(f"t={t0}: a lone flip (no symbol)")
            continue
        if syms[0] != REF:
            problems.append(f"t={t0}: reference symbol {syms[0]}, not 12")
            continue
        bits = []
        for p, n in zip(syms, syms[1:]):
            if p in (LO, HI):
                if n != REF:
                    bad = f"t={t0}: {n} after wall {p}, not a snap"
                    break
            elif n == p + 1:
                bits.append(1)
            elif n == p - 1:
                bits.append(0)
            else:
                bad = f"t={t0}: {n} after {p}"
                break
        if bad:
            problems.append(bad)
            continue
        if syms[-1] in (LO, HI):
            problems.append(f"t={t0}: message ends on a wall ({syms[-1]}) without a snap")
            continue
        if len(bits) % 8 or not 8 <= len(bits) <= 128:
            problems.append(f"t={t0}: {len(bits)} bits")
            continue
        msgs.append([int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8)])
    return msgs, problems
