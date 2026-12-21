"""Exact limits, one hand-made burst at a time: which bursts get a reply?
    python3 boundary.py PART PARTS"""
import asyncio
import os
import random
import sys

H = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(H, "..", "..", "..")
sys.path[:0] = [os.path.join(TOP, "stranger", "kit"), os.path.join(TOP, "sw"), H]
import decode as D       # noqa: E402
import dxcommon as DX    # noqa: E402
import peer as P         # noqa: E402
import run_duplex as RD  # noqa: E402

r = random.Random(5)
cases = []                                       # (name, runs)


def req():
    return P.runs_of(P.ask_digits(r.randrange(16), [r.randrange(256) for _ in range(r.randint(1, 3))], r.randrange(3)))


for m in (464, 465, 535, 536, 700, 900, 100, 601, 640, 3000):
    cases.append((f"mark {m}", [m] + req()))
for k in range(5):
    for d in (-21, -20, 20, 21, 30):
        for par in (0, 1):
            while True:                          # a request with class k in a run of this level
                q = req()
                at = [i for i, x in enumerate(q) if x == 100 + 60 * k and i % 2 == par]
                if at:
                    break
            q[r.choice(at)] += d
            cases.append((f"class {k} {d:+} level {1 - par}", [500] + q))
for w in list(range(1, 80, 3)) + [70, 74, 75, 76, 77, 78, 79]:   # a pulse of w inside a run, both parts long enough
    for a in (5, 60, 90):
        q = req()
        i = max(range(len(q)), key=lambda j: q[j])
        rest = q[i] - a - w
        if rest > 0:
            cases.append((f"pulse {w} at {a}", [500] + q[:i] + [a, w, rest] + q[i + 1:]))
for w in (1, 2, 5, 30, 75):                      # pulses that keep the count of runs right
    q = req()
    cases.append((f"mark pulse {w}", [250, w, 250 - w] + q[:-2]))
for h in (590, 599):                             # a long high run inside the burst
    q = req()
    q[2] = h
    cases.append((f"high {h}", [500] + q))
for n in (0, 4, 8, 11, 13, 40, 44):
    q = [100 + 60 * ((i % 2) + 1) for i in range(n)]
    cases.append((f"{n} runs", [500] + q + ([] if n % 2 == 0 else [100])))


class Raw:
    done = False

    def __init__(self, bursts):
        self.v, self.n, self.i, self.on = [], -1, 0, False
        for b in bursts:
            self.v += [0] * 9000
            for j, x in enumerate(b):
                self.v += [1 - j % 2] * x
        self.v += [0] * 9000

    def start(self):
        self.on = True

    def step(self, wires):
        if not self.on or self.i >= len(self.v):
            return 0
        self.i += 1
        return self.v[self.i - 1]


part, parts = int(sys.argv[1]), int(sys.argv[2])
mine = cases[part::parts]
pe = Raw([c[1] for c in mine])
b = RD.ModelBench()
rec = b.monitor(DX.Recorder())
A = RD.load(os.path.join(H, "..", "handin.py"), "handin")
got, rep = asyncio.run(DX.run_answer(b, pe, A, {"clocks": len(pe.v), "requests": len(mine)}, [60] * len(mine)))
s = [x & 1 for x in rec.samples[rep["setup_end"]:]]
pos, bad, good, replies = 0, 0, [], 0
for name, runs in mine:                          # cut the capture into one piece per burst
    end = pos + 9000 + sum(runs)
    piece = s[pos + 8000: end + 8000]
    pos = end
    ex, prob, gaps = D.decode(piece)
    if abs(runs[0] - 500) <= 35:
        st, q, tr, _ = D.ask(runs[1:])
        want = {"good": "yes", "bad-check": "no", "malformed": None}[st]
        if st == "good":
            good.append(dict(q, **{"try": tr}))
        ok = len(ex) == 1 and ex[0]["state"] == st and (ex[0]["reply"] or {}).get("kind") == want
        prob = [p for p in prob if p != "try-order"]     # each burst is decoded alone
        ok = ok and all(p in ("malformed",) and st == "malformed" for p in prob)
        replies += want is not None
    else:
        ok = ex == [] and prob == ["stray"]
    if not ok:
        bad += 1
        print("FAIL", name, runs, ex, prob, gaps)
if got != good:
    bad += 1
    print("FAIL receive()", got, good)
print(f"part {part}: {len(mine)} bursts, {replies} replies due, {bad} failed, host {rep['problems']}")
