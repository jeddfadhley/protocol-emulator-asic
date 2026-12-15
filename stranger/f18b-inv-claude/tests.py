"""Tests of the Seesaw receiver hand-in on the model, under the host rule.

    python3 tests.py [random N] [corners] [bounds] [errors] [slow]

Uses the kit's rxcommon.run (what run_receive.py and the judge use) with
signals from gen.py. Expected output is computed here from TASK.md.
"""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
sys.path.insert(0, HERE)
import rxcommon                       # noqa: E402
from pemu.bench import ModelBench     # noqa: E402
import gen                            # noqa: E402

A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
MASK = 3 << 16
FULL = bool(os.environ.get("FULL"))


class SlowBench(ModelBench):
    def __init__(self, pad):
        super().__init__()
        self.pad = pad

    async def write(self, addr, value):
        for _ in range(self.pad):
            self._cycle()
        await super().write(addr, value)

    async def read(self, addr, pop=True):
        for _ in range(self.pad):
            self._cycle()
        return await super().read(addr, pop)


def samples_from_runs(runs):
    """runs: [(value, length)] -> one value per sample."""
    out = []
    for v, n in runs:
        out += [v] * n
    return out


def samples_from_edges(edges):
    out, t, v = [], 0, 0
    for te, nv in edges:
        out += [v] * (te - t)
        t, v = te, (0 if nv is None else nv)
    return out


