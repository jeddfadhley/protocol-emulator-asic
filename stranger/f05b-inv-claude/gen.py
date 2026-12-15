"""Test signal generator and reference decoder for RAILFLIP-T2 (f05b), from TASK.md.

    python3 gen.py OUTDIR SEED [--n N] [--corner fast|slow|nom] [--gap G] [--jit J]
                   [--bad crc|closing|short|long]

Writes OUTDIR/signal.txt and OUTDIR/msgs.json for stranger/kit/run_receive.py,
and checks the signal with decode() (an independent implementation of the
spec's receiver procedure).
"""
import argparse
import json
import os
import random

T = 50


def crc8(bits):
    r = 0xFF
    for j, b in enumerate(bits):
        p = 0x07 if j % 2 == 0 else 0x31
        f = (r >> 7) ^ b
        r = (r << 1) & 0xFF
        if f:
            r ^= p
    return r


def bits_of(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def frame_bits(msg):
    k = len(msg["words"])
    b = bits_of(msg["ch"], 3) + bits_of(k, 3)
    for w in msg["words"]:
        b += bits_of(w, 16)
    b += bits_of(crc8(b), 8)
    zeros = b.count(0)
    b += [1, 1] if zeros % 2 == 0 else [0, 1]
    return b


def payload_bits(msg):
    return 6 + 16 * len(msg["words"])


def decode(samples):
    """The spec's receiver procedure. Returns the messages or raises ValueError."""
    if samples[0] & 3:
        raise ValueError("sample 0 not low")
    edges = []
    for i in range(1, len(samples)):
        d = samples[i] ^ samples[i - 1]
        if d == 3:
            raise ValueError(f"both wires at {i}")
        if d:
            edges.append((i, 1 if d == 2 else 0))
    if not edges:
        return []
    if edges[0][0] < 500:
        raise ValueError("first edge before 500")
    frames, cur = [], [edges[0]]
    for (t1, _), e2 in zip(edges, edges[1:]):
        dt = e2[0] - t1
        if 40 <= dt <= 60:
            cur.append(e2)
        elif dt >= 500:
            frames.append(cur)
            cur = [e2]
        else:
            raise ValueError(f"interval {dt} at {e2[0]}")
    frames.append(cur)
    if len(samples) - frames[-1][-1][0] < 500:
        raise ValueError("cut off")
    out = []
    for fr in frames:
        if samples[fr[0][0] - 1] & 3 or samples[fr[-1][0]] & 3:
            raise ValueError("wire high around frame")
        b = [x for _, x in fr]
        if len(b) < 6:
            raise ValueError("short")
        k = b[3] * 4 + b[4] * 2 + b[5]
        if len(b) != 16 * k + 16:
            raise ValueError("length")
        n = 6 + 16 * k
        if crc8(b[:n]) != int("".join(map(str, b[n:n + 8])), 2):
            raise ValueError("crc")
        z = b[:n + 8].count(0)
        if b[n + 8:] != ([1, 1] if z % 2 == 0 else [0, 1]):
            raise ValueError("closing")
        ch = b[0] * 4 + b[1] * 2 + b[2]
        words = [int("".join(map(str, b[6 + 16 * i:22 + 16 * i])), 2) for i in range(k)]
        out.append({"ch": ch, "words": words})
    return out


def random_msg(rng):
    k = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 7, rng.randrange(8)])
    pick = lambda: rng.choice([0, 0xFFFF, 0x5555, 0xAAAA, 1, 0x8000, rng.randrange(65536)])
    return {"ch": rng.randrange(8), "words": [pick() for _ in range(k)]}


def stimulus(msgs, rng, corner=None, gap=None, jit=2, bad=None):
    rate = {"fast": 0.97, "slow": 1.03, "nom": 1.0}.get(corner) or rng.uniform(0.97, 1.03)
    t = rng.uniform(500, 3000)          # nominal time of the first edge (scaled below)
    edges = []                          # (time, wire)
    for mi, m in enumerate(msgs):
        b = frame_bits(m)
        if bad == "crc" and mi == len(msgs) // 2:
            b[6 + 16 * len(m["words"]) + 3] ^= 1
            b[-2] ^= 1                  # keep the closing parity rule; CRC now wrong
        if bad == "closing" and mi == len(msgs) // 2:
            b[-2] ^= 1
        if bad == "short" and mi == len(msgs) // 2:
            b = b[:-2]
        if bad == "long" and mi == len(msgs) // 2:
            b = b + [0, 0]
        for i, x in enumerate(b):
            edges.append([t + i * T, x])
        g = gap if gap is not None else rng.choice([1000, 1000, 1001, 1100, 1500, 3000, rng.uniform(1000, 5000)])
        t += (len(b) - 1) * T + g
    out = []
    for i, (tn, x) in enumerate(edges):
        out.append([int(round(tn * rate + rng.uniform(-jit, jit))), x])
    end = out[-1][0] + rng.randint(500, 1500)
    samples = [0] * end
    lvl = 0
    t_prev = 0
    for tt, x in out:
        for s in range(t_prev, tt):
            samples[s] = lvl
        lvl ^= 1 << x
        t_prev = tt
    for s in range(t_prev, end):
        samples[s] = lvl
    return samples


def exact(msgs, ivl=50, gap=1000, poke=None, lead=600, tail=500):
    """Edges at exact sample times: every bit interval `ivl`, every frame gap
    `gap` (last edge to next first edge). poke = (edge index, interval) sets
    one interval (from the edge before) to another value."""
    times, t = [], lead
    for m in msgs:
        for i, x in enumerate(frame_bits(m)):
            times.append([t, x])
            t += ivl
        t += gap - ivl
    if poke:
        i, d = poke
        delta = times[i - 1][0] + d - times[i][0]
        for e in times[i:]:
            e[0] += delta
    end = times[-1][0] + tail
    samples, lvl, prev = [0] * end, 0, 0
    for tt, x in times:
        samples[prev:tt] = [lvl] * (tt - prev)
        lvl ^= 1 << x
        prev = tt
    samples[prev:end] = [lvl] * (end - prev)
    return samples


def write(outdir, samples, msgs):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "signal.txt"), "w") as f:
        last = None
        for i, v in enumerate(samples):
            if v != last:
                f.write(f"{i} {v << 16:x}\n")
                last = v
        f.write(f"{len(samples)} 0\n")
    with open(os.path.join(outdir, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": payload_bits(m)} for m in msgs], f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("seed", type=int)
    ap.add_argument("--n", type=int)
    ap.add_argument("--corner")
    ap.add_argument("--gap", type=float)
    ap.add_argument("--jit", type=float, default=2)
    ap.add_argument("--bad")
    a = ap.parse_args()
    assert crc8([1, 0, 1, 0, 0, 0]) == 0x14
    assert crc8([1, 0, 1, 0, 0, 1] + bits_of(1, 16)) == 0xEB
    assert frame_bits({"ch": 5, "words": []}) == [1, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 1, 1]
    rng = random.Random(a.seed)
    n = a.n or rng.randint(8, 16)
    msgs = [random_msg(rng) for _ in range(n)]
    samples = stimulus(msgs, rng, a.corner, a.gap, a.jit, a.bad)
    try:
        dec = decode(samples)
        verdict = "valid" if dec == msgs else "MISMATCH"
    except ValueError as e:
        verdict = f"invalid ({e})"
    print(f"seed {a.seed}: {n} messages, {len(samples)} samples, reference decoder: {verdict}")
    write(a.outdir, samples, msgs)


if __name__ == "__main__":
    main()
