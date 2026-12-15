"""Write a CEC bus waveform and its expected messages for run_receive.py."""

import argparse
import json
import random
from pathlib import Path


# Header followed by the data bytes. Include repeated initiators, an
# allocation poll, broadcast, direct traffic and every supported block role.
FRAMES = [
    [0x44],
    [0x40, 0x82, 0x10],
    [0xff, 0x00],
    [0x0f, 0xff, 0x00, 0xff, 0x55, 0xaa, 0x80, 0x01,
     0x7f, 0xfe, 0x33, 0xcc, 0x12, 0x34, 0x56, 0x78],
    [0xf0, 0x81, 0xff],
]


def expected(frame):
    header, *data = frame
    return dict(msg=dict(initiator=header >> 4, destination=header & 15,
                         opcode=data[0] if data else None, operands=data[1:]),
                bits=8 * len(frame))


def waveform(frames, mode, seed):
    rng = random.Random(seed)

    def duration(lo, hi):
        # Convert microseconds to 50 MHz clocks before drawing jitter.
        lo, hi = lo * 50, hi * 50
        if mode == "fast":
            return lo
        if mode == "slow":
            return hi
        if mode == "nominal":
            return (lo + hi) // 2
        if mode == "mixed":
            return rng.choice([lo, hi, rng.randint(lo, hi)])
        return rng.randint(lo, hi)

    high = 1 << 16
    changes = [(0, high)]
    clock = 20 * 50

    def pulse(low, period):
        nonlocal clock
        changes.extend([(clock, 0), (clock + low, high)])
        clock += period

    previous = None
    for frame in frames:
        src, dst = frame[0] >> 4, frame[0] & 15
        if previous is not None:
            clock += (16800 if src == previous else 12000) * 50 + duration(0, 1200)
        previous = src
        pulse(duration(3500, 3900), duration(4300, 4700))
        ack = int(dst == 15 or (len(frame) == 1 and src == dst))
        for index, byte in enumerate(frame):
            bits = [int(b) for b in f"{byte:08b}"] + [int(index == len(frame) - 1), ack]
            for bit in bits:
                low = duration(400, 800) if bit else duration(1300, 1700)
                pulse(low, duration(2050, 2750))
    changes.append((clock, high))
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fast", "slow", "nominal", "random", "mixed"])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--poll", action="store_true", help="one answered poll")
    args = parser.parse_args()
    frames = [[0x10]] if args.poll else FRAMES
    folder = Path(__file__).resolve().parent
    changes = waveform(frames, args.mode, args.seed)
    (folder / "SIGNAL.txt").write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    (folder / "MSGS.json").write_text(json.dumps(list(map(expected, frames)), indent=2) + "\n")
    print(f"{len(frames)} frames in {changes[-1][0]} clocks")
