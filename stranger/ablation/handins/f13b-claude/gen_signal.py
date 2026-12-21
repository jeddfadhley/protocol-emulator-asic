"""WEAVE-8 sender for tests, written from TASK.md.
    python3 gen_signal.py OUT_PREFIX SEED [key=value ...]
keys: rate (0.97..1.03 or 'r' = random), jit (max |jitter| in samples),
      flips (chance that a codeword has one flipped bit), gap (nominal;
      0 = random), count, sizes (comma list; default random), dat (offset of
      DAT changes from the previous CLK edge, nominal 25)."""
import json
import random
import sys


def code(n):
    a, b, c, d = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
    return [a, b, c, d, a ^ b ^ c, a ^ b ^ d, a ^ c ^ d, b ^ c ^ d]


def frame_bits(msg, rng, flips):
    def cw(n):
        w = code(n)
        if rng.random() < flips:
            w[rng.randrange(8)] ^= 1
        return w
    ws = [cw(x) for b in msg for x in (b >> 4, b & 15)]
    return cw(len(msg) - 1) + [w[j] for j in range(8) for w in ws]


def signal(msgs, rng, rate=1.0, jit=2, flips=0.0, gap=0, dat=25):
    """[(index, wire, level)] in time order, and the length."""
    clk, d, lvl, t, ev, last = 0, 0, 0, 400.0, [], -99

    def put(at, wire, v):
        ev.append((round(at * rate) + rng.randint(-jit, jit), wire, v))
    for m in msgs:
        for b in frame_bits(m, rng, flips):
            if b != lvl:
                put(t - 50 + dat, 1, b)
                lvl = b
            clk ^= 1
            put(t, 0, clk)
            t += 50
        if lvl:
            put(t - 50 + dat, 1, 0)
            lvl = 0
        t += (gap or rng.choice([300, 300, 500, rng.randint(300, 3000)])) - 50
    ev.sort()
    return ev, round(t * rate) + 400


def write(prefix, msgs, ev, length):
    v, lines, i = 0, ["0 0"], 0
    while i < len(ev):
        at = ev[i][0]
        while i < len(ev) and ev[i][0] == at:
            v = v & ~(1 << 16 + ev[i][1]) | ev[i][2] << 16 + ev[i][1]
            i += 1
        lines.append(f"{at} {v:x}")
    lines.append(f"{length} {v:x}")
    with open(prefix + ".txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(prefix + ".json", "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)


def main(prefix, seed, **kw):
    rng = random.Random(int(seed))
    sizes = kw.pop("sizes", None)
    n = int(kw.pop("count", 0)) or rng.randint(8, 16)
    sizes = [int(x) for x in sizes.split(",")] if sizes else [rng.randint(1, 16) for _ in range(n)]
    msgs = [[rng.randrange(256) for _ in range(s)] for s in sizes]
    r = kw.pop("rate", "r")
    rate = rng.uniform(.97, 1.03) if r == "r" else float(r)
    write(prefix, msgs, *signal(msgs, rng, rate, int(kw.pop("jit", 2)), float(kw.pop("flips", 0)),
                                int(kw.pop("gap", 0)), int(kw.pop("dat", 25))))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], **dict(a.split("=") for a in sys.argv[3:]))
