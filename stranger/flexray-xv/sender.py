"""Generate SIGNAL.txt and MSGS.json next to this file for run_receive.py."""
import argparse
import json
import math
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent


def bits(value, count):
    return [(value >> i) & 1 for i in reversed(range(count))]


def crc(stream, width, poly, state):
    mask = (1 << width) - 1
    for b in stream:
        feedback = (state >> (width - 1)) ^ b
        state = (state << 1) & mask
        if feedback:
            state ^= poly
    return bits(state, width)


def encode(m, dts):
    protected = [m["sync"], m["startup"]] + bits(m["id"], 11)
    protected += bits(len(m["data"]) // 2, 7)
    frame = [0, m["ppi"], m["nfi"]] + protected
    frame += crc(protected, 11, 0x385, 0x01A) + bits(m["cycle"], 6)
    for byte in m["data"]:
        frame += bits(byte, 8)
    frame += crc(frame, 24, 0x5D6DCB, 0xFEDCBA)
    wire = [1]  # FSS, following the variable-length TSS
    for start in range(0, len(frame), 8):
        wire += [1, 0] + frame[start:start + 8]
    wire += [0, 1]
    if m["id"] > 100:
        wire += [0] * dts + [1]
    return wire


def messages(case, rng):
    lengths = [0, 2, 254, 4, 6, 8, 62, 64, 126, 128, 252, 2, 0, 254]
    ids = [1, 7, 100, 101, 2047, 77, 1031, 4, 511, 1024, 37, 2046, 2000, 2]
    for i, (n, fid) in enumerate(zip(lengths, ids)):
        if case == "full":
            fid, n = i + 1, 254
        elif case == "empty":
            n = 0
        elif case == "random":
            fid = rng.choice((rng.randint(1, 100), rng.randint(101, 2047)))
            n = rng.randrange(128) * 2
        static = fid <= 100
        null = static and i in (5, 10)
        sync = int(static and i % 3 != 2)
        data = [rng.randrange(256) for _ in range(n)]
        if null or i == 3:
            data = [0] * n
        elif i == 1:
            data = [0, 255] * (n // 2)
        elif i == 2:
            data = [255] * n
        elif i == 4:
            data = [0x55, 0xAA] * (n // 2)
        yield dict(ppi=int(not null and i % 2 == 0), nfi=int(not null),
                   sync=sync, startup=sync & int(i % 4 == 0), id=fid,
                   cycle=[0, 63, 1, 32, 31, 62, 16][i % 7], data=data)


def generate(case, seed, tss):
    rng = random.Random(seed)
    msgs = list(messages(case, rng))
    # Times are in clocks. Keep the fractional phase until sampling the
    # transitions, including the fixed per-frame delay of rising edges.
    if case in ("full", "empty"):
        # First edge has +0.25 clock jitter in these cases.
        t = (1000 if case == "full" else 2000) - 0.25
    else:
        t = rng.uniform(1000.25, 1999.75)
    changes = [(0, 1)]
    for i, msg in enumerate(msgs):
        if case == "random":
            period = rng.uniform(4.9925, 5.0075)
            asym = rng.uniform(-1, 1)
            trunc = rng.random()
            gap = rng.uniform(50, 500)
            dts = rng.randint(1, 20)
        else:
            period = 4.9925 if case == "full" or i % 2 == 0 else 5.0075
            asym = -1 if (i // 2) % 2 == 0 else 1
            trunc = 1 if case == "full" else i % 3 / 2
            gap = 50 if case == "full" or i % 2 == 0 else 500
            dts = 1 if i % 2 == 0 else 20

        def edge(level):
            if level == changes[-1][1]:
                return
            if case == "random":
                jitter = rng.uniform(-0.25, 0.25)
            else:
                # Exercise worst opposite-edge differences and also vary
                # successive falling edges independently of rising edges.
                j = len(changes)
                jitter = 0.25 if (j + j // 9 + i) % 2 else -0.25
            tick = math.ceil(t + level * asym + jitter)
            assert tick > changes[-1][0]
            changes.append((tick, level))

        edge(0)
        t += (tss - trunc) * period
        for bit in encode(msg, dts):
            edge(bit)
            t += period
        t += 11 * period + gap
    changes.append((math.ceil(t), 1))
    with (HERE / "SIGNAL.txt").open("w") as signal:
        for tick, level in changes:
            print(tick, format(level << 16, "x"), file=signal)
    items = [dict(msg=m, bits=28 + 8 * len(m["data"])) for m in msgs]
    (HERE / "MSGS.json").write_text(json.dumps(items) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("mixed", "full", "empty", "random"))
    parser.add_argument("--seed", type=int, default=6)
    parser.add_argument("--tss", type=int, choices=range(3, 16), default=3)
    args = parser.parse_args()
    generate(args.case, args.seed, args.tss)
