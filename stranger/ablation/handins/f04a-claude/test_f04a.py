"""Own tests: a sender written from TASK.md, a decoder written from its
normative receiver, and the judge's host rule (stranger/kit/rxcommon.py).
    python3 stranger/f04a/test_f04a.py valid FIRST LAST SLOW   whole captures
    python3 stranger/f04a/test_f04a.py stress FIRST LAST SLOW  host limits
    python3 stranger/f04a/test_f04a.py bad FIRST LAST          damaged frames
    python3 stranger/f04a/test_f04a.py windows                 class limits
(each uses 5 processes; run two at a time)
    python3 stranger/f04a/test_f04a.py write SEED DIR    files for run_receive.py
"""
import asyncio
import json
import os
import random
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(TOP, "sw"), os.path.join(TOP, "stranger", "kit")]
import rxcommon                                 # noqa: E402
from run_receive import SlowBench               # noqa: E402

WIN = [(43, 57), (91, 109), (139, 161), (187, 213)]


def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ (0x2F if c & 128 else 0)) & 255
    return c


def frame(msg, crc=None):
    """Runs in units; the first is high."""
    r = [4, 4]
    for b in list(msg) + [crc8(msg) if crc is None else crc]:
        for k in (6, 4, 2, 0):
            v = b >> k & 3
            r += [v + 1] + ([1] if v == 3 else [])
    r += [4, 4]
    if len(r) % 2 == 0:
        r.append(1)
    return r


def signal(rng, msgs, rate, jit, gap):
    """Run lengths (first is low). rate: duration factor; jit: max edge move,
    or "alt" (edges alternately +2 -2); gap(): idle in clocks before rate."""
    t, edges = float(gap()), []
    for m in msgs:
        for u in frame(m):
            edges.append(t)
            t += u * 50 * rate
        edges.append(t)
        t += gap() * rate
    if jit == "alt":
        edges = [round(e) + (2 if i & 1 else -2) for i, e in enumerate(edges)]
    else:
        edges = [round(e + rng.uniform(-jit, jit)) for e in edges]
    ends = edges + [round(t)]
    return [b - a for a, b in zip([0] + ends, ends)]


def decode(runs):
    """The normative receiver on run lengths (first is low): (messages, error?)."""
    def cls(n):
        return next((i for i, (a, b) in enumerate(WIN) if a <= n <= b), None)
    out, bad, i, N = [], len(runs) % 2 == 0, 1, len(runs)
    while i < N:                                # runs[i] high, starts a frame
        try:
            j, syms = i, []

            def nxt():
                nonlocal j
                if j >= N - (j % 2 == 0):       # a last low run is idle
                    raise ValueError
                j += 1
                return cls(runs[j - 1])
            if nxt() != 3 or nxt() != 3:
                raise ValueError
            while True:
                c = nxt()
                if c is None:
                    raise ValueError
                if c == 3:
                    d = nxt()
                    if d == 3:
                        break
                    if d != 0:
                        raise ValueError
                syms.append(c)
            if j % 2 == 1 and nxt() != 0:       # next is high: a tail
                raise ValueError
            if j < N - 1 and runs[j] < 600:
                j += 1
                raise ValueError
            bs = [syms[k] << 6 | syms[k + 1] << 4 | syms[k + 2] << 2 | syms[k + 3]
                  for k in range(0, len(syms) - 3, 4)]
            if len(syms) % 4 or not 2 <= len(bs) <= 17 or crc8(bs[:-1]) != bs[-1]:
                raise ValueError
            out.append(bs[:-1])
            i = j + 1
        except ValueError:
            bad = True
            j -= 1
            while j < N and (j % 2 or runs[j] < 600):
                j += 1
            i = j + 1
    return out, bad


def play(runs, k, w, slow):
    samples = []
    for i, n in enumerate(runs):
        samples += [(i & 1) << 16] * n
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = SlowBench(slow)
    return asyncio.run(rxcommon.run(b, samples, 1 << 16, A, k, 4 * w + 64, w + 16, 1000))


def make(seed):
    rng = random.Random(seed)
    k = rng.randint(8, 16)
    kind = seed % 6
    msgs = []
    for _ in range(k):
        n = [rng.randint(1, 16), 16, 1, rng.choice([1, 15, 16]), rng.randint(6, 9), rng.randint(1, 16)][kind]
        pal = rng.choice([None, [0], [255], [0, 255, 0xC0, 3]])
        msgs.append([rng.choice(pal) if pal else rng.randrange(256) for _ in range(n)])
    rate = rng.choice([0.97, 1.0, 1.03, rng.uniform(.97, 1.03)])
    jit = rng.choice([0, 2, "alt"])
    hi = rng.choice([1000, 1000, 2000, 6000, 25000])
    return msgs, signal(rng, msgs, rate, jit, lambda: rng.uniform(1000, hi)), (rate, jit, hi)


