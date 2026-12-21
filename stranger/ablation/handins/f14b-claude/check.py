"""Own check, run from the repo root: python3 stranger/f14b/check.py
1. strict decoder of TASK.md on the pins; 2. every run length == nominal
(pulse 40, gap 60 + 75 s, end gap >= 2500). `extra` = clocks added to every
host access, to imitate SPI."""
import asyncio
import json
import os
import random
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(T, "sw"), os.path.join(T, "stranger", "kit")]
import txcommon                         # noqa: E402
from pemu.bench import ModelBench       # noqa: E402

WINDOWS = [(35, 85), (110, 160), (185, 235), (260, 310)]


class Rec:
    def __init__(self):
        self.v = []

    def step(self, w):
        self.v.append(w & 3)


def runs(v):
    out = []
    for x in v:
        if out and out[-1][0] == x:
            out[-1][1] += 1
        else:
            out.append([x, 1])
    return out


def decode(v):
    r = runs(v)
    assert r[0][0] == 0
    if len(r) == 1:
        return []
    assert r[-1][0] == 0 and r[-1][1] >= 1500
    msgs, syms, p, prev = [], [], 0, 0
    for x, n in r[1:]:
        assert x != 3
        if x:
            assert 25 <= n <= 55 and prev == 0 and x == 1 + p % 2, (x, n, p)
            p += 1
        elif n >= 1500:
            assert len(syms) % 4 == 0 and 8 <= len(syms) <= 68 and p == len(syms) + 1, (len(syms), p)
            b = [int("".join(map(str, syms[i:i + 4])), 4) for i in range(0, len(syms), 4)]
            c = len(b) - 1
            for d in b[:-1]:
                c = ((c << 1 | c >> 7) & 255) ^ d
            assert c == b[-1], (b, c)
            msgs.append(b[:-1])
            syms, p = [], 0
        else:
            s = [k for k, (a, z) in enumerate(WINDOWS) if a <= n <= z]
            assert s, n
            syms += s
        prev = x
    return msgs


def nominal(v):
    r = runs(v)[1:]
    assert all(n == 40 if x else n in (60, 135, 210, 285) or n >= 2500 for x, n in r)
    return min(n for x, n in r if not x and n >= 1500)


def one(msgs, extra=0, gaps=None):
    H = type("H", (), dict(MAX_CLOCKS=16_000_000, TAIL_CLOCKS=100_000,
                           payload_bits=staticmethod(lambda m: 8 * len(m))))
    A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(Rec())
    w0, r0, s0 = b.write, b.read, A.send

    async def w(a, v):
        await b.run(extra)
        await w0(a, v)

    async def r(a, pop=True):
        await b.run(extra)
        return await r0(a, pop)

    async def s(bench, m):
        if gaps:
            await bench.run(gaps.pop())
        await s0(bench, m)
    b.write, b.read, A.send = w, r, s
    problems, _ = asyncio.run(txcommon.run(b, H, A, msgs))
    assert not problems, problems
    v = rec.v[txcommon.run.setup_end:]
    assert v[0] == 0 and decode(v) == msgs
    return v, nominal(v)


def main():
    v, _ = one([[18, 196]])
    t, got = 0, []
    for x, n in runs(v):
        if x:
            got.append(("_AB"[x], t))
        t += n
    got = [(a, t - got[0][1]) for a, t in got]
    want = [0, 100, 275, 375, 625, 950, 1050, 1225, 1325, 1650, 1900, 2150, 2250]
    assert got == list(zip("ABABABABABABA", want)), got
    print("worked example: rising edges exact")
    R = random.Random(14)

    def rb(n):
        return [R.randrange(256) for _ in range(n)]
    cases = [("every length", [rb(n) for n in range(1, 17)]),
             ("corners", [[0], [255], [0] * 16, [255] * 16, [0] * 15, [1], [128] * 15,
                          [170, 85] * 8, [0] * 3, [0], [0], [0], [0]]),
             ("all byte values", [list(range(i, i + 16)) for i in range(0, 256, 16)])]
    json.dump([{"msg": m, "bits": 8 * len(m)} for m in cases[0][1]],
              open(os.path.join(HERE, "msgs.json"), "w"))
    cases += [(f"random {k}", [rb(R.choice([1, 2, 3, 15, 16, R.randint(1, 16)]))
                               for _ in range(R.randint(8, 16))]) for k in range(6)]
    jobs = []
    for name, m in cases:
        for extra in (0, 217, 350):
            gaps = [R.randrange(6000) for _ in m] if name.startswith("random") and extra else None
            jobs.append((name, m, extra, gaps))
    with Pool(max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:      # leave half the cores free
        for line in pool.imap(job, jobs):
            print(line, flush=True)
    print("ALL", len(jobs), "RUNS OK")


def job(a):
    name, m, extra, gaps = a
    return f"{name} | extra clocks per access {extra} | ok, shortest end gap {one(m, extra, gaps)[1]}"


if __name__ == "__main__":
    main()
