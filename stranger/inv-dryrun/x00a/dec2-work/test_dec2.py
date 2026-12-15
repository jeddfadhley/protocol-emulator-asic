"""Own sender + tests for x00a dec2.py, written from SPEC.md.  python3 test_dec2.py"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, _check  # noqa: E402

TRIT = (50, 75, 100)


def digits_of(msg):
    n = len(msg)
    bits = 0
    for b in msg:
        bits = (bits << 8) | b
    m = -(-8 * n // 3)
    pad = 3 * m - 8 * n
    bits <<= pad
    return [(bits >> (3 * (m - 1 - k))) & 7 for k in range(m)]


def frame_runs(digs):
    """Nominal run lengths of a frame: SYNC high, then low/high pairs."""
    runs = [200]
    for d in digs:
        runs += [TRIT[d // 3], TRIT[d % 3]]
    return runs + [100, 100]


def frame_for(msg, bad_check=False):
    d = digits_of(msg)
    c1, c2 = _check(d)
    if bad_check:
        c2 = (c2 + 1) % 8
    return d + [c1, c2]


def render(lead, frames, gaps, scale=1.0, jitter=0, rng=None):
    """Edges at nominal times * scale, each displaced by up to `jitter`."""
    edges = []
    t = lead
    for fr, gap in zip(frames, gaps):
        for r in fr:
            edges.append(t)
            t += r
        edges.append(t)
        t += gap
    total = t
    e2 = [round(e * scale) + (rng.randint(-jitter, jitter) if jitter else 0) for e in edges]
    out = []
    lvl = 0
    prev = 0
    for e in e2:
        out += [lvl] * (e - prev)
        prev = e
        lvl ^= 1
    out += [lvl] * (round(total * scale) - prev)
    return out


def enc(msgs, rng=None, scale=1.0, jitter=0, gap=1000, lead=500):
    frames = [frame_runs(frame_for(m)) for m in msgs]
    return render(lead, frames, [gap] * len(frames), scale, jitter, rng)


def main():
    rng = random.Random(7)
    fails = 0

    def expect(name, samples, msgs=None, valid=True):
        nonlocal fails
        got, probs = decode(samples)
        ok = (not probs) == valid and (msgs is None or got == msgs)
        if not ok:
            fails += 1
            print("FAIL", name, got, probs)

    # worked example
    assert digits_of([0xA5, 0x3C]) == [5, 1, 2, 3, 6, 0]
    assert _check([5, 1, 2, 3, 6, 0]) == (1, 0)
    ex = frame_runs(frame_for([165, 60]))
    assert ex == [200, 75, 100, 50, 75, 50, 100, 75, 50, 100, 50, 50, 50, 50, 75, 50, 50, 100, 100]
    expect("example", enc([[165, 60]]), [[165, 60]])
    expect("empty", [], [])
    expect("idle", [0] * 10, [])
    expect("idle short lead + frame", enc([[1]], lead=1), [[1]])
    expect("idle high", [1] * 10, valid=False)
    expect("ends high", enc([[1]]) + [1] * 200, valid=False)
    for size in range(1, 17):
        msgs = [[rng.randrange(256) for _ in range(size)] for _ in range(3)]
        for _ in range(30):
            sc = rng.uniform(0.95, 1.05)
            expect(f"rand n={size} sc={sc:.3f}", enc(msgs, rng, sc, 2, gap=rng.choice([1000, 5000])),
                   msgs)
        expect(f"edge scale 0.95 n={size}", enc(msgs, rng, 0.95, 2), msgs)
        expect(f"edge scale 1.05 n={size}", enc(msgs, rng, 1.05, 2), msgs)
    # errors
    expect("bad check", render(100, [frame_runs(frame_for([7, 8], True))], [1000]), valid=False)
    expect("gap short", enc([[1], [2]], gap=800), valid=False)
    expect("gap short at end", enc([[1]], gap=800), valid=False)
    expect("too few digits", render(100, [frame_runs([3])], [1000]), valid=False)
    expect("bad m", render(100, [frame_runs([1, 2, 3, 4] + list(_check([1, 2, 3, 4])))], [1000]),
           valid=False)
    d = [0, 0, 1]  # m=3, pad bit 1 set
    expect("pad", render(100, [frame_runs(d + list(_check(d)))], [1000]), valid=False)
    d = [0, 0, 0]
    expect("pad ok", render(100, [frame_runs(d + list(_check(d)))], [1000]), [[0]])
    expect("sync bad", render(100, [[230] + frame_runs(frame_for([5]))[1:]], [1000]), valid=False)
    expect("trit gap 62", render(100, [[200, 62] + frame_runs(frame_for([5]))[2:]], [1000]),
           valid=False)
    # mechanical damage: must not raise, mostly invalid
    base = enc([[rng.randrange(256) for _ in range(5)] for _ in range(3)])
    nvalid = 0
    for trial in range(2000):
        s = list(base)
        kind = trial % 5
        if kind == 0:
            s = s[: rng.randrange(len(s))]
        elif kind == 1:
            p = rng.randrange(len(s) - 30)
            s[p:p + 30] = [s[p]] * 30
        elif kind == 2:
            p = rng.randrange(len(s))
            s[p:p] = [s[p]] * rng.randrange(1, 60)
        elif kind == 3:
            sc = rng.uniform(0.7, 1.3)
            s = [s[int(i / sc)] for i in range(int(len(s) * sc))]
        else:
            s = [x ^ 1 for x in s]
        msgs, probs = decode(s)
        nvalid += not probs
    print(f"damage: {nvalid}/2000 still valid")
    print("garbage:", decode([None, "x"]), decode([2, 3, -1, 0]))
    print("ALL OK" if not fails else f"{fails} FAILURES")


if __name__ == "__main__":
    main()
