"""Build local inputs for run_receive.py. Run with 'example' or 'matrix'."""

import argparse
import json
from pathlib import Path
import random


def crc8(octets):
    reg = 0xFF
    for byte in octets:
        reg ^= byte
        for _ in range(8):
            reg = ((reg << 1) ^ (0x1D if reg & 0x80 else 0)) & 0xFF
    return reg ^ 0xFF


def cases(matrix, rng):
    yield "nominal", [0x68, 0x6A, 0xF1], [1, 0]
    if matrix:
        # 55 gives eight short symbols and AA gives eight long ones.
        yield "fast", [0x4D, 0x55, 0x55], [0x55] * 8
        yield "slow", [0xAA] * 3, [0xAA] * 8
        yield "active_max", [0xEF, 0, 255], [0]
        yield "passive_max", [8, 255, 0], [255, 0, 0x55, 0xAA]
        yield "closest", [0x29, 128, 1], [0x33, 0xCC, 0xFF]
        for size in range(1, 9):
            h0 = (rng.randrange(256) & 0xE7) | 8
            yield "random", [h0, rng.randrange(256), rng.randrange(256)], [
                rng.randrange(256) for _ in range(size)
            ]


def generate(matrix):
    rng = random.Random(1850)
    changes = []
    items = []
    clock = 0

    def symbol(level, low, nominal, high):
        nonlocal clock
        changes.append(f"{clock} {level << 16:x}\n")
        if mode == "random":
            clock += rng.randint(50 * low, 50 * high)
        elif mode == "nominal":
            clock += 50 * nominal
        else:
            use_max = (mode == "slow" or (mode == "active_max" and level)
                       or (mode == "passive_max" and not level)
                       or (mode == "closest" and nominal == 64))
            clock += 50 * (high if use_max else low)

    for mode, header, data in cases(matrix, rng):
        frame = header + data
        items.append({"msg": {"header": header, "data": data}, "bits": 8 * len(frame)})
        symbol(0, 300, 400, 600)
        symbol(1, 182, 200, 218)
        for byte in frame + [crc8(frame)]:
            for i in range(8):
                active = i % 2
                bit = (byte >> (7 - i)) & 1
                if bit == active:
                    symbol(active, 49, 64, 79)
                else:
                    symbol(active, 112, 128, 145)
    changes.extend([f"{clock} 0\n", f"{clock + 15000} 0\n"])
    return changes, items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("example", "matrix"))
    suite = parser.parse_args().suite
    assert crc8([0x68, 0x6A, 0xF1, 1, 0]) == 0x17
    signal, messages = generate(suite == "matrix")
    here = Path(__file__).resolve().parent
    (here / f"{suite}.txt").write_text("".join(signal))
    (here / f"{suite}.json").write_text(json.dumps(messages, indent=2))
