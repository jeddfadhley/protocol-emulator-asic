"""Own checks: a sender written from TASK.md, run through the kit's rxcommon.

    python3 test_squish.py                      all checks
    python3 test_squish.py valid FIRST LAST     one part: also streams, gaps, invalid SHARD SHARDS
    python3 test_squish.py files SEED OUT     OUT.txt, OUT.json for run_receive.py
"""
import asyncio
import json
import os
import random
import sys

H = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(H, "..", "..")
sys.path[:0] = [os.path.join(T, "sw"), os.path.join(T, "stranger", "kit")]
import rxcommon            # noqa: E402
import run_receive as rr   # noqa: E402

JIT = {"fast": lambda r: -1, "slow": lambda r: 1, "nom": lambda r: 0,
       "rand": lambda r: r.choice((-1, 0, 1)), "ext": lambda r: r.choice((-1, 1))}
GAPS = {"min": lambda r: 250, "short": lambda r: r.randint(250, 460),
        "mid": lambda r: r.randint(250, 5000)}


def lengths(msg):
    out, p = [12], 12
    for byte in msg:
        for i in range(7, -1, -1):
            p += 1 if byte >> i & 1 else -1
            out.append(p)
            if p in (8, 16):
                p = 12
                out.append(p)
    return out


def spacings(msgs, r, jit, gap):
    """Flip-to-flip distances per message; the last one is the gap after it."""
    return [[5 * n + JIT[jit](r) for n in lengths(m)] + [gap(r)] for m in msgs]


def render(sp, idle, first):
    v, out = idle, [idle] * first
    for m in sp:
        for d in m:
            v ^= 1
            out += [v] * d
    return [x << 16 for x in out]


def play(samples, k, w, slow=0):
    A = rxcommon.load(os.path.join(H, "handin.py"), "handin")
    b = rr.SlowBench(slow) if slow else rr.ModelBench()
    return asyncio.run(rxcommon.run(b, samples, 1 << 16, A, k, 4 * w + 64, w + 16, 1000))


def rmsg(r):
    n = r.choice((1, 1, 2, 3, 8, 15, 16, r.randint(1, 16)))
    s = r.randrange(8)
    if s < 4:
        return [r.randrange(256) for _ in range(n)]
    if r.random() < .5:
        return [(0, 255, 0x55, 0xAA)[s - 4]] * n
    return [r.choice((0, 255, 0x55, 0xAA, 0x2A, 0xF0)) for _ in range(n)]


def weight(msgs):
    return sum(len(m) + 4 for m in msgs)


