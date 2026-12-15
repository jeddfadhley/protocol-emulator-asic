"""Generate local run_receive.py inputs in this directory. Times in 20 ns ticks."""

import json
from pathlib import Path
import random
import sys


def make(mode, seed):
    rng = random.Random(seed)
    sizes = [0, 0, 1, 4, 2, 0, 0, 1, 7, 3, 0, 0]
    if mode in ("full", "ring", "ten", "maxslow", "packed"):
        sizes = [256] * 12
        if mode == "ring":
            sizes[-1] = 255
        elif mode == "packed":
            sizes[-1] = 0
    elif mode == "empty":
        sizes = [0] * 12
    elif mode == "long":
        sizes = [256, 0, 255, 1, 0, 256, 0, 0, 256, 128, 0, 256]
    elif mode == "jitter":
        sizes = [rng.randrange(23) for _ in range(12)]
    elif mode == "sweep":
        sizes = [12] * 12
    elif mode not in ("slow", "fast", "wide", "middle"):
        raise ValueError(mode)

    items = []
    signal = [(0, 9)]
    t = 1
    for i, size in enumerate(sizes):
        cmd = 0x2c if size >= 128 else rng.randrange(256)
        params = [rng.randrange(256) for _ in range(size)]
        if size >= 7:
            params[:7] = [0, 255, 0x55, 0xaa, 0x80, 1, 0]
        items.append(dict(msg=dict(cmd=cmd, params=params), bits=8*(size+1)))

        def change(time, value):
            if time == signal[-1][0]:
                signal.pop()
            assert time > signal[-1][0]
            if value != signal[-1][1]:
                signal.append((time, value))

        period, high, lead, trail, pause, gap = 4, 1, 1, 1, 0, 2
        if mode in ("slow", "maxslow"):
            period, high, lead, trail, pause, gap = 50, 37, 50, 50, 100, 250
        elif mode == "ten":
            period, high = 5, 3
        elif mode in ("wide", "middle"):
            high = 3 if mode == "wide" else 2
        elif mode in ("jitter", "sweep"):
            period = rng.randint(4, 50) if mode == "jitter" else [4,5,6,7,8,9,10,12,16,25,40,50][i]
            high = rng.randint((period+3)//4, 3*period//4)
            lead, trail, gap = rng.randint(1,50), rng.randint(1,50), rng.randint(2,250)
        change(t, signal[-1][1] & 4)
        rise = t + lead
        prev_fall = t
        for j, byte in enumerate([cmd] + params):
            for bit in reversed(range(8)):
                dc = 8 if j else 0
                data = (byte >> bit & 1) * 4
                if j and bit == 7:
                    if mode == "jitter":
                        pause = rng.randint(0,100)
                    rise += pause
                    if j == 1:
                        rise = max(rise, prev_fall + 2)
                if mode in ("jitter", "sweep") and (j or bit != 7):
                    rise = max(rise + rng.randint(-1,1), prev_rise+4, prev_fall+1,
                               prev_fall+2 if j == 1 and bit == 7 else 0)
                fall = rise + high
                if mode in ("jitter", "sweep"):
                    fall = max(rise+1, fall+rng.randint(-1,1),
                               prev_fall+4 if j or bit != 7 else 0)
                if j == 1 and bit == 7:
                    change(prev_fall, data)
                    change(prev_fall+1, dc | data)
                else:
                    setup = rise-1 if mode in ("wide", "jitter") else prev_fall
                    change(setup, dc | data)
                change(rise, dc | data | 2)
                change(fall, dc | data)
                prev_rise, prev_fall = rise, fall
                rise += period
        t = prev_fall + trail
        change(t, 9 if i == 11 else (rng.randrange(4) << 2) | 1)
        t += gap
    return items, signal + [(t, 9)]


if __name__ == "__main__":
    items, signal = make(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    folder = Path(__file__).parent
    (folder / "MSGS.json").write_text(json.dumps(items))
    (folder / "SIGNAL.txt").write_text("".join(f"{t} {v<<16:x}\n" for t, v in signal))