def run(samples, good, slow=0, nmsg=None):
    b = SlowBench(slow) if slow else ModelBench()
    w = sum(-(-12 * len(m) // 8) + 4 for m in good) or 4
    got, rep = asyncio.run(rxcommon.run(b, samples, MASK, A, nmsg if nmsg is not None else len(good),
                                        4 * w + 64, w + 16, 1000))
    ok = got == good and not rep["problems"]
    return ok, got, rep


def msg_runs(msg, pulse=40, space=40, first_wire=None, override=None):
    """Runs of one message (no gap). override: {index_of_run: (value, len)}"""
    runs = []
    ps = gen.pulses(msg)
    if first_wire is not None:
        ps = [first_wire if p == gen.E else (gen.W if first_wire == gen.E else gen.E) for p in ps]
    for j, wire in enumerate(ps):
        if j:
            runs.append((0, space))
        runs.append((wire, pulse))
    if override:
        for k, r in override.items():
            runs[k] = r
    return runs


def capture(parts, lead=500, tail=1500):
    """parts: list of run lists, separated by gaps of 1000 (or (0, n) runs)."""
    runs = [(0, lead)]
    for p in parts:
        if isinstance(p, tuple):
            runs.append(p)
        else:
            runs += p
            runs.append((0, 1000))
    runs.append((0, tail))
    # merge equal neighbours
    merged = []
    for v, n in runs:
        if merged and merged[-1][0] == v:
            merged[-1] = (v, merged[-1][1] + n)
        else:
            merged.append((v, n))
    return samples_from_runs(merged)


def t_random(n, slow=0):
    fails = 0
    for seed in range(n):
        rng = random.Random(1000 + seed)
        msgs = [gen.random_msg(rng) for _ in range(rng.randint(8, 16))]
        rate = rng.choice([0.95, 1.05, rng.uniform(0.95, 1.05)])
        edges = gen.runs_for(msgs, rng, rate, 2)
        ok, got, rep = run(samples_from_edges(edges), msgs, slow)
        if not ok:
            fails += 1
            print("FAIL random seed", seed, "rate", rate, rep["problems"], got, msgs)
    print(f"random: {n - fails}/{n} pass" + (f" (slow {slow})" if slow else ""))
    return fails


def t_corners():
    """Every run at the extremes the tolerance allows, all values."""
    fails = 0
    rng = random.Random(7)
    msgs = [[v, 4095 - v, 7 * v % 4096] for v in range(0, 4096, 341)] + [[0], [4095], list(range(4086, 4096))]
    for rate in (0.95, 1.05):
        for jit in (0, 2):
            for chunk in range(0, len(msgs), 8):
                ms = msgs[chunk:chunk + 8]
                edges = gen.runs_for(ms, rng, rate, jit, gaps=[1000] * len(ms))
                ok, got, rep = run(samples_from_edges(edges), ms)
                if not ok:
                    fails += 1
                    print("FAIL corner", rate, jit, rep["problems"], got, ms)
    # every run individually at 34 or 46 (5 % and 2 + 2 samples of jitter)
    for pl, sl in ((34, 34), (46, 46), (34, 46), (46, 34)):
        ms = [[0o1234, 0o5670, 4095], [0o7777] * 10, [0]]
        parts = [msg_runs(m, pl, sl) for m in ms]
        ok, got, rep = run(capture([parts[0], parts[1], (0, 0), parts[2]]), ms)
        if not ok:
            fails += 1
            print("FAIL corner runs", pl, sl, rep["problems"], got)
    print("corners:", "pass" if not fails else f"{fails} FAIL")
    return fails


def t_bounds():
    """Exact windows: 28..60 pass, 27 and 61 fail; quiet 599 is an error, 600 a gap."""
    fails = 0
    m, other = [5, 300], [0o3456]
    base = msg_runs(m)
    nruns = len(base)
    cases = []
    for k in (range(nruns) if FULL else (0, 1, 2, 7, 8, 9, 15, 16, 17, nruns - 2, nruns - 1)):
        is_pulse = k % 2 == 0
        v = base[k][0]
        for n, valid in ((27, False), (28, True), (60, True), (61, False)):
            cases.append((f"{'pulse' if is_pulse else 'space'} {k} = {n}", {k: (v, n)}, valid))
    for name, ov, valid in cases:
        runs = msg_runs(m, override=ov)
        ok, got, rep = run(capture([runs, msg_runs(other)]), ([m] if valid else []) + [other])
        if not ok:
            fails += 1
            print("FAIL bound", name, got, rep["problems"])
    # quiet inside a message: 599 is an error, 600 splits it (both halves bad here)
    for q, exp in ((100, []), (599, []), (600, [])):
        runs = msg_runs(m, override={3: (0, q)})
        ok, got, rep = run(capture([runs, msg_runs(other)]), exp + [other])
        if not ok:
            fails += 1
            print("FAIL quiet", q, got, rep["problems"])
    # gap between two good messages: 599 merges them (error), 600 separates
    # (a lone pulse follows the quiet: with 599 it joins m and spoils it)
    for g, exp in ((599, [other]), (600, [m, other])):
        ok, got, rep = run(capture([msg_runs(m), (0, g - 1000), [(gen.E, 40)], msg_runs(other)]), exp)
        if not ok:
            fails += 1
            print("FAIL gap", g, got, rep["problems"])
    # final quiet exactly 600 at the end of the capture
    ok, got, rep = run(samples_from_runs([(0, 100)] + msg_runs(m) + [(0, 600)]), [m])
    if not ok:
        fails += 1
        print("FAIL final quiet 600", got, rep["problems"])
    print("bounds:", "pass" if not fails else f"{fails} FAIL")
    return fails


def t_errors():
    fails = 0
    good = [0o1234]
    m = [5, 300]
    E, Wv = gen.E, gen.W
    base = msg_runs(m)

    def check(name, runs, exp=None):
        nonlocal fails
        exp = [good] if exp is None else exp
        ok, got, rep = run(capture([runs, msg_runs(good)]), exp)
        if not ok:
            fails += 1
            print("FAIL error case", name, got, rep["problems"])

    check("first burst on WEST", msg_runs(m, first_wire=Wv))
    check("X run", base[:4] + [(E | Wv, 40)] + base[5:])
    check("X inside a pulse", base[:4] + [(E, 10), (E | Wv, 5), (E, 25)] + base[5:])
    check("E next to W", base[:2] + [(E, 40), (Wv, 40)] + base[4:])
    def from_digits(ds):
        runs = []
        for k, d in enumerate(ds):
            for p in range(d + 1):
                if runs:
                    runs.append((0, 40))
                runs.append((E if k % 2 == 0 else Wv, 40))
        return runs

    def chk(ds):
        c = 0
        for d in ds:
            c = (c * 8 + d) % 61
        return [c // 8, c % 8]
    # a burst of 9 pulses that the firmware would otherwise take as digit 8
    for vd in ([8, 1, 2, 3], [1, 8, 2, 3], [1, 2, 3, 8], [0, 0, 0, 0, 1, 2, 3, 8]):
        check(f"burst of 9 in {vd}", from_digits(vd + chk(vd)))
    check("bad check digit", from_digits([0, 0, 0, 5, 0, 4, 5, 4, 5, 1]))
    check("9 bursts", from_digits([0, 0, 0, 5, 0, 4, 5, 4, 5]))
    check("no values (B = 2)", from_digits([0, 0]))
    check("B = 4", from_digits([1, 2] + chk([1, 2])))
    check("B = 8", from_digits([1, 2, 3, 4, 5, 6] + chk([1, 2, 3, 4, 5, 6])))
    for r in (61, 62, 63):
        vd = [0, 0, 0, r - 61]
        check(f"check value {r}", from_digits(vd + [r // 8, r % 8]))
    check("good from digits", from_digits([0, 0, 0, 5, 0, 4, 5, 4, 5, 0]), [m, good])
    # a cut-off message (signal ends high) after a good one
    ok, got, rep = run(samples_from_runs([(0, 100)] + msg_runs(good) + [(0, 1000)] + msg_runs(m)[:5]), [good])
    if not ok:
        fails += 1
        print("FAIL cut off (high at end)", got, rep["problems"])
    # an idle capture
    ok, got, rep = run([0] * 5000, [], nmsg=0)
    if not ok:
        fails += 1
        print("FAIL idle", got, rep["problems"])
    print("errors:", "pass" if not fails else f"{fails} FAIL")
    return fails


if __name__ == "__main__":
    what = sys.argv[1:] or ["random", "20", "corners", "bounds", "errors"]
    f = 0
    i = 0
    while i < len(what):
        w = what[i]
        if w == "random":
            f += t_random(int(what[i + 1]))
            i += 1
        elif w == "slow":
            f += t_random(int(what[i + 1]), slow=220)
            i += 1
        elif w == "corners":
            f += t_corners()
        elif w == "bounds":
            f += t_bounds()
        elif w == "errors":
            f += t_errors()
        i += 1
    print("ALL PASS" if not f else f"{f} FAILURES")
