"""Test signal generator for the RC-5X receiver (written from TASK.md only).

    python3 stranger/ir_rc5/gen_signal.py OUTDIR SEED [CORNER]

CORNER: random (default), fast (T = 1.600 ms), slow (T = 1.956 ms),
fast_short / fast_long / slow_short / slow_long (every burst -5 / +6
carrier periods), jitter (each burst at -5 or +6 at random, T at random
extremes). Writes OUTDIR/sig_<seed>_<corner>.txt and .json.
"""
import json
import os
import random
import sys

CLK = 50e6


def frame_bits(m):
    a, c, t = m["address"], m["command"], m["toggle"]
    s2 = 0 if c >= 64 else 1
    bits = [1, s2, t] + [(a >> i) & 1 for i in range(4, -1, -1)] + [(c >> i) & 1 for i in range(5, -1, -1)]
    return bits


def main():
    out, seed = sys.argv[1], int(sys.argv[2])
    corner = sys.argv[3] if len(sys.argv) > 3 else "random"
    rng = random.Random(seed)
    msgs = []
    tog = rng.randint(0, 1)
    while len(msgs) < 7:
        m = {"address": rng.randint(0, 31), "command": rng.randint(0, 127), "toggle": tog}
        for _ in range(min(rng.randint(1, 3), 7 - len(msgs))):   # held key repeats
            msgs.append(dict(m))
        tog ^= 1
    # edges: list of (time_s, level)
    edges = []
    start = rng.uniform(0.2e-3, 10e-3)
    if "FIRST_MS" in os.environ:                 # pin the first frame's start
        start = float(os.environ["FIRST_MS"]) * 1e-3
    for m in msgs:
        if corner.startswith("fast"):
            T = 1.600e-3
        elif corner.startswith("slow"):
            T = 1.956e-3
        elif corner == "jitter":
            T = rng.choice([1.600e-3, 1.956e-3])
        else:
            T = rng.uniform(1.600e-3, 1.956e-3)
        p = T / 64
        halves = []
        for b in frame_bits(m):
            halves += [1, 0] if b else [0, 1]          # 1: idle then burst
        halves.append(1)
        # bursts: runs of 0 in halves
        i = 0
        while i < len(halves):
            if halves[i] == 0:
                j = i
                while halves[j] == 0:
                    j += 1
                if corner.endswith("short"):
                    d = -5
                elif corner.endswith("long"):
                    d = 6
                elif corner == "jitter":
                    d = rng.choice([-5, 6])
                else:
                    d = rng.uniform(-5, 6)
                edges.append((start + i * T / 2, 0))
                edges.append((start + j * T / 2 + d * p, 1))
                i = j
            else:
                i += 1
        # GAP env (bit times, start to start) shortens runs for quick checks;
        # the real spacing (64 T) is the default
        start += float(os.environ.get("GAP", 64)) * T
    total = start + 5e-3
    lines = ["0 10000"]
    for t, lv in edges:
        lines.append(f"{int(round(t * CLK))} {lv << 16:x}")
    lines.append(f"{int(round(total * CLK))} 10000")
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, f"sig_{seed}_{corner}")
    open(base + ".txt", "w").write("\n".join(lines) + "\n")
    json.dump([{"msg": m, "bits": 13} for m in msgs], open(base + ".json", "w"))
    print(base)


if __name__ == "__main__":
    main()
