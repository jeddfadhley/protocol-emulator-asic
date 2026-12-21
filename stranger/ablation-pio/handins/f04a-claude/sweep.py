"""My test sweeps (not part of the receiver): python3 stranger/f04a/sweep.py <preset|timing|errors|idle>"""
import asyncio
import multiprocessing as mp
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", "sw"), os.path.join(HERE, "..", "kit"), HERE]
import gen                      # noqa: E402
import rxcommon                 # noqa: E402
from run_receive import SlowBench          # noqa: E402


def play(rs, msgs, slow=0, preset=None):
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    if preset:
        A.PRESET = preset
    s = [lv << 16 for lv, n in rs for _ in range(n)]
    w = sum(len(m) + 4 for m in msgs)
    got, rep = asyncio.run(rxcommon.run(SlowBench(slow), s, 1 << 16, A, len(msgs), 4 * w + 64, w + 16, 1000))
    return got, rep


def rand_msgs(rng, k, kind):
    if kind == "ones":
        return [[rng.randrange(256)] for _ in range(k)]
    if kind == "zeros16":
        return [[0] * 16 for _ in range(k)]
    if kind == "ff16":
        return [[255] * 16 for _ in range(k)]
    if kind == "sparse":
        return [[rng.choice((0, 0, 0, 1, 64)) for _ in range(rng.choice((15, 16)))] for _ in range(k)]
    return [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(k)]


def job(a):
    seed, kind, rate, jit, gap, window, slow, preset = a
    rng = random.Random(seed)
    msgs = rand_msgs(rng, 8 if kind == "ff16" else rng.choice((8, 12, 16)), kind)
    rs = gen.runs(msgs, rng, rate, jit, gap, window)
    assert gen.decode(rs) == msgs
    got, rep = play(rs, msgs, slow, preset)
    return a, got == msgs and not rep["problems"], rxcommon.matched(got or [], msgs), len(msgs), rep


def go(jobs):
    bad, worst = 0, 0
    with mp.Pool(int(os.environ.get("JOBS", 0)) or None) as p:
        for a, ok, n, k, rep in p.imap_unordered(job, jobs):
            worst = max(worst, rep["reads"] / rep["read_limit"])
            if not ok:
                bad += 1
                print("FAIL", a, f"{n}/{k}", rep["reads"], rep["read_limit"], rep["problems"])
    print(f"{len(jobs) - bad} of {len(jobs)} signals right; most reads used: {worst:.0%} of the limit")
    return bad


def err_job(name):
    """A damaged frame between two good ones: only the good ones may come out."""
    rng = random.Random(name)
    good, m = [[1, 2, 3], [9, 200]], [5, 77, 130, 255, 18]
    u = gen.units(m)
    body = u[2:]
    if name == "crc":
        fr = [gen.frame(gen.units(m, gen.crc(m) ^ 1 << b), rng) for b in range(8)]
    elif name == "missing stuff":           # a 4U data run followed by 2U or 3U
        i = [j for j in range(2, len(u) - 3) if u[j] == 4]
        fr = [gen.frame(u[:j + 1] + [x] + u[j + 2:], rng) for j in i for x in (2, 3)]
    elif name == "symbol count":            # one symbol too many / too few (line kept paired)
        fr = [gen.frame(gen.units(m)[:2] + s + [4, 4] + ([1] if len(s) % 2 == 0 else []), rng)
              for s in ([1, 2, 3], [1] * 9, [1] * 6, [1] * 10, [1] * 11)]
    elif name == "cut off":
        fr = [gen.frame(u[:j], rng) for j in range(1, len(u) - 2, 2)]
    elif name == "one byte":
        fr = [gen.frame([4, 4, 1, 1, 1, 1, 4, 4, 1], rng)]
    elif name == "timing":                  # a run between the classes: accepted if it decodes right
        fr = []
        for x in (30, 65, 85, 115, 130, 165, 180, 225, 300, 500):
            f = gen.frame(u, rng)
            j = 2 + body.index(2)
            f[j] = (f[j][0], x)
            fr.append(f)
    out = []
    for f in fr:
        rs = [(0, 1200)] + gen.frame(gen.units(good[0]), rng) + [(0, 1500)] + f + [(0, 1500)] \
            + gen.frame(gen.units(good[1]), rng) + [(0, 1500)]
        got, _ = play(rs, good + [m])       # ask for 3: whatever comes out is returned
        out.append(got == good)
    return name, sum(out), len(out)


def idle_job(n):
    """When does a low run count as idle? cut a frame, wait n, send a good one."""
    rng = random.Random(n)
    rs = [(0, 1200)] + gen.frame([4, 4, 2, 3, 1], rng) + [(0, n)] + gen.frame(gen.units([7, 8]), rng) + [(0, 1500)]
    return n, play(rs, [[7, 8], [1]])[0] == [[7, 8]]


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "preset":
        for P in range(192, 210):
            print(P, end=" ", flush=True)
            jobs = [(s, "mix", 0, 0, (700, 1500), w, 0, P) for s in range(2) for w in ("lo", "hi", "ext")]
            with mp.Pool(int(os.environ.get("JOBS", 0)) or None) as p:
                r = p.map(job, jobs)
            print([f"{a[5]} {n}/{k}" for a, ok, n, k, _ in r])
    elif what == "timing":
        jobs, s = [], int(os.environ.get("SEED", 0))
        for slow in (0, 220):
            for kind in ("mix", "mix", "ones", "zeros16", "ff16", "sparse"):
                for rate in (-0.03, 0.0, 0.03):
                    for gap in ((970, 1100), (970, 5000), (4000, 12000)):
                        s += 1
                        jobs.append((s, kind, rate, 2, gap, None, slow, None))
            for kind in ("mix", "ones", "sparse"):
                s += 1
                jobs.append((s, kind, 0.01, 2, (8000, 20000), None, slow, None))
            for w in ("lo", "hi", "rand", "ext"):
                for _ in range(4):
                    s += 1
                    jobs.append((s, "mix", 0, 0, (630, 3000), w, slow, None))
        jobs.sort(key=lambda j: j[1] != "ff16")      # longest first
        sys.exit(go(jobs) > 0)
    elif what == "errors":
        with mp.Pool(int(os.environ.get("JOBS", 0)) or None) as p:
            for name, a, b in p.imap(err_job, ["crc", "missing stuff", "symbol count", "cut off", "one byte", "timing"]):
                print(f"{name}: damaged frame dropped, neighbours right: {a} of {b}")
    elif what == "idle":
        with mp.Pool(int(os.environ.get("JOBS", 0)) or None) as p:
            print(p.map(idle_job, range(570, 640, 5)))
