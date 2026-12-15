"""WEAVE-8 sender, written from TASK.md, for testing the receiver.

    python3 stranger/f13b/gen_signal.py OUTDIR [--seed S] [--rate F] [--jitter J]
        [--n K] [--flips] [--dat-anywhere] [--gap-min G] [--spacing LO HI]

Writes OUTDIR/SIGNAL.txt and OUTDIR/MSGS.json for stranger/kit/run_receive.py,
and checks the signal with an independent decoder of TASK.md's "Receiver
procedure" before writing it.
"""
import argparse
import json
import os
import random


def codeword(n):
    n3, n2, n1, n0 = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
    p3, p2, p1, p0 = n3 ^ n2 ^ n1, n3 ^ n2 ^ n0, n3 ^ n1 ^ n0, n2 ^ n1 ^ n0
    return [n3, n2, n1, n0, p3, p2, p1, p0]


def frame_bits(msg, flips=None):
    """Bits of one frame. flips: rng to flip at most one bit per codeword."""
    N = len(msg)
    hdr = codeword(N - 1)
    W = []
    for b in msg:
        W += [codeword(b >> 4), codeword(b & 15)]
    if flips:
        for cw in [hdr] + W:
            if flips.random() < 0.6:
                cw[flips.randrange(8)] ^= 1
    data = [W[q % (2 * N)][q // (2 * N)] for q in range(16 * N)]
    return hdr + data


def decode_cw(bits):
    n3, n2, n1, n0, p3, p2, p1, p0 = bits
    s = ((n3 ^ n2 ^ n1 ^ p3) << 3 | (n3 ^ n2 ^ n0 ^ p2) << 2
         | (n3 ^ n1 ^ n0 ^ p1) << 1 | (n2 ^ n1 ^ n0 ^ p0))
    n = n3 << 3 | n2 << 2 | n1 << 1 | n0
    if s in (0, 1, 2, 4, 8):
        return n
    flip = {0b1110: 8, 0b1101: 4, 0b1011: 2, 0b0111: 1}
    if s in flip:
        return n ^ flip[s]
    raise ValueError(f"uncorrectable syndrome {s:04b}")


def reference_decode(samples):
    """TASK.md's receiver procedure on a list of (clk, dat) per sample."""
    L = len(samples)
    if samples[0] != (0, 0) or samples[-1] != (0, 0):
        raise ValueError("not idle at start/end")
    clk = [s[0] for s in samples]
    dat = [s[1] for s in samples]
    cedges = [i for i in range(1, L) if clk[i] != clk[i - 1]]
    dedges = [i for i in range(1, L) if dat[i] != dat[i - 1]]
    if not cedges:
        return []
    if L - cedges[-1] < 150:
        raise ValueError("cut off")
    import bisect
    for u in dedges:
        k = bisect.bisect_left(cedges, u - 10)
        if k < len(cedges) and cedges[k] <= u + 10:
            raise ValueError(f"setup/hold at {u}")
    frames, cur = [], [cedges[0]]
    for a, b in zip(cedges, cedges[1:]):
        d = b - a
        if 38 <= d <= 62:
            cur.append(b)
        elif d >= 150:
            frames.append(cur)
            cur = [b]
        else:
            raise ValueError(f"bad spacing {d} at {b}")
    frames.append(cur)
    msgs = []
    for f in frames:
        bits = [dat[i] for i in f]
        if len(bits) < 8:
            raise ValueError("short frame")
        N = decode_cw(bits[:8]) + 1
        if len(bits) != 8 + 16 * N:
            raise ValueError("bad length")
        data = bits[8:]
        W = [[data[(j * 2 * N) + m] for j in range(8)] for m in range(2 * N)]
        nib = [decode_cw(w) for w in W]
        msgs.append([16 * nib[2 * i] + nib[2 * i + 1] for i in range(N)])
    return msgs


def build(msgs, rng, rate=None, jitter=2, flips=False, dat_anywhere=False,
          gap_min=300, spacing=None, lead=None, tail=None):
    """Samples (clk, dat) carrying msgs. rate: the sender's scale factor
    (0.97..1.03; random if None). Every CLK edge moves by up to +-jitter.
    spacing=(lo, hi): draw each CLK spacing uniformly instead (stress)."""
    f = rate if rate is not None else rng.uniform(0.97, 1.03)
    events = []          # (index, wire, level)
    t = lead if lead is not None else rng.randrange(120, 400)
    frng = random.Random(rng.random()) if flips else None
    for mi, msg in enumerate(msgs):
        bits = frame_bits(msg, frng)
        E = len(bits)
        nominal = []
        x = float(t)
        for k in range(E):
            nominal.append(x)
            x += rng.uniform(*spacing) if spacing else 50 * f
        edges = [round(v + rng.uniform(-jitter, jitter)) for v in nominal]
        for k in range(1, E):    # keep the receiver's limits exact
            edges[k] = max(edges[k], edges[k - 1] + 38)
        for k, e in enumerate(edges):
            events.append((e, 0, (k + 1) & 1))
        # DAT: set bit k between edge k-1 and edge k
        level = 0
        for k in range(E):
            if bits[k] != level:
                if k == 0:
                    lo, hi = edges[0] - 25 * f - 2, edges[0] - 25 * f + 2
                    if dat_anywhere:
                        lo, hi = edges[0] - 100, edges[0] - 11
                else:
                    mid = (edges[k - 1] + edges[k]) / 2
                    lo, hi = mid - 2, mid + 2
                    if dat_anywhere:
                        lo, hi = edges[k - 1] + 11, edges[k] - 11
                u = round(rng.uniform(lo, hi))
                u = min(max(u, (edges[k - 1] + 11) if k else -10**9), edges[k] - 11)
                events.append((u, 1, bits[k]))
                level = bits[k]
        last = edges[-1]
        if level:
            u = round(last + 25 * f + rng.uniform(-2, 2))
            if dat_anywhere:
                u = last + rng.randrange(11, 40)
            events.append((u, 1, 0))
        gap = rng.uniform(gap_min, 1200) * f if rng.random() < 0.7 else gap_min * f
        if dat_anywhere and mi + 1 < len(msgs):   # DAT noise in the gap
            for _ in range(rng.randrange(0, 4)):
                w = rng.randrange(1, 40)
                hi = int(gap) - 120 - w        # ends before the next frame's DAT setup
                if hi > 130:
                    a = last + rng.randrange(130, hi)
                    events += [(a, 1, 1), (a + w, 1, 0)]
        t = last + gap
    end = max(e[0] for e in events) + (tail if tail is not None else rng.randrange(150, 600))
    clk = dat = 0
    samples = []
    events.sort()
    j = 0
    for i in range(end):
        while j < len(events) and events[j][0] <= i:
            if events[j][1] == 0:
                clk = events[j][2]
            else:
                dat = events[j][2]
            j += 1
        samples.append((clk, dat))
    return samples


def random_msgs(rng, k):
    out = []
    for _ in range(k):
        n = rng.choice([1, 16, rng.randint(1, 16), rng.randint(1, 16)])
        out.append([rng.randrange(256) for _ in range(n)])
    return out


def write(outdir, samples, msgs):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "SIGNAL.txt"), "w") as fh:
        last = None
        for i, (c, d) in enumerate(samples):
            v = c << 16 | d << 17
            if v != last:
                fh.write(f"{i} {v:x}\n")
                last = v
        fh.write(f"{len(samples)} {last:x}\n")
    with open(os.path.join(outdir, "MSGS.json"), "w") as fh:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], fh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jitter", type=float, default=2)
    ap.add_argument("--n", type=int)
    ap.add_argument("--flips", action="store_true")
    ap.add_argument("--dat-anywhere", action="store_true")
    ap.add_argument("--gap-min", type=float, default=300)
    ap.add_argument("--spacing", type=float, nargs=2)
    ap.add_argument("--msgs", help="JSON list of messages")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    msgs = json.loads(a.msgs) if a.msgs else random_msgs(rng, a.n or rng.randint(8, 16))
    samples = build(msgs, rng, a.rate, a.jitter, a.flips, a.dat_anywhere, a.gap_min,
                    tuple(a.spacing) if a.spacing else None)
    got = reference_decode(samples)
    assert got == msgs, (got, msgs)
    write(a.outdir, samples, msgs)
    print(f"{len(msgs)} messages, {len(samples)} samples")


if __name__ == "__main__":
    main()
