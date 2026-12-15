"""Generate SIGNAL.txt and MSGS.json for stranger/kit/run_receive.py.

Run from the repository root, e.g. python3 stranger/f13a/sender.py fast
"""
import json
from pathlib import Path
import random
import sys


def encode(v):
    digits = [v // place % 5 for place in (125, 25, 5, 1)]
    checks = [-sum(digits) % 5, -sum(i*d for i, d in enumerate(digits, 1)) % 5]
    return digits + checks


def corrupt(block, fault):
    # Fault 0 is clean. Faults 1..24 enumerate every change to one digit.
    if fault:
        pos, diff = divmod(fault - 1, 4)
        block[pos] = (block[pos] + diff + 1) % 5
    return block


def generate(mode, seed):
    rng = random.Random(seed)
    if mode in ("fast", "slow"):
        # Sixteen full frames. Put all 256 values on the wire.
        values = list(range(256))
        rng.shuffle(values)
        msgs = [values[i:i+16] for i in range(0, 256, 16)]
    elif mode in ("min", "max"):
        msgs = [[0]*16 for _ in range(16)]
        msgs[0] = [0, 1, 2, 3, 4, 124, 125, 249, 250, 255]
    else:
        msgs = [[rng.randrange(256) for _ in range(n)] for n in range(1, 17)]
        rng.shuffle(msgs)

    factor = {"fast": 0.97, "slow": 1.03}.get(mode, rng.uniform(.97, 1.03))
    runs = [1]
    for frame, msg in enumerate(msgs):
        runs.append(250)
        for i, v in enumerate([len(msg)] + msg):
            fault = (frame * 17 + i + seed) % 25
            if mode in ("min", "max") and frame:
                fault = 1 if i == 0 else 0
            for s in corrupt(encode(v), fault):
                runs.append(40 + 30*s)
        runs.append(400 if mode != "random" else rng.randint(400, 1800))
    runs[-1] = 1100
    if mode == "random":
        runs[14 + 6*(len(msgs[0])-1)] = 65539  # gap longer than TIME's period

    # Times are edges, so a +2 followed by -2 shortens a run by 4.
    edges = [0]
    ideal = 0
    for i, n in enumerate(runs):
        if mode in ("min", "max"):
            high = mode == "max"
            if n == 250:
                n = 280 if high else 220
            elif 40 <= n <= 160:
                n += 14 if high else -14
            elif n == 400:
                n = 300
            edges.append(edges[-1] + n)
        else:
            ideal += n * factor
            offset = rng.randint(-2, 2) if mode == "random" else (-2 if i % 2 else 2)
            edges.append(max(1, round(ideal) + offset))
    return msgs, edges


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode not in ("fast", "slow", "random", "min", "max"):
        raise SystemExit("choose fast, slow, random, min, max")
    msgs, edges = generate(mode, int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    folder = Path(__file__).resolve().parent
    with (folder / "signal.txt").open("w") as f:
        for i, t in enumerate(edges):
            print(t, "0" if i % 2 and i < len(edges)-1 else "10000", file=f)
    with (folder / "msgs.json").open("w") as f:
        json.dump([dict(msg=m, bits=8*len(m)) for m in msgs], f)
