"""Build inputs for stranger/kit/run_receive.py in this directory.

Run with one of mixed, fast, slow, errors, pair.
"""
import json
from pathlib import Path
import random
import sys


def encode(value):
    bits = [1] * 9
    columns = 0
    for shift in range(36, -1, -4):
        nibble = value >> shift & 15
        columns ^= nibble
        row = [int(b) for b in f"{nibble:04b}"]
        bits.extend(row + [sum(row) % 2])
    bits.extend(int(b) for b in f"{columns:04b}")
    return bits + [0]


def generate(case, sweep_hz=None):
    rng = random.Random(sweep_hz or 4100)
    changes = [(0, 1)]
    messages = []
    time = 50000 if case != "slow" else 200000

    def drive(level, duty, jitter):
        if changes[-1][1] != level:
            # Put the duty offset on falling edges. For fixed extreme
            # jitter, reinforce the offset to maximize pulse distortion.
            if jitter is None:
                error = rng.uniform(-1, 1)
            else:
                error = -jitter if level else jitter
            edge = round(time + (duty * (1 - level) + error) * carrier)
            assert edge > changes[-1][0]
            changes.append((edge, level))

    values = [0, 0xffffffffff, 0x123456789a, 0xaa55555555,
              0x55aaaaaaaa, 0x8000000001, 0xff00000000, 0x00ffffffff]
    values += [rng.getrandbits(40) for _ in range(4)]
    cuts = [0, 1, 0, 8, 2, 3, 0, 4, 5, 6, 7, 8]
    if sweep_hz:
        values = [rng.getrandbits(40) for _ in range(12)]
        values[1] = values[0]  # a tag repeating without a gap
    if case == "pair":
        values = values[:2]
    for i, value in enumerate(values):
        hz = [100000, 150000, 150000, 100000, 125000, 101234,
              149987, 110007, 147313, 119999, 150000, 100000][i]
        duty = [-2, 2, -2, 2][i % 4]
        jitter = duty // 2
        if sweep_hz:
            hz = sweep_hz
            duty, jitter = rng.uniform(-2, 2), None
        elif case == "fast":
            hz = 150000
        elif case == "slow":
            hz = 100000
        elif case == "mixed" and 4 <= i < 10:
            duty, jitter = rng.uniform(-2, 2), None
        carrier = 50000000 / hz
        bits = encode(value)
        # Corrupt just the check bits, including a bad stop followed
        # immediately by a valid frame. Count only valid frames.
        fault = {0: 13, 3: 59, 6: 63, 9: 58}.get(i) if case == "errors" else None
        if fault is not None:
            bits[fault] ^= 1
        else:
            msg = {"customer": value >> 32, "data": value & 0xffffffff}
            messages.append({"msg": msg, "bits": 40})
        cut = cuts[i]
        for bit in bits + [1] * cut:
            drive(bit, duty, jitter)
            time += 32 * carrier
            drive(1 - bit, duty, jitter)
            time += 32 * carrier
        if cut:
            drive(1, duty, jitter)
            time = changes[-1][0] + [50000, 200000, 109803][i % 3]
    changes.append((round(time), 1))
    return changes, messages


def write_inputs(case):
    changes, messages = generate(case)
    base = Path(__file__).resolve().parent / case
    base.with_suffix(".txt").write_text("".join(f"{t} {v << 16:x}\n" for t, v in changes))
    base.with_suffix(".json").write_text(json.dumps(messages, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("mixed", "fast", "slow", "errors", "pair"):
        sys.exit("Choose mixed, fast, slow, errors or pair")
    write_inputs(sys.argv[1])
