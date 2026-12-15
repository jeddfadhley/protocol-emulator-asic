"""Own sender + tests for f13b dec2 (written from SPEC.md)."""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
d = importlib.util.module_from_spec(_s)
_s.loader.exec_module(d)


def cw(n):
    n3, n2, n1, n0 = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
    return [n3, n2, n1, n0, n3 ^ n2 ^ n1, n3 ^ n2 ^ n0, n3 ^ n1 ^ n0, n2 ^ n1 ^ n0]


def frame_bits(msg, flip=None):
    N = len(msg)
    W = []
    for b in msg:
        W += [cw(b >> 4), cw(b & 15)]
    if flip:
        flip(W)
    hdr = cw((N - 1) & 15) if N >= 1 else cw(0)
    data = [W[m][j] for j in range(8) for m in range(2 * N)]
    return hdr + data


def send(msgs, rng=None, rate=1.0, jit=0, gap=500, lead=200, tail=500, flip=None, bits_list=None):
    rng = rng or random.Random(0)
    J = (lambda: rng.randint(-jit, jit)) if jit else (lambda: 0)
    clk, dat = [], []  # edge times (nominal, pre-scale)
    t = lead
    frames = bits_list if bits_list is not None else [frame_bits(m, flip) for m in msgs]
    for k, bits in enumerate(frames):
        lvl = 0
        for q, b in enumerate(bits):
            if b != lvl:
                dat.append(t - 25)
                lvl = b
            clk.append(t)
            t += 50
        t -= 50
        if lvl:
            dat.append(t + 25)
        t += gap if k < len(frames) - 1 else tail
    end = round(t * rate)
    ce = sorted(round(x * rate) + J() for x in clk)
    de = sorted(round(x * rate) + J() for x in dat)
    s = [0] * end
    for edges, bit in ((ce, 1), (de, 2)):
        for i in range(0, len(edges), 2):
            a = edges[i]
            b = edges[i + 1] if i + 1 < len(edges) else end
            for x in range(a, b):
                s[x] |= bit
    return s


def check(name, cond):
    if not cond:
        print("FAIL", name)
        raise SystemExit(1)


def main():
    rng = random.Random(7)
    s = send([[92]], lead=1000)
    # example edges
    de = [i - 1000 for i in range(1, len(s)) if (s[i] ^ s[i - 1]) & 2]
    check("example DAT edges", de == [425, 575, 675, 725, 775, 825, 975, 1075, 1125, 1175])
    check("example", d.decode(s) == ([[92]], []))
    def f1(W):
        W[0][2] ^= 1
    check("correction", d.decode(send([[92]], flip=f1)) == ([[92]], []))
    def f2(W):
        W[0][2] ^= 1; W[0][5] ^= 1
    check("uncorrectable", d.decode(send([[92]], flip=f2))[1] != [])
    for it in range(2000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(rng.randint(1, 4))]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        gap = rng.choice([300, 500, rng.randint(300, 2000)])
        flip = None
        if rng.random() < 0.3:
            def flip(W, rng=rng):
                for w in W:
                    if rng.random() < 0.5:
                        w[rng.randrange(8)] ^= 1
        s = send(msgs, rng, rate=rate, jit=2, gap=gap, lead=rng.randint(30, 300),
                 tail=rng.randint(160, 600), flip=flip)
        got = d.decode(s)
        if got != (msgs, []):
            print(msgs, rate, gap, got)
            check("valid random", False)
    s = send([[1, 2]])
    check("tail <150", d.decode(send([[1]], tail=140))[1] != [])
    check("tail 150", d.decode(send([[1]], tail=150)) == ([[1]], []))
    check("cut", d.decode(s[:len(s) - 600])[1] != [])
    check("start high", d.decode([1] + s)[1] != [])
    check("gap 149", d.decode(send([[1], [2]], gap=149 + 50 - 50))[1] != [])
    check("gap 150", d.decode(send([[1], [2]], gap=150)) == ([[1], [2]], []))
    # extra edge pair (too long)
    b = frame_bits([1])
    check("too long", d.decode(send(None, bits_list=[b + [0, 0]]))[1] != [])
    check("too short", d.decode(send(None, bits_list=[b[:-2]]))[1] != [])
    check("<8 edges", d.decode(send(None, bits_list=[[0] * 6]))[1] != [])
    # DAT edge too close
    s = send([[0]])
    s2 = list(s)
    c0 = next(i for i in range(1, len(s)) if s[i] & 1)
    for x in range(c0 + 300, c0 + 300 + 15):  # wait: put a DAT pulse 10 after a clk edge
        pass
    t = c0 + 100  # a CLK edge (rise)
    for x in range(t + 10, t + 30):
        s2[x] |= 2
    check("setup/hold 10", d.decode(s2)[1] != [])
    s3 = list(s)
    for x in range(t + 11, t + 39):
        s3[x] |= 2
    check("setup/hold 11 ok", d.decode(s3)[1] == [])
    # wires swapped
    sw = [((x & 1) << 1) | (x >> 1 & 1) for x in send([[92]])]
    check("swapped", d.decode(sw)[1] != [])
    for it in range(1000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(1, 3))]
        s = send(msgs, rng, jit=2)
        op = rng.randrange(3)
        if op == 0:
            p = rng.randrange(len(s)); s = s[:p]
        elif op == 1:
            p = rng.randrange(len(s)); s = s[:p] + [s[p] ^ rng.randint(1, 3)] * rng.randint(1, 60) + s[p:]
        else:
            f = rng.uniform(0.5, 1.5); s = [s[int(i / f)] for i in range(int(len(s) * f))]
        d.decode(s)
    print("f13b tests OK")


if __name__ == "__main__":
    main()
