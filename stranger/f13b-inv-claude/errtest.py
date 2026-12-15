"""Invalid captures (TASK.md, "Errors"): the hand-in must report a problem,
naming the right frame, and frames after it must still be received (the
raw words are printed to show the recovery)."""
import asyncio
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
import gen_signal as G                     # noqa: E402
import run_receive                         # noqa: E402,F401  (sw/ on the path)
import rxcommon                            # noqa: E402
from pemu.bench import ModelBench          # noqa: E402
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA  # noqa: E402

A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")


def edges_of(s):
    return [i for i in range(1, len(s)) if s[i][0] != s[i - 1][0]]


def run(samples, k):
    b = ModelBench()
    got, rep = asyncio.run(rxcommon.run(b, [c << 16 | d << 17 for c, d in samples], 3 << 16,
                                        A, k, 10**6, 10**6, 1000))

    async def words():
        end = (await b.read(A_DMA0_ADDR, pop=False)) & 1023
        await b.write(A_RAM_ADDR, 256)
        return [await b.read(A_RAM_DATA) for _ in range(end - 256)]
    return got, rep["problems"], asyncio.run(words())


def frame_spans(s):
    ce = edges_of(s)
    spans, cur = [], [ce[0]]
    for a, b in zip(ce, ce[1:]):
        if b - a > 100:
            spans.append(cur)
            cur = []
        cur.append(b)
    spans.append(cur)
    return spans


def flip_dat_at(s, idx):
    """Flip DAT around CLK edge idx (from the previous to the next midpoint)."""
    ce = edges_of(s)
    k = ce.index(idx)
    lo = (ce[k - 1] + idx) // 2 if k else idx - 25
    hi = (idx + ce[k + 1]) // 2 if k + 1 < len(ce) and ce[k + 1] - idx < 100 else idx + 25
    for i in range(lo, hi):
        s[i] = (s[i][0], 1 - s[i][1])


def main():
    rng = random.Random(11)
    msgs = [[1, 2, 3], [0xA5] * 4, [7], [200, 100]]
    base = G.build(msgs, rng, rate=1.0, jitter=0, gap_min=600)
    sp = frame_spans(base)
    cases = {}
    s = list(base)                                  # 2 flips in frame 1's header
    flip_dat_at(s, sp[1][0]); flip_dat_at(s, sp[1][3])
    cases["header 2 flips (frame 1)"] = s
    s = list(base)                                  # 2 flips in W(0) of frame 2
    N = 1
    flip_dat_at(s, sp[2][8]); flip_dat_at(s, sp[2][8 + 2 * N])
    cases["data 2 flips (frame 2)"] = s
    s = list(base)                                  # frame 1 cut off after 20 edges
    cut = sp[1][20]
    for i in range(cut, sp[1][-1] + 30):
        s[i] = (s[cut - 1][0], 0)
    cases["frame 1 cut off"] = s
    s = list(base)                                  # an extra edge after frame 0
    t = sp[0][-1] + 50
    for i in range(t, t + 50):
        s[i] = (1, 0)
    cases["frame 0 too long"] = s
    s = list(base)                                  # one spacing of 90 in frame 3
    e = sp[3][10]
    s = s[:e - 5] + [s[e - 6]] * 40 + s[e - 5:]
    cases["spacing 90 in frame 3"] = s
    s = list(base)                                  # capture ends inside frame 3
    s = s[:sp[3][12]] + [(0, 0)] * 300
    cases["last frame cut off"] = s
    for name, s in cases.items():
        try:
            G.reference_decode(s)
            ref = "reference ACCEPTS (bad test)"
        except ValueError as ex:
            ref = f"reference: {ex}"
        got, problems, words = run(s, len(msgs))
        print(f"{name}: {ref}\n   hand-in: {problems or got}\n   words: {[hex(w) for w in words]}")


if __name__ == "__main__":
    main()
