"""Strict decoder of TASK.md's normative receiver.
  check.py --gen EXPR MSGS.json        write a message file
  check.py TRACE.txt MSGS.json START END   decode a run_tx.py trace
                                       (START = setup's end, END = total clocks)
  check.py --slow N SEEDS              random model runs, every host access
                                       padded to N clocks (SPI is about 220)
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def decode(flips, end):
    assert flips and end - flips[-1] >= 250, "no flips or cut off"
    groups = []
    for i, t in enumerate(flips):
        if i == 0 or t - flips[i - 1] >= 250:
            groups.append([])
        groups[-1].append(t)
    out = []
    for g in groups:
        d = [b - a for a, b in zip(g, g[1:])]
        # stricter than the spec: exact lengths, none of the +-1 tolerance
        assert d and all(x % 5 == 0 and 40 <= x <= 80 for x in d), d
        n = [x // 5 for x in d]
        assert n[0] == 12 and n[-1] not in (8, 16), n
        bits = []
        for p, q in zip(n, n[1:]):
            if p in (8, 16):
                assert q == 12, n
            else:
                assert abs(p - q) == 1, n
                bits.append(int(q > p))
        assert len(bits) % 8 == 0 and 8 <= len(bits) <= 128, len(bits)
        out.append([int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)])
    return out, [b[0] - a[-1] for a, b in zip(groups, groups[1:])]


def flips_of(ch, start):
    f, last = [], None
    for t, v in ch:
        if last is not None and (v & 1) != last and t > start:
            f.append(t)
        last = v & 1
    return f


FAST = [0b00010101] + [0x55] * 15    # 12 11 10 9 10 9 10 ...: the least time per bit


def messages(rng):
    def pick():
        return rng.choice([rng.randrange(256), rng.randrange(256), 0, 255, 0xAA, 0x55])
    m = [[pick() for _ in range(rng.choice([1, 2, 3, 15, 16, rng.randint(1, 16)]))]
         for _ in range(rng.randint(8, 16))]
    m[0] = m[1] = FAST
    return m


def slow(n, seeds):
    sys.path[:0] = [os.path.join(HERE, "..", "..", "sw"), os.path.join(HERE, "..", "kit")]
    import txcommon
    from pemu.bench import ModelBench
    from run_tx import Recorder, _Msgs

    class Slow(ModelBench):
        async def write(self, a, v):
            await ModelBench.run(self, max(n - 1, 0))
            await super().write(a, v)

        async def read(self, a, pop=True):
            await ModelBench.run(self, max(n - 3, 0))
            return await super().read(a, pop)
    for s in range(seeds):
        ms = messages(random.Random(s))
        b = Slow()
        r = b.monitor(Recorder(b))
        A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
        prob, _ = asyncio.run(txcommon.run(b, _Msgs([8 * len(m) for m in ms], 16_000_000, 1000), A, ms))
        assert not prob, prob
        got, gaps = decode(flips_of(r.changes, txcommon.run.setup_end), b.cycles)
        assert got == ms, (s, got, ms)
        print(f"seed {s}, access {n}: {len(ms)} messages OK, min gap {min(gaps)}, {b.cycles} clocks")


if __name__ == "__main__":
    if sys.argv[1] == "--slow":
        slow(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1] == "--gen":
        with open(sys.argv[3], "w") as fh:
            json.dump([{"msg": m, "bits": 8 * len(m)} for m in eval(sys.argv[2])], fh)
    else:
        ch = [(int(a), int(v, 16)) for a, v in (ln.split() for ln in open(sys.argv[1]))]
        want = [x["msg"] for x in json.load(open(sys.argv[2]))]
        f = flips_of(ch, int(sys.argv[3]))
        got, gaps = decode(f, int(sys.argv[4]))
        print("first flips:", [t - f[0] for t in f[:12]])
        print("gaps:", min(gaps), "..", max(gaps))
        print("OK" if got == want else f"MISMATCH {got}")
        sys.exit(got != want)
