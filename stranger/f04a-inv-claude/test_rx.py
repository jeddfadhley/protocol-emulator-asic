"""Batch tests for the f04a hand-in on the model (development tool).

    python3 stranger/f04a/test_rx.py random N      # N random captures (rates, jitter, corners)
    python3 stranger/f04a/test_rx.py bounds        # class windows / idle / errors, exact lengths
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(TOP, "sw"))
sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
sys.path.insert(0, HERE)
import rxcommon                                  # noqa: E402
import gen_signal as G                           # noqa: E402
from pemu.bench import ModelBench                # noqa: E402

A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")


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


def samples_of(changes, total):
    out = []
    for (c0, v), (c1, _) in zip(changes, changes[1:] + [(total, 0)]):
        out.extend([v] * (c1 - c0))
    return out


def play(changes, total, msgs, slow=0):
    s = samples_of(changes, total)
    w = sum(len(m) + 4 for m in msgs)
    b = SlowBench(slow) if slow else ModelBench()
    got, rep = asyncio.run(rxcommon.run(b, s, 1 << 16, A, len(msgs), 4 * w + 64, w + 16, 1000))
    return got, rep, A.last_words


def runs_signal(frames, lead=1500, gap=1200, tail=1500):
    """frames: lists of run lengths in samples (first high); returns changes, total."""
    changes, t, lvl = [(0, 0)], lead, 0
    for i, runs in enumerate(frames):
        if i:
            t += gap
        for r in runs:
            lvl ^= 1
            changes.append((t, lvl << 16))
            t += r
        if lvl:
            lvl = 0
            changes.append((t, 0))
    return changes, t + tail


def nominal_runs(msg, unit=50):
    return [u * unit for u in G.frame_units(msg)]


def random_tests(n):
    bad = 0
    for seed in range(n):
        rng = random.Random(seed)
        msgs = G.random_msgs(rng, rng.randint(8, 16))
        corner = seed % 4
        rate = {0: None, 1: 0.97, 2: 1.03, 3: None}[corner]
        gap = 20.0 if seed % 3 == 0 else None
        changes, total = G.build(msgs, rng, rate, 2, gap)
        slow = 220 if seed % 5 == 0 else 0
        got, rep, _ = play(changes, total, msgs, slow)
        ok = got == msgs and not rep["problems"]
        bad += not ok
        print(f"seed {seed} rate {rate} slow {slow}: {'OK' if ok else 'FAIL'} "
              f"reads {rep['reads']}/{rep['read_limit']} {rep['problems']}")
        if not ok:
            print("  want", msgs)
            print("  got ", got)
    print("FAILURES", bad, "of", n)


def trailers(words):
    """One verdict per frame, as trailer words: 0xFFFF good, 0xFFFE bad
    (0xFFFD right after 0xFFFF turns that frame bad)."""
    out, prev = [], None
    for w in words:
        if w == 0xFFFD and prev == 0xFFFF:
            out[-1] = 0xFFFE
        elif w >= 0x8000:
            out.append(w)
        prev = w
    return out


def bounds():
    msg = [0xF2, 0x00, 0x5A]
    base = nominal_runs(msg)
    fails = 0

    def check(name, frames, want_trailers, want_msgs=None, gap=1200):
        nonlocal fails
        ch, tot = runs_signal(frames, gap=gap)
        got, rep, words = play(ch, tot, want_msgs or [[0]])
        tr = trailers(words)
        ok = tr == want_trailers and (want_msgs is None or got == want_msgs)
        fails += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {name}: trailers {[hex(x) for x in tr]} got {got}")

    # every body run class at its window edges: replace each run of class c by lo/hi
    win = {1: (43, 57), 2: (91, 109), 3: (139, 161), 4: (187, 213)}
    units = G.frame_units(msg)
    for c, (lo, hi) in win.items():
        for n, good in ((lo, True), (hi, True), (lo - 1, False), (hi + 1, False)):
            runs = [n if u == c else u * 50 for u in units]
            check(f"all {c}U runs = {n}", [runs, base], [0xFFFF] * 2 if good
                  else [0xFFFE, 0xFFFF])
    # each single position of the frame at the edges (first/last runs, tail, stuff)
    for i, u in enumerate(units):
        lo, hi = win[u]
        for n, good in ((lo, True), (hi, True), (lo - 1, False), (hi + 1, False)):
            runs = [u2 * 50 for u2 in units]
            runs[i] = n
            check(f"run {i} ({u}U) = {n}", [runs], [0xFFFF] if good else [0xFFFE])
    # idle after a frame: 599 low -> error; 600 -> good (tail case and no-tail case)
    # (after a too-short idle the next frame is skipped: no low run >= 600 before it)
    kinds = set()
    for m in (msg, [0x01], [0xFF, 0xFF], [0x03], [0x10, 0x20], [0xFF]):
        u = G.frame_units(m)
        kind = "tail" if u[-1] == 1 else "no tail"
        kinds.add(kind)
        for last in ("nominal", "lo", "hi"):
            runs = nominal_runs(m)
            k = 3 if kind == "tail" else 2
            for i in range(len(runs) - k, len(runs)):
                lo, hi = win[u[i]]
                runs[i] = {"nominal": runs[i], "lo": lo, "hi": hi}[last]
            for gap, good in ((599, False), (600, True)):
                check(f"{kind} {m} last runs {last} idle {gap}", [runs, nominal_runs(m)],
                      [0xFFFF, 0xFFFF] if good else [0xFFFE], gap=gap)
    assert kinds == {"tail", "no tail"}, kinds
    # missing stuff run, bad CRC, wrong lengths, bad opening
    body = units[2:-3] if len(units) % 2 else units[2:-2]
    no_stuff = [4, 4] + [4, 2] + [1, 1, 1] + [4, 4, 1]
    check("missing stuff", [[u * 50 for u in no_stuff], base], [0xFFFE, 0xFFFF])

    def frame_bytes(bs, extra_sym=()):
        r = [4, 4]
        for b in bs:
            for sh in (6, 4, 2, 0):
                v = b >> sh & 3
                r += [v + 1] + ([1] if v == 3 else [])
        r += list(extra_sym) + [4, 4]
        if len(r) % 2 == 0:
            r.append(1)
        return [x * 50 for x in r]
    check("bad crc", [frame_bytes([1, 2, 4]), base], [0xFFFE, 0xFFFF])
    check("good via frame_bytes", [frame_bytes([1, 2, 3, 0x82])], [0xFFFF], [[1, 2, 3]])
    check("one byte only", [frame_bytes([0x00])], [0xFFFE])
    check("17 bytes ok", [frame_bytes(list(range(16)) + [G.crc8(list(range(16)))])], [0xFFFF],
          [list(range(16))])
    m17 = list(range(17))
    check("18 bytes", [frame_bytes(m17 + [G.crc8(m17)])], [0xFFFE])
    check("symbols not x4", [frame_bytes([1, 2, 3, 0x82], [1]), base], [0xFFFE, 0xFFFF])
    check("open 4U 3U", [[200, 150] + base[2:], base], [0xFFFE, 0xFFFF])
    print("bound FAILURES", fails)


def window_tests(n):
    """Every run drawn anywhere in its class window (extremes favoured), idles 600..1100."""
    win = {1: (43, 57), 2: (91, 109), 3: (139, 161), 4: (187, 213)}
    bad = 0
    for seed in range(n):
        rng = random.Random(1000 + seed)
        msgs = G.random_msgs(rng, rng.randint(8, 16))
        frames = []
        for m in msgs:
            runs = []
            for u in G.frame_units(m):
                lo, hi = win[u]
                runs.append(rng.choice([lo, hi, lo, hi, rng.randint(lo, hi)]))
            frames.append(runs)
        ch, tot = runs_signal(frames, gap=rng.choice([600, 601, 650, 1100]))
        got, rep, _ = play(ch, tot, msgs)
        ok = got == msgs and not rep["problems"]
        bad += not ok
        print(f"window seed {seed}: {'OK' if ok else 'FAIL'} {rep['problems']}")
    print("FAILURES", bad, "of", n)


if __name__ == "__main__":
    if sys.argv[1] == "random":
        random_tests(int(sys.argv[2]))
    elif sys.argv[1] == "windows":
        window_tests(int(sys.argv[2]))
    else:
        bounds()
