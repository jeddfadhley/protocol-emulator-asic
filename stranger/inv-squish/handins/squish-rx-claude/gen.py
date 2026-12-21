"""SQUISH sender, written from TASK.md, for testing the hand-in.

    python3 gen.py OUTDIR SEED [--corner fast|slow|nominal|random] [--n K]
writes OUTDIR/sig_SEED.txt and OUTDIR/msgs_SEED.json for run_receive.py.
Also has a reference decoder (TASK.md "Receiver (normative)") used to
check the generated signal.
"""
import json
import os
import random
import sys


def lengths(msg):
    out = [12]
    p = 12
    for b in msg:
        for i in range(7, -1, -1):
            p = p + 1 if b >> i & 1 else p - 1
            out.append(p)
            if p in (8, 16):
                p = 12
                out.append(12)
    return out


def decode(samples):
    flips = [i for i in range(1, len(samples)) if samples[i] != samples[i - 1]]
    msgs, cur = [], None
    groups = []
    for k, f in enumerate(flips):
        if k == 0 or f - flips[k - 1] >= 250:
            groups.append([f])
        else:
            if f - flips[k - 1] > 81:
                raise ValueError("spacing 82..249")
            groups[-1].append(f)
    if flips and len(samples) - flips[-1] < 250:
        raise ValueError("cut off")
    for g in groups:
        if len(g) < 2:
            raise ValueError("lone flip")
        ns = []
        for a, b in zip(g, g[1:]):
            d = b - a
            n = (d + 2) // 5
            if not (8 <= n <= 16 and abs(d - 5 * n) <= 1):
                raise ValueError(f"timing {d}")
            ns.append(n)
        if ns[0] != 12:
            raise ValueError("ref")
        bits, p = [], 12
        for n in ns[1:]:
            if p in (8, 16):
                if n != 12:
                    raise ValueError("snap")
            elif n == p + 1:
                bits.append(1)
            elif n == p - 1:
                bits.append(0)
            else:
                raise ValueError("step")
            p = n
        if p in (8, 16):
            raise ValueError("ends on wall")
        if len(bits) % 8 or not 8 <= len(bits) <= 128:
            raise ValueError("bits")
        msgs.append([int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)])
    return msgs


def stimulus(msgs, rng, corner="random", lead=None, gap=None, tail=None):
    level = rng.randint(0, 1)
    s = []
    t = lead if lead is not None else rng.randint(1, 400)
    s += [level] * t
    for m in msgs:
        for n in lengths(m):
            e = {"fast": -1, "slow": 1, "nominal": 0}.get(corner)
            if e is None:
                e = rng.choice((-1, 0, 1))
            level ^= 1
            s += [level] * (5 * n + e)
        level ^= 1
        g = gap if gap is not None else rng.choice((250, 251, rng.randint(250, 3000)))
        s += [level] * g
    if tail:
        s += [level] * tail
    return s


def random_msgs(rng, k):
    out = []
    for _ in range(k):
        n = rng.randint(1, 16)
        kind = rng.random()
        if kind < 0.15:
            m = [rng.choice((0, 255)) for _ in range(n)]
        elif kind < 0.3:
            m = [rng.choice((0x0F, 0xF0, 0xAA, 0x55, 0xFF, 0x00)) for _ in range(n)]
        else:
            m = [rng.randrange(256) for _ in range(n)]
        out.append(m)
    return out


def write(outdir, tag, msgs, samples):
    with open(os.path.join(outdir, f"sig_{tag}.txt"), "w") as f:
        last = None
        for i, v in enumerate(samples):
            if v != last:
                f.write(f"{i} {v << 16:x}\n")
                last = v
        f.write(f"{len(samples)} {samples[-1] << 16:x}\n")
    with open(os.path.join(outdir, f"msgs_{tag}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def main():
    outdir, seed = sys.argv[1], int(sys.argv[2])
    corner = sys.argv[sys.argv.index("--corner") + 1] if "--corner" in sys.argv else "random"
    rng = random.Random(seed)
    k = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else rng.randint(8, 16)
    msgs = random_msgs(rng, k)
    if seed == 0:
        msgs = [[240], [180], [176, 0, 255], [0] * 16, [255] * 16, [0xAA] * 16, [7]] + msgs[:5]
    samples = stimulus(msgs, rng, corner)
    assert decode(samples) == msgs, "generator disagrees with its own decoder"
    write(outdir, f"{seed}{'' if corner == 'random' else '_' + corner}", msgs, samples)


if __name__ == "__main__":
    main()
