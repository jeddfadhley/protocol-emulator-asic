"""Own test for the SEESAW receiver (not used by handin.py): a sender and an
independent decoder of the spec, both written from TASK.md, and a driver.

    python3 stranger/f07b/check.py            many captures, model, fast and slow host
    python3 stranger/f07b/check.py --shard I/N   part I of N of them (run the parts in parallel)
    python3 stranger/f07b/check.py --files    also writes signal.txt / msgs.json for
                                              run_receive.py and pio_check.py
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "..", "kit")
sys.path[:0] = [os.path.join(HERE, "..", "..", "sw"), KIT, HERE]
sys.dont_write_bytecode = True
import pio_rule                       # noqa: E402
import run_receive                    # noqa: E402
import rxcommon                       # noqa: E402
from crcconst import direct           # noqa: E402


def frame_wires(digits, level):
    """The wire of every edge of a frame; `level` starts and must end at 0,0."""
    wires, w = [], 0
    for d in digits:
        wires += [w] * (d + 1)
        level[w] ^= (d + 1) & 1
        w ^= 1
    for _ in range(2):
        n = 5 if level[w] else 6
        wires += [w] * n
        level[w] ^= n & 1
        w ^= 1
    assert level == [0, 0]
    return wires


def digits_of(msg, badcrc=0):
    c = direct([msg["tag"]] + msg["data"]) ^ badcrc
    ds = [msg["tag"] >> 2, msg["tag"] & 3]
    for b in msg["data"] + [c]:
        ds += [b >> s & 3 for s in (6, 4, 2, 0)]
    return ds


def play(frames, rng, rate, jitter, gap, tail, period=50):
    """[(time, wire)] and total length.  gap() gives the nominal silences."""
    t, edges = 300.0, []
    for wires in frames:
        for w in wires:
            j = {"rand": rng.choice([-2, -1, 0, 1, 2]), "ends": rng.choice([-2, 2]),
                 "alt": 2 if len(edges) & 1 else -2, "none": 0}[jitter]
            edges.append((round(t * rate) + j, w))
            t += period
        t += gap() - period
    return edges, edges[-1][0] + tail


def samples_of(edges, total):
    out, v, t0 = [], 0, 0
    for t, w in edges:
        out += [v << 16] * (t - t0)
        v, t0 = v ^ 1 << w, t
    return out + [v << 16] * (total - t0)


def decode(samples):
    """TASK.md's receiver procedure for a capture; bad frames give nothing."""
    edges = [(t, w) for t in range(1, len(samples)) for w in (0, 1)
             if (samples[t] ^ samples[t - 1]) >> (16 + w) & 1]
    frames = []
    for i, (t, w) in enumerate(edges):
        if i:
            d = t - edges[i - 1][0]
            assert d >= 30 and not 151 <= d <= 499, d
        if not i or d > 150:
            frames.append([])
        frames[-1].append(w)
    out = []
    for f in frames:
        bursts = []
        for w in f:
            if bursts and bursts[-1][0] == w:
                bursts[-1][1] += 1
            else:
                bursts.append([w, 1])
        ds = [n - 1 for _, n in bursts]
        j = next((i for i, d in enumerate(ds) if d >= 4), None)
        if j is None or j + 2 != len(ds) or max(ds[j:]) > 5 or f[0] or not 6 <= j <= 62 or (j - 2) % 4:
            continue
        v = 0
        for d in ds[:j]:
            v = v * 4 + d
        by = list(v.to_bytes((j + 2) // 4, "big"))
        if direct(by[:-1]) == by[-1]:
            out.append({"tag": by[0], "data": by[1:-1]})
    return out


def messages(rng, kind, n):
    out = []
    for i in range(n):
        size = {"empty": 0, "full": 14}.get(kind, rng.choice([0, 1, 14, rng.randint(0, 14)]))
        fill = rng.choice(["r", "r", "0", "f", "5"]) if kind not in ("zero", "ff") else {"zero": "0", "ff": "f"}[kind]
        size = 14 if kind in ("zero", "ff") else size
        out.append({"tag": {"0": 0, "f": 15}.get(fill, rng.randint(0, 15)),
                    "data": [{"r": rng.randint(0, 255), "0": 0, "f": 255, "5": 0x55}[fill] for _ in range(size)]})
    return out


class Peak:
    # highest level of engine 1 RX FIFO, and clocks it was stalled while full
    def __init__(self, core):
        self.e, self.level, self.full = core.engines[1], 0, 0

    def step(self, wires):
        n = len(self.e.rxf)
        self.level = max(self.level, n)
        self.full += n == 4


def judge(samples, msgs, slow):
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = run_receive.SlowBench(slow) if slow else run_receive.ModelBench()
    peak = b.monitor(Peak(b.core))
    rule = pio_rule.attach(b)
    w = rxcommon.words(type("H", (), {"payload_bits": staticmethod(lambda m: 4 + 8 * len(m["data"]))}), msgs)
    got, rep = asyncio.run(rxcommon.run(b, samples, 3 << 16, A, len(msgs), 4 * w + 64, w + 16, 1000))
    return got == msgs, got, rep, rule, peak


def main():
    rng = random.Random(7)
    bad = n = idx = 0
    part, parts = map(int, sys.argv[sys.argv.index("--shard") + 1].split("/")) if "--shard" in sys.argv else (0, 1)
    rng.seed(7 + part)
    worst = 0.0

    def one(name, msgs, frames, slow, *a, inside=True, **k):
        nonlocal bad, n, worst, idx
        idx += 1
        if idx % parts != part:
            return None
        edges, total = play(frames, rng, *a, **k)
        s = samples_of(edges, total)
        assert decode(s) == msgs, "generator and decoder disagree"
        ok, got, rep, rule, peak = judge(s, msgs, slow)
        ok = ok and not rule.uses and not (inside and rep["problems"])
        n += 1
        bad += not ok
        if inside:
            worst = max(worst, rep["reads"] / rep["read_limit"])
        print("ok  " if ok else "FAIL", name, f"slow={slow} msgs={len(msgs)}",
              f"reads {rep['reads']}/{rep['read_limit']} fifo peak {peak.level}, full {peak.full} clocks", "" if ok else (rep["problems"], rule.uses, got, msgs), flush=True)
        return s

    def good(kind, k, slow, rate, jit, gap, tail=1, period=50):
        ms = messages(rng, kind, k)
        return ms, one(f"{kind} rate={rate} jitter={jit} gap={gap} period={period}", ms,
                       [frame_wires(digits_of(m), [0, 0]) for m in ms], slow, rate, jit,
                       (lambda: rng.randint(*gap)), tail, period, inside=period == 50)

    ms, s = good("mix", 12, 0, 1.0, "rand", (1000, 2500))
    if "--files" in sys.argv and s:
        with open(os.path.join(HERE, "signal.txt"), "w") as f:
            last = None
            for t, v in enumerate(s):
                if v != last:
                    f.write(f"{t} {v:x}\n")
                last = v
            f.write(f"{len(s)} {last:x}\n")
        with open(os.path.join(HERE, "msgs.json"), "w") as f:
            json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in ms], f)
    for slow in (0, 204, 220):
        for rate in (0.97, 1.0, 1.03):
            for jit in ("rand", "ends", "alt"):
                good("mix", rng.randint(8, 16), slow, rate, jit, (1000, 2500))
            for kind in ("zero", "ff", "empty", "full"):
                good(kind, 16 if kind == "empty" else 8, slow, rate, "ends", (1000, 1000))
        good("full", 8, slow, 1.03, "ends", (2500, 2500))
        good("empty", 16, slow, 1.03, "ends", (2500, 2500))
        good("ff", 16, slow, 1.03, "ends", (2500, 2500))
    # outside what the sender may do, inside what TASK.md's receiver accepts
    for period, gap in ((45, 600), (100, 500), (146, 500)):
        good("mix", 8, 0, 1.0, "ends", (gap + 4, gap + 4), period=period)
    # bad frames between good ones must vanish: wrong C, wrong length, cut off
    for i in range(12):
        ms = messages(rng, "mix", 9)
        fs = [frame_wires(digits_of(m), [0, 0]) for m in ms]
        m = messages(rng, "mix", 1)[0]
        k = rng.randint(1, 255)
        fs.insert(3, frame_wires(digits_of(m, k), [0, 0]))
        fs.insert(6, frame_wires(digits_of(m)[:-1 - i % 3], [0, 0]))
        one("with bad frames", ms, fs, 0, 1.0, "rand", lambda: rng.randint(1000, 2500), 1, inside=False)
    print(f"{n} captures, {bad} failed; most reads {worst:.0%} of the limit")
    return bad


if __name__ == "__main__":
    sys.exit(main())