def one(a):
    seed, slow = a
    msgs, runs, how = make(seed)
    assert decode(runs) == (msgs, False)
    got, rep = play(runs, len(msgs), sum(len(m) + 4 for m in msgs), slow)
    ok = got == msgs and not rep["problems"]
    return ok, seed, slow, how, rep["reads"], rep["read_limit"], rep["writes"], rep["problems"]


def report(name, rs):
    for r in rs:
        if not r[0]:
            print("FAIL", r)
    print(f"{name}: {len(rs)} runs, {sum(not r[0] for r in rs)} failed")


def stress(a):
    """Host limits: back-to-back fast long messages (FIFO room), or long gaps
    and short messages (the read budget)."""
    seed, slow = a
    rng = random.Random(seed)
    if seed % 8:
        msgs = [[rng.choice([0, 0, 0, 1, 64])] * rng.choice([16, 16, 15, 14, 8]) for _ in range(16)]
        runs = signal(rng, msgs, 0.97, "alt" if seed & 1 else 0, lambda: 1000 + rng.choice([0, 0, seed % 50]))
    else:
        msgs = [[rng.randrange(256)] * rng.choice([1, 1, 2, 16]) for _ in range(8)]
        runs = signal(rng, msgs, 1.03, 2, lambda: rng.choice([1000, 50000, 100000]))
    assert decode(runs) == (msgs, False)
    got, rep = play(runs, len(msgs), sum(len(m) + 4 for m in msgs), slow)
    return got == msgs and not rep["problems"], seed, slow, rep["reads"], rep["read_limit"], rep["problems"]


def bad_case(seed):
    """Good frames with one damaged thing between; the good ones must come out."""
    rng = random.Random(seed)
    msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(4)]
    runs = signal(rng, msgs, 1.0, 0, lambda: rng.randint(1500, 3000))
    f = len(frame(msgs[0])) + len(frame(msgs[1])) + 2      # first run of frame 2
    e = f + 1 + len(frame(msgs[2]))                        # its idle
    kind = seed % 7
    i = rng.randrange(f + 1, e)
    if kind <= 2:                                          # a run at or just past a window limit
        lim = [x for a, b in WIN for x in (a - 1, a, b, b + 1)]
        runs[i] = rng.choice(lim)
    elif kind == 3:                                        # one symbol changed
        runs[i] = rng.choice([50, 100, 150, 200])
    elif kind == 4:                                        # idle limits
        runs[e] = rng.choice([500, 598, 599, 600, 601])
    elif kind == 5:                                        # two runs lost, or an odd one
        del runs[i:i + 2]
    else:                                                  # a long run
        runs[i] = rng.randint(214, 900)
    want, _ = decode(runs)
    got, rep = play(runs, len(want), 80, 220)
    return got == want, seed, kind, i - f, runs[i - 1:i + 2], len(want), len(got or []), rep["problems"]


LENGTHS = sorted({x + d for a, b in WIN for x in (a, b) for d in (-1, 0, 1)} | {30, 70, 120, 170, 230})


def windows(a):
    """One run of the frame at (or just past) some class limits, the rest
    nominal; a good frame before and after, so errors must also be recovered."""
    pos, part = a
    nominal = [u * 50 for u in WFRAME]
    runs = [2000] + nominal + [2000]
    for n in LENGTHS[part::8]:
        r = list(nominal)
        r[pos] = n
        runs += r + [2000]
    runs += nominal + [2000]
    want, _ = decode(runs)
    got, rep = play(runs, len(want), 6 * len(want), 0)
    return got == want, pos, LENGTHS[part::8], len(want), len(got or []), rep["problems"]


WFRAME = frame([0xF2])              # 4 4 | 4 (1) 4 (1) 1 3 3 1 2 3 | 4 4 | 1


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd != "write":
        if cmd == "windows":
            n = len(WFRAME)
            f, jobs = windows, [(p, k) for p in range(n) for k in range(8)]
        else:
            jobs = range(int(sys.argv[2]), int(sys.argv[3]))
            f = bad_case
        if cmd == "valid":
            f, jobs = one, [(s, int(sys.argv[4])) for s in jobs]
        if cmd == "stress":
            f, jobs = stress, [(s, int(sys.argv[4])) for s in jobs]
        with Pool(5) as p:
            report(" ".join(sys.argv[1:]), p.map(f, jobs, chunksize=1))
    else:
        msgs, runs, how = make(int(sys.argv[2]))
        t, lines = 0, []
        for i, n in enumerate(runs):
            lines.append(f"{t} {(i & 1) << 16:x}")
            t += n
        os.makedirs(sys.argv[3], exist_ok=True)
        open(os.path.join(sys.argv[3], "SIGNAL.txt"), "w").write("\n".join(lines + [f"{t} 0"]) + "\n")
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], open(os.path.join(sys.argv[3], "MSGS.json"), "w"))
        print(how, len(msgs), "messages")
