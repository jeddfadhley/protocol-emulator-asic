"""Own sender + tests for f04a dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, crc8  # noqa: E402

U = 50


def frame_units(payload):
    """Run lengths in units (first is high)."""
    by = list(payload) + [crc8(payload)]
    runs = [4, 4]
    for b in by:
        for sh in (6, 4, 2, 0):
            v = (b >> sh) & 3
            runs.append(v + 1)
            if v == 3:
                runs.append(1)
    runs += [4, 4]
    if len(runs) % 2 == 0:      # second closing run is low
        runs.append(1)
    return runs


def send(msgs, rng=None, rate=1.0, jitter=0, idle_us=(20, 40)):
    """Samples. Edges at nominal times * rate + jitter."""
    rng = rng or random.Random(0)
    edges = []     # (time in samples, level after)
    t = rng.uniform(*idle_us) * U
    for m in msgs:
        for k, r in enumerate(frame_units(m)):
            edges.append((t, 1 - (k % 2)))
            t += r * U
        edges.append((t, 0))
        t += rng.uniform(*idle_us) * U
    end = t
    out = []
    pos = 0
    lvl = 0
    for et, l in edges:
        e = int(round(et * rate)) + (rng.randint(-jitter, jitter) if jitter else 0)
        e = max(e, pos)
        out += [lvl] * (e - pos)
        pos = e
        lvl = l
    out += [lvl] * (int(round(end * rate)) - pos)
    return out


def from_runs(lens, lead=1000, trail=1000):
    s = [0] * lead
    lvl = 1
    for n in lens:
        s += [lvl] * n
        lvl ^= 1
    s += [0] * trail if lvl == 1 else [0] * trail
    return s


def main():
    fails = 0

    def chk(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    chk("crc F2", crc8([0xF2]) == 0x86)
    chk("crc 123", crc8([1, 2, 3]) == 0x82)
    # spec example edges
    us = [30, 34, 38, 42, 43, 47, 48, 49, 52, 55, 56, 58, 61, 65, 69, 70]
    s = []
    lvl = 0
    pos = 0
    for t in us:
        s += [lvl] * (t * U - pos)
        pos = t * U
        lvl ^= 1
    s += [0] * 1500
    m, p = decode(s)
    chk(f"example {m} {p}", m == [[242]] and not p)
    chk("units", frame_units([242]) == [4, 4, 4, 1, 4, 1, 1, 3, 3, 1, 2, 3, 4, 4, 1])

    rng = random.Random(1)
    for it in range(3000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))]
                for _ in range(rng.randint(1, 4))]
        rate = rng.uniform(0.97, 1.03)
        s = send(msgs, rng, rate=rate, jitter=2)
        m, p = decode(s)
        if m != msgs or p:
            chk(f"valid rt {it} rate {rate} {p}", False)
            break
        # extreme rates
    for rate in (0.97, 1.03):
        for it in range(300):
            msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))]]
            s = send(msgs, rng, rate=rate, jitter=2)
            m, p = decode(s)
            chk(f"rate {rate} {p}", m == msgs and not p)
    # idle exactly 600 / 599 after frame when not the last run
    base = frame_units([1, 2, 3])
    lens = [n * U for n in base]
    m, p = decode(from_runs(lens + [600] + lens))
    chk(f"idle 600 {p}", m == [[1, 2, 3]] * 2 and not p)
    m, p = decode(from_runs(lens + [599] + lens))
    chk(f"idle 599 {p}", p)
    # trailing short idle is ok
    m, p = decode(from_runs(lens, trail=3))
    chk(f"short last idle {p}", m == [[1, 2, 3]] and not p)
    # starting low with short first run ok
    m, p = decode(from_runs(lens, lead=1))
    chk(f"short lead {p}", m == [[1, 2, 3]] and not p)
    # class boundaries
    for lo, hi, u in ((43, 57, 1), (91, 109, 2), (139, 161, 3), (187, 213, 4)):
        for n, ok in ((lo, True), (hi, True), (lo - 1, False), (hi + 1, False)):
            for idx in range(len(base)):
                if base[idx] != u:
                    continue
                l2 = list(lens)
                l2[idx] = n
                m, p = decode(from_runs(l2))
                chk(f"bound {u}U n={n} idx={idx} {p}", (not p) == ok)
    # missing tail / tail wrong
    m, p = decode(from_runs(lens[:-1]))
    chk("no tail", p)
    l2 = list(lens)
    l2[-1] = 100
    chk("tail 2U", decode(from_runs(l2))[1])
    # starts high / ends high
    s = from_runs(lens)
    chk("starts high", decode([1] * 10 + s)[1])
    chk("ends high", decode(s + [1] * 10)[1])
    # damage: cut short, drop/add pulses, stretch, ensure no raise & mostly invalid
    nvalid = 0
    for it in range(3000):
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))]
                for _ in range(rng.randint(1, 3))]
        s = send(msgs, rng, rate=rng.uniform(0.97, 1.03), jitter=2)
        kind = it % 5
        if kind == 0:
            s = s[:rng.randrange(1, len(s))]
        elif kind == 1:
            i = rng.randrange(len(s) - 30)
            for j in range(i, i + rng.randint(1, 30)):
                s[j] ^= 1
        elif kind == 2:
            i = rng.randrange(len(s))
            s = s[:i] + [s[i]] * rng.randint(5, 80) + s[i:]
        elif kind == 3:
            sc = rng.choice([0.9, 0.95, 1.06, 1.1])
            s = [s[int(k / sc)] for k in range(int(len(s) * sc))]
        else:
            s = [x * 3 for x in s]
        m, p = decode(s)
        if not p and m != msgs:
            nvalid += 1
            print("damaged but valid with different msgs:", kind, msgs, m)
    print("damaged-valid-different:", nvalid)
    print("FAILS:", fails)


if __name__ == "__main__":
    main()
