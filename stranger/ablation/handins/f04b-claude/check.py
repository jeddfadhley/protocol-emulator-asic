"""Strict decoder written from TASK.md + edge statistics.
  check.py gen SEED OUT.json [N]      make messages
  check.py dec TRACE MSGS.json START  decode a run_tx.py trace
  check.py slow MSGS.json [A]         run with A (220) clocks per host access, decode
  check.py example TRACE START        compare the first 36 states with TASK.md's example"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")


def decode(ch, start):
    cur, edges = None, []
    for n, v in ch:
        w = v & 3
        if n <= start:
            cur = w
            continue
        if not edges:
            assert cur == 3, "not idle at the start"
        if w != cur:
            assert (w ^ cur) != 3, f"both wires change at {n}"
            a, b = cur & 1, cur >> 1
            achg = (w ^ cur) == 1
            edges.append((n, (a == b) == achg, cur, w))
            cur = w
    assert cur == 3, "not idle at the end"
    frames, sp, gaps = [], set(), []
    for i, e in enumerate(edges):
        d = e[0] - (edges[i - 1][0] if i else start)
        if i == 0 or d >= 500:
            frames.append([])
            gaps.append(d)
        else:
            assert 43 <= d <= 57, f"spacing {d} at {e[0]}"
            sp.add(d)
        frames[-1].append(e)
    assert not gaps or min(gaps) >= 1500, f"gap {min(gaps)}"
    out, parks = [], set()
    for f in frames:
        assert f[0][2] == 3 and f[-1][3] == 3
        s = "".join("F" if e[1] else "R" for e in f)
        assert s[:4] == "FFFF"
        i = j = s.index("RRRR", 4)
        while j < len(s) and s[j] == "R":
            j += 1
        assert set(s[j:]) <= {"F"} and len(s) - j <= 3
        parks.add(len(s) - j)
        bits, z, k, body = [], 0, 0, s[4:j - 4]
        while k < len(body):
            b = body[k] == "F"
            bits.append(int(b))
            z = 0 if b else z + 1
            k += 1
            if z == 3:
                assert k < len(body) and body[k] == "F", "stuffed F missing"
                k += 1
                z = 0
        assert len(bits) % 8 == 0 and len(bits) >= 16
        by = [sum(bits[q + t] << t for t in range(8)) for q in range(0, len(bits), 8)]
        c = 0
        for x in by[:-1]:
            c = (((c << 1 | c >> 7) & 255) + x) & 255
        assert c == by[-1] and by[0] & 15 == len(by) - 2
        out.append({"addr": by[0] >> 4, "data": by[1:-1]})
    return out, (f"{len(edges)} edges, spacings {sorted(sp)}, "
                 f"min gap {min(gaps, default=None)}, parkings {sorted(parks)}")


def verdict(got, want):
    ok = got[0] == want
    print("DECODE OK" if ok else "DECODE MISMATCH", len(want), "messages;", got[1])
    return 0 if ok else 1


def main():
    c, a = sys.argv[1], sys.argv[2:]
    if c == "gen":
        r = random.Random(int(a[0]))
        m = []
        for i in range(int(a[2]) if len(a) > 2 else 16):
            n = [0, 15, 1][i] if i < 3 else r.randint(0, 15)
            pool = r.choice([range(256), [0], [255], [0, 1, 128, 8, 16, 255]])
            m.append({"addr": 0 if i in (0, 1) else r.randrange(16),
                      "data": [r.choice(pool) for _ in range(n)]})
        with open(a[1], "w") as f:
            json.dump([{"msg": x, "bits": 4 + 8 * len(x["data"])} for x in m], f)
        return 0
    if c in ("dec", "example"):
        ch = [(int(x), int(y, 16)) for x, y in (ln.split() for ln in open(a[0]))]
        if c == "example":
            want = ("01 00 10 11 01 11 10 00 10 11 10 11 10 00 01 00 01 11 10 11 10 00 10 "
                    "00 10 00 01 11 01 00 01 11 10 00 01 11").split()
            got = [f"{v & 1}{v >> 1 & 1}" for n, v in ch if n > int(a[1])]
            print("EXAMPLE", "OK" if got == want else ("BAD", got))
            return got != want
        return verdict(decode(ch, int(a[2])), [x["msg"] for x in json.load(open(a[1]))])
    if c == "slow":
        sys.path[:0] = [os.path.join(TOP, "sw"), os.path.join(TOP, "stranger", "kit")]
        import run_tx as R
        import txcommon as T
        from pemu.bench import ModelBench
        acc = int(a[1]) if len(a) > 1 else 220

        class Slow(ModelBench):     # each access takes acc clocks, landing at its end
            async def write(self, addr, value):
                await ModelBench.run(self, acc - 1)
                await super().write(addr, value)

            async def read(self, addr, pop=True):
                await ModelBench.run(self, acc - 3)
                return await super().read(addr, pop)
        items = json.load(open(a[0]))
        msgs = [x["msg"] for x in items]
        b = Slow()
        rec = b.monitor(R.Recorder(b))
        pr, _ = asyncio.run(T.run(b, R._Msgs([x["bits"] for x in items], 16_000_000, 100_000),
                                  T.load(os.path.join(HERE, "handin.py"), "handin"), msgs))
        print(f"{acc} clocks/access: problems {pr}, {b.cycles} clocks;", end=" ")
        return verdict(decode(rec.changes, T.run.setup_end), msgs) or bool(pr)
    sys.exit(__doc__)


sys.exit(main())
