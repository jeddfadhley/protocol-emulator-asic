"""Second decoder of the organiser's example (a copy: the example tests plumbing only). for the invented-protocols harness (NOT invented, NOT
in the round): 8N1 serial at 115,200 baud on one wire, one byte per message.
It exists only to test the kit, the judge and the RTL rerun."""
NAME = "example 8N1"
WIRES = ["TX"]
IDLE = [1]
RATE_TOL = 0.02
CORNERS = ["nominal", "fast", "slow"]
T = 50e6 / 115200


def messages(rng):
    return [rng.randrange(256) for _ in range(rng.randrange(8, 17))]


def payload_bits(msg):
    return 8


def _wave(msgs, rate, jit, gaps, rng):
    t = 1000.0
    edges = []          # (time, level)
    for m, g in zip(msgs, gaps):
        bits = [0] + [(m >> k) & 1 for k in range(8)] + [1]
        for k, b in enumerate(bits):
            edges.append((t + k * T * rate + (rng.uniform(-jit, jit) if k else 0), b))
        t += 10 * T * rate + g * T * rate
    end = int(t + 2000)
    out = [1] * end
    level, pos = 1, 0
    for tt, b in edges:
        i = int(round(tt))
        for j in range(pos, i):
            out[j] = level
        level, pos = b, i
    for j in range(pos, end):
        out[j] = level
    out[-1000:] = [1] * 1000
    return out


def encode(msgs, rng, corner=None):
    if corner == "nominal":
        return _wave(msgs, 1.0, 0, [1] * len(msgs), rng)
    if corner in ("fast", "slow"):
        f = 1 - RATE_TOL if corner == "fast" else 1 + RATE_TOL
        return _wave(msgs, f, 0, [0 if corner == "fast" else 3] * len(msgs), rng)
    rate = 1 + rng.uniform(-RATE_TOL, RATE_TOL)
    return _wave(msgs, rate, 2, [rng.randrange(4) for _ in msgs], rng)


def _flip(msgs, rng):
    return encode([m ^ 0x10 for m in msgs], rng, "nominal")


def _msb(msgs, rng):
    return encode([int(f"{m:08b}"[::-1], 2) for m in msgs], rng, "nominal")


def _slow(msgs, rng):
    return _wave(msgs, 1.1, 0, [1] * len(msgs), rng)


BROKEN = {"flip": _flip, "msb_first": _msb, "rate_10pct": _slow}


def decode(samples):
    out, problems = [], []
    n = len(samples)
    i = 0
    while i < n:
        if samples[i] & 1:
            i += 1
            continue
        s = i                                   # start bit's falling edge
        if s + int(9.5 * T) >= n:
            problems.append(f"frame cut off at {s}")
            break
        bits = [samples[int(s + (k + 0.5) * T)] & 1 for k in range(10)]
        if bits[0] != 0 or bits[9] != 1:
            problems.append(f"framing error at {s}")
        # every edge inside the frame on the nominal grid within 8 % of a bit
        for j in range(s + 1, int(s + 9.5 * T)):
            if samples[j] != samples[j - 1]:
                p = (j - s) / T
                if abs(p - round(p)) > 0.25:
                    problems.append(f"edge off the bit grid at {j}")
                    break
        out.append(sum(b << k for k, b in enumerate(bits[1:9])))
        i = int(s + 9.5 * T)
        while i < n and not samples[i] & 1:
            i += 1
    return out, problems
