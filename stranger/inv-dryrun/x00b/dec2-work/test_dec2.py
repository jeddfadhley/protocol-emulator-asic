"""Own sender + tests for x00b dec2.py, written from SPEC.md.  python3 test_dec2.py"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, crc8  # noqa: E402


def frame_runs(tag, data, crc_fix=0, tock_override=None, nbits=None):
    """Nominal run lengths: START low, then TICK high / TOCK low per bit."""
    h = 16 * tag + len(data)
    fb = [h] + list(data)
    fb.append(crc8(fb) ^ crc_fix)
    bits = [(b >> (7 - j)) & 1 for b in fb for j in range(8)]
    if nbits is not None:
        bits = bits[:nbits]
    runs = [240]
    for k, b in enumerate(bits):
        runs.append(80 if b else 40)
        runs.append((40, 80, 120)[k % 3] if tock_override is None or k != tock_override[0]
                    else tock_override[1])
    return runs


def render(lead, frames, gaps, scale=1.0, jitter=0, rng=None):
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
    lvl = 1
    prev = 0
    for e in e2:
        out += [lvl] * (e - prev)
        prev = e
        lvl ^= 1
    out += [lvl] * (round(total * scale) - prev)
    return out


def enc(msgs, rng=None, scale=1.0, jitter=0, gap=1000, lead=500):
    frames = [frame_runs(m["tag"], m["data"]) for m in msgs]
    return render(lead, frames, [gap] * len(frames), scale, jitter, rng)


def main():
    rng = random.Random(9)
    fails = 0

    def expect(name, samples, msgs=None, valid=True):
        nonlocal fails
        got, probs = decode(samples)
        ok = (not probs) == valid and (msgs is None or got == msgs)
        if not ok:
            fails += 1
            print("FAIL", name, got, probs)

    assert crc8(b"123456789") == 0xDA
    assert crc8([0x91, 0xA5]) == 0x46
    ex = frame_runs(9, [165])
    assert ex[1::2] == [80, 40, 40, 80, 40, 40, 40, 80, 80, 40, 80, 40, 40, 80, 40, 80,
                        40, 80, 40, 40, 40, 80, 80, 40]
    assert sum(ex) == 3520
    expect("example", enc([{"tag": 9, "data": [165]}]), [{"tag": 9, "data": [165]}])
    expect("empty", [], [])
    expect("idle", [1] * 10, [])
    expect("idle low", [0] * 10, valid=False)
    expect("ends low", enc([{"tag": 1, "data": []}]) + [0] * 240, valid=False)
    expect("short lead", enc([{"tag": 1, "data": []}], lead=1), [{"tag": 1, "data": []}])
    for size in range(0, 16):
        msgs = [{"tag": rng.randrange(16), "data": [rng.randrange(256) for _ in range(size)]}
                for _ in range(3)]
        for _ in range(30):
            sc = rng.uniform(0.95, 1.05)
            expect(f"rand n={size}", enc(msgs, rng, sc, 2, gap=rng.choice([1000, 7000])), msgs)
        expect(f"scale .95 n={size}", enc(msgs, rng, 0.95, 2), msgs)
        expect(f"scale 1.05 n={size}", enc(msgs, rng, 1.05, 2), msgs)
    expect("crc", render(100, [frame_runs(3, [1, 2], crc_fix=1)], [1000]), valid=False)
    expect("gap", enc([{"tag": 1, "data": []}] * 2, gap=800), valid=False)
    expect("gap end", enc([{"tag": 1, "data": []}], gap=800), valid=False)
    expect("seq", render(100, [frame_runs(3, [1], tock_override=(4, 120))], [1000]), valid=False)
    expect("tock timing", render(100, [frame_runs(3, [1], tock_override=(4, 100))], [1000]),
           valid=False)
    expect("start bad", render(100, [[270] + frame_runs(3, [1])[1:]], [1000]), valid=False)
    expect("too few bits", render(100, [frame_runs(3, [1], nbits=20)], [1000]), valid=False)
    base = enc([{"tag": rng.randrange(16), "data": [rng.randrange(256) for _ in range(4)]}
                for _ in range(3)])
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
