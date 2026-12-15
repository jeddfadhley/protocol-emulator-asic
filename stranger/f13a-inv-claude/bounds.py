"""Window-edge test: frames whose one run sits on a classification boundary.

    python3 stranger/f13a/bounds.py OUTDIR

Message [167]: its third data symbol (a 3, nominal 130) is replaced by a run
of length L. A length inside any symbol window is a symbol (and a wrong one
is corrected), so the frame still gives [167]; a length outside every window
(25, 55, 85, 115, 145, 175) is an error and the frame is dropped. START
lengths 219 and 281 are not a START (frame not seen); 220 and 280 are.
A frame followed by a high run shorter than 300 (250, 299) is dropped; 300
and longer (up to 100000, past the 16-bit TIME) is complete.
Each test frame is followed by a good frame [L & 255] to check resync.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen import NOM, block  # noqa: E402

out = sys.argv[1]
runs = [(1, 800)]
expect = []


def frame(msg, start=250, patch=None, gap=600):
    runs.append((0, start))
    lvl = 1
    k = 0
    for v in [len(msg)] + msg:
        for s in block(v):
            n = NOM[s]
            if patch and k == patch[0]:
                n = patch[1]
            runs.append((lvl, n))
            lvl ^= 1
            k += 1
    runs.append((1, gap))


for L in [25, 26, 54, 55, 56, 84, 85, 86, 114, 115, 116, 144, 145, 146, 174, 175]:
    frame([167], patch=(8, L))           # run 8 = data symbol d3
    if L not in (25, 55, 85, 115, 145, 175):
        expect.append([167])
    frame([L & 255])
    expect.append([L & 255])
for S in [219, 220, 280, 281]:
    frame([S & 255, 1], start=S)
    if 220 <= S <= 280:
        expect.append([S & 255, 1])
    frame([9])
    expect.append([9])
for ext in ("lo", "hi", "lo4", "hi4"):  # whole frames at the window extremes (4: 4 inside)
    if "--" + ext in sys.argv:
        import random
        rng = random.Random(5)
        d = {"lo": 0, "hi": 28, "lo4": 4, "hi4": 24}[ext]
        NOM[:] = [26 + 30 * s + d for s in range(5)]
        runs, expect = [(1, 800)], []
        for i in range(16):
            m = [rng.randint(0, 255) for _ in range(16)] if i % 2 else [0] * 16
            frame(m, start={"lo": 220, "hi": 280, "lo4": 224, "hi4": 276}[ext], gap=300)
            expect.append(m)
if any(a in sys.argv for a in ("--lo", "--hi", "--lo4", "--hi4")):
    pass
elif "--gapscan" in sys.argv:            # every gap 300..420, each followed by a START of 224
    runs, expect = [(1, 800)], []
    for G in range(300, 421):
        frame([G & 255], start=224, gap=G)
        expect.append([G & 255])
for G in [] if any(a in sys.argv for a in ("--gapscan", "--lo", "--hi", "--lo4", "--hi4")) else [250, 299, 300, 301, 305, 310, 315, 320, 325, 330, 340, 384, 100000]:
    frame([G & 255, 3], gap=G)          # the high run after the frame: >= 300 or the frame is dropped
    if G >= 300:
        expect.append([G & 255, 3])
runs[-1] = (1, 2000)
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "SIGNAL.txt"), "w") as f:
    t, lvl = 0, 1
    f.write("0 10000\n")
    for _, n in runs[:-1]:
        t += n
        lvl ^= 1
        f.write(f"{t} {lvl << 16:x}\n")
    f.write(f"{t + runs[-1][1]} {lvl << 16:x}\n")
with open(os.path.join(out, "MSGS.json"), "w") as f:
    json.dump([{"msg": m, "bits": 8 * len(m)} for m in expect], f)
print(len(expect), "expected messages")
