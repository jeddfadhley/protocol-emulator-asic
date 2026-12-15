"""Own sender + tests for f12a dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode  # noqa: E402

NOM = [50, 75, 100, 125]


def frame_lengths(msg):
    n = len(msg)
    digits = [n - 1]
    for v in msg:
        digits += [(v >> (14 - 2 * k)) & 3 for k in range(8)]
    s = 0
    for d in digits:
        s = (5 * s + d + 1) % 256
    digits += [(s >> (6 - 2 * k)) & 3 for k in range(4)]
    return [300] + [NOM[d] for d in digits] + [175], digits


def send(msgs, lead=200, gap=600, scale=1.0, jitter=0, rng=None, gaps=None):
    runs = [lead]
    for i, m in enumerate(msgs):
        fl, _ = frame_lengths(m)
        runs += fl
        runs.append(gaps[i] if gaps else gap)
    # edges at cumulative positions, scaled, jittered
    edges = []
    t = 0
    for r in runs[:-1]:
        t += r
        edges.append(t)
    total = sum(runs)
    edges = [round(e * scale) + (rng.randint(-jitter, jitter) if jitter else 0) for e in edges]
    total = round(total * scale)
    out = []
    pos = 0
    lvl = 0
    for e in edges:
        out += [lvl] * (e - pos)
        pos = e
        lvl ^= 1
    out += [lvl] * (total - pos)
    return out


def from_runs(runs):
    out, lvl = [], 0
    for r in runs:
        out += [lvl] * r
        lvl ^= 1
    return out


def main():
    rng = random.Random(7)
    fails = 0

    def expect(name, s, msgs=None, valid=True):
        nonlocal fails
        m, p = decode(s)
        ok = (not p) == valid and (msgs is None or m == msgs)
        if not ok:
            fails += 1
            print("FAIL", name, m[:3], p[:3])

    fl, digits = frame_lengths([513])
    assert digits == [0, 0, 0, 0, 2, 0, 0, 0, 1, 0, 3, 3, 0], digits
    expect("example", send([[513]]), [[513]])
    for it in range(2000):
        msgs = [[rng.randrange(65536) for _ in range(rng.randint(1, 4))]
                for _ in range(rng.randint(1, 5))]
        sc = rng.uniform(0.97, 1.03)
        expect(f"rand{it}", send(msgs, scale=sc, jitter=2, rng=rng, gap=1000), msgs)
    # window edges
    base = [100] + frame_lengths([513])[0]
    for k in range(1, len(base)):
        for d in (-1, 1):
            r = list(base)
            nom = r[k]
            lo, hi = {50: (38, 62), 75: (63, 87), 100: (88, 112), 125: (113, 137),
                      300: (270, 330), 175: (155, 195)}[nom]
            for v, good in ((lo, True), (hi, True)):
                r[k] = v
                expect(f"edge{k}={v}", from_runs(r + [500]), [[513]], good)
            if nom in (300, 175, 50, 125):
                for v in (lo - 1, hi + 1):
                    r[k] = v
                    expect(f"bad{k}={v}", from_runs(r + [500]), valid=False)
    expect("gap499", from_runs(base + [499]), valid=False)
    expect("gap499mid", from_runs(base + [499] + frame_lengths([1])[0] + [600]), valid=False)
    expect("empty", [], [], True)
    expect("idle", [0] * 1000, [], True)
    expect("starts1", [1] + send([[1]]), valid=False)
    expect("ends1", send([[1]]) + [1] * 5, valid=False)
    expect("cut", send([[1, 2]])[:-700], valid=False)
    expect("cut2", send([[1, 2]])[:-600 - 175 - 10], valid=False)
    # bad check
    r = list(base)
    r[-2] = 50 if r[-2] != 50 else 75
    expect("badcheck", from_runs(r + [600]), valid=False)
    # mixed-other-bits
    s = [v | 6 for v in send([[9, 8]])]
    expect("otherbits", s, [[9, 8]])
    print("fails:", fails)
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
