"""Boundary tests: hand-built runs at the edges of every TASK.md window.
Each case is played into handin.py on the model (same runner code as the
judge, kit/rxcommon.run) and compared with gen.decode() (the spec's error
rules): a valid capture must come back exactly; an invalid one must not
come back as the full message list (the firmware reports an error).

    python3 stranger/f03b/edge_test.py        (from the repository root)
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
sys.path.insert(0, HERE)
import rxcommon                     # noqa: E402
from pemu.bench import ModelBench   # noqa: E402
import gen                          # noqa: E402

LOW = gen.LOW


def frame(syms, over=None, start=(400, 100), gap=1000):
    """Runs of one frame; over = {j: (L, H)} replaces symbol j's runs."""
    over = over or {}
    r = [(0, start[0]), (1, start[1])]
    for j, d in enumerate(syms):
        L, H = over.get(j, (LOW[d], 200 - LOW[d]))
        if j == len(syms) - 1 and j not in over:
            H = gap
        r += [(0, L), (1, H)]
    if len(syms) - 1 in over:
        r[-1] = (1, over[len(syms) - 1][1])
    return r


def capture(*frames, lead=1500, tail=1500):
    runs = [(1, lead)]
    for f in frames:
        runs += f
    if runs[-1][0] == 1:
        runs[-1] = (1, runs[-1][1] + tail)
    return runs


def samples(runs):
    out = []
    for lvl, n in runs:
        out += [lvl << 16] * n
    return out


async def play(runs, k):
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    got, rep = await rxcommon.run(b, samples(runs), 1 << 16, A, k, 10**6, 10**6, 100)
    return got, rep["problems"]


def expect(runs):
    try:
        return gen.decode(runs), True
    except ValueError as e:
        return str(e), False


M1 = {"ch": 5, "vals": [1234]}
S1 = gen.symbols(M1)                       # 1,1,1,0,3,1,0,2,3,1
M2 = {"ch": 3, "vals": [0o7777 & 0xFFF, 0, 2730]}
S2 = gen.symbols(M2)


def sym_with(d, j=3):
    """A valid symbol list (check fixed up) with digit d at position j."""
    s = gen.symbols(M1)[:-2]
    s[j] = d
    k = sum((2 * i + 1) * x for i, x in enumerate(s)) % 16
    return s + [k >> 2, k & 3]


def cases():
    yield "nominal", capture(frame(S1), frame(S2))
    for d, (a, b) in enumerate(gen.WINDOWS):
        s = sym_with(d)
        for L in (a - 1, a, b, b + 1):
            yield f"digit {d} low {L}", capture(frame(s, {3: (L, 200 - L)}), frame(S2))
    for P in (185, 186, 214, 215):
        yield f"period {P}", capture(frame(S1, {4: (160, P - 160)}), frame(S2))
        yield f"period {P} (s=0)", capture(frame(S1, {3: (40, P - 40)}), frame(S2))
    for L in (371, 372, 428, 429):
        yield f"START low {L}", capture(frame(S1, start=(L, 100)), frame(S2))
    for H in (87, 88, 112, 113):
        yield f"START high {H}", capture(frame(S1, start=(400, H)), frame(S2))
    for G in (598, 599, 600, 601):
        for d in (0, 3):
            s = sym_with(d, 3)
            # last symbol is s[-1]; force a frame end of G after a low of LOW[s[-1]]
            yield f"frame end {G} (last low {LOW[s[-1]]})", capture(frame(s, gap=G), frame(S2))
    for G in (600, 601, 640, 700, 1000, 1185, 1200, 1230, 1500, 1623, 2047, 2048, 3001):
        for L in (371, 372, 428, 429):
            yield f"gap {G} then START low {L}", capture(frame(S1, gap=G), frame(S2, start=(L, 100)))
    yield "frame end 600 after s=3 low 170", capture(
        frame(S1[:-2] + [3, 1], {9: (170, 600)}), frame(S2))
    # wrong counts and checks
    c0 = [1, 1]
    k = sum((2 * i + 1) * x for i, x in enumerate(c0)) % 16
    yield "k=0", capture(frame(c0 + [k >> 2, k & 3]), frame(S2))
    s10 = [0, 0] + [1] * 60
    k = sum((2 * i + 1) * x for i, x in enumerate(s10)) % 16
    yield "k=10", capture(frame(s10 + [k >> 2, k & 3]), frame(S2))
    s9 = [0, 0] + [1] * 54
    k = sum((2 * i + 1) * x for i, x in enumerate(s9)) % 16
    yield "k=9", capture(frame(s9 + [k >> 2, k & 3]), frame(S2))
    yield "n=11", capture(frame(S1[:-2] + [2] + S1[-2:]), frame(S2))
    for bad in range(16):
        s = S1[:-2] + [bad >> 2, bad & 3]
        yield f"check {bad}", capture(frame(s), frame(S2))
    yield "idle only", [(1, 5000)]
    yield "cut off in symbol", capture(frame(S1), frame(S2)[:9])[:-1] + [(1, 50)]


def main():
    bad = 0
    for name, runs in cases():
        want, valid = expect(runs)
        k = len(want) if valid else 2
        got, probs = asyncio.run(play(runs, k))
        ok = (got == want) if valid else (got != [M1, M2] and got is not None)
        ok = ok and not probs
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:34s} spec: {'valid' if valid else 'error: ' + want}"
              f"  got: {got}{'  ' + str(probs) if probs else ''}")
    print("all ok" if not bad else f"{bad} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