def valid(first, last):
    fails, worst = 0, 0
    for c in range(first, last):
        r = random.Random(c)
        jit = list(JIT)[c % 5]
        gap = list(GAPS)[c // 5 % 3]
        slow = (0, 220)[c // 15 % 2]
        msgs = [rmsg(r) for _ in range(r.randint(8, 16))]
        s = render(spacings(msgs, r, jit, GAPS[gap]), r.randrange(2), r.randint(1, 600))
        got, rep = play(s, len(msgs), weight(msgs), slow)
        worst = max(worst, rep["reads"] / rep["read_limit"])
        if got != msgs or rep["problems"]:
            fails += 1
            print("FAIL", c, jit, gap, slow, rep["problems"], rxcommon.matched(got or [], msgs), len(msgs))
    print(f"valid captures: {last - first - fails}/{last - first}; most reads used {worst:.0%} of the limit")


def streams():
    """The densest word streams, with a slow host."""
    for name, msgs in (("55", [[0x55] * 16] * 16), ("AA", [[0xAA] * 16] * 16),
                       ("one byte 0", [[0]] * 16), ("FF", [[255] * 16] * 16),
                       ("hover at 9-10", [[0b00010101] + [0x55] * 15] * 16),
                       ("one byte, dense", [[0b00010101]] * 16)):
        s = render(spacings(msgs, random, "fast", GAPS["min"]), 0, 5)
        got, rep = play(s, 16, weight(msgs), 220)
        print("stream", name, "ok" if got == msgs and not rep["problems"] else ("FAIL", rep),
              rep["reads"], "of", rep["read_limit"], "reads")


def gaps():
    r = random.Random(1)
    for g in (65535, 65536 + 20, 65536 + 55, 65536 + 60, 65536 + 65, 65536 + 100, 65536 + 249):
        msgs = [[1, 2, 3, 4] * 4, [0xF0], [9]]
        got, rep = play(render(spacings(msgs, r, "rand", lambda _: g), 1, 5), 3, 200)
        print("gap", g, "ok" if got == msgs else ("FAIL", got))
    bad = 0
    for g in range(250, 700):
        msgs = [[0xF0], [180]]
        got, rep = play(render(spacings(msgs, r, "rand", lambda _: g), g & 1, 5), 2, 100)
        bad += got != msgs
    print("gap sweep 250..699: failures", bad)


def reference(sp):
    """TASK.md's receiver for one message's spacings: the bytes, or None."""
    n = []
    for d in sp:
        k = (d + 2) // 5
        if not 8 <= k <= 16 or abs(d - 5 * k) > 1:
            return None
        n.append(k)
    if not n or n[0] != 12 or n[-1] in (8, 16):
        return None
    bits = []
    for p, q in zip(n, n[1:]):
        if p in (8, 16):
            if q != 12:
                return None
        elif abs(p - q) != 1:
            return None
        else:
            bits.append(int(q > p))
    if len(bits) % 8 or not 8 <= len(bits) <= 128:
        return None
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


def invalid(shard, shards):
    """One wrong spacing or a wrong ending costs exactly that message."""
    base, good = [5 * x for x in lengths([240, 180])], [7, 1]
    tries = []
    for at in range(len(base)):
        for d in list(range(20, 112, 1 if at < 13 else 5)) + [130, 170, 200, 240, 247, 248, 249]:
            tries.append(base[:at] + [d] + base[at + 1:])
    many = lengths([0x55] * 16)
    for ls in ([], [12], lengths([240])[:-1], lengths([240])[:-2], lengths([5]) + [13],
               many + [13, 12, 13, 12, 13, 12, 13, 12]):
        tries.append([5 * x for x in ls])
    tries = tries[shard::shards]
    bad = rejected = 0
    for i, t in enumerate(tries):
        want = [m for m in (reference(t), good) if m]
        rejected += len(want) == 1
        sp = [t + [400], [5 * x for x in lengths(good)] + [400]]
        # room for one message more: a spacing of 150..249 ends one early
        got, rep = play(render(sp, i & 1, 5), 3, 100)
        if got != want:
            bad += 1
            print("MISMATCH", t, got, want)
    print(f"altered messages: {len(tries) - bad}/{len(tries)} as the spec's receiver "
          f"({rejected} of them to be rejected)")


if __name__ == "__main__":
    if sys.argv[1:2] == ["files"]:
        r = random.Random(int(sys.argv[2]))
        msgs = [rmsg(r) for _ in range(16)]
        s = render(spacings(msgs, r, "rand", GAPS["mid"]), 1, 100)
        with open(sys.argv[3] + ".txt", "w") as f:
            for i, v in enumerate(s):
                if not i or v != s[i - 1]:
                    f.write(f"{i} {v:x}\n")
            f.write(f"{len(s)} {s[-1]:x}\n")
        with open(sys.argv[3] + ".json", "w") as f:
            json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], f)
    else:
        assert lengths([240]) == [12, 13, 14, 15, 16, 12, 11, 10, 9, 8, 12]
        assert lengths([180]) == [12, 13, 12, 13, 14, 13, 14, 13, 12]
        part = sys.argv[1] if sys.argv[1:] else "all"
        nums = [int(v) for v in sys.argv[2:4]]
        if part in ("valid", "all"):
            valid(*(nums or (0, 90)))
        if part in ("streams", "all"):
            streams()
        if part in ("gaps", "all"):
            gaps()
        if part in ("invalid", "all"):
            invalid(*(nums or (0, 1)))
