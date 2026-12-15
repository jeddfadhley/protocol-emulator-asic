"""Write local test cases for stranger/kit/run_receive.py, in this folder."""

import argparse
import json
from pathlib import Path
import random


HERE = Path(__file__).resolve().parent
IDLE = 3 << 16


def card(facility, number, facility_bits, number_bits):
    payload = f"{facility:0{facility_bits}b}{number:0{number_bits}b}"
    half = (len(payload) + 1) // 2
    even = payload[:half].count("1") % 2
    odd = 1 - payload[-half:].count("1") % 2
    return f"{even}{payload}{odd}"


def messages(case):
    if case == "phase":
        return [
            "1011",
            card(0, 0, 16, 19),
            card(0xffff, 0xffff, 16, 16),
            card(0xf0, 0x0ff0, 8, 16),
            card(0x01, 0x1010, 8, 16),
            card(0x33, 0x3333, 8, 16),
            card(0x5555, 0x55555, 16, 19),
            card(0x55, 0xaaaa, 8, 16),
            card(0x8080, 0x8001, 16, 16),
            "11110000",
        ]
    return [
        card(1, 2, 8, 16),
        card(0xffff, 0x7ffff, 16, 19),
        "0000",
        card(0, 0, 16, 16),
        card(0xff, 0xffff, 8, 16),
        "01001011",
        card(0xaaaa, 0x5555, 16, 16),
        card(0, 0, 8, 16),
        card(0x4c51, 0x20817, 16, 19),
        card(0x81, 0x8001, 8, 16),
    ]


def signal(case, frames):
    # All times in clocks. Gaps include the last low pulse.
    rng = random.Random(12345)
    yield 0, IDLE
    t = {"fast": 5000, "slow": 25000, "mixed": 18763, "phase": 5001}[case]
    for i, frame in enumerate(frames):
        if case == "fast":
            width, period, gap = (100, 500)[i % 2], 1000, 200000
        elif case == "slow":
            width, period, gap = (500, 100)[i % 2], 100000, 300000
        elif case == "phase":
            # Move the next falling edge one clock later within a tick.
            width, period, gap = 100, 1001, 200001
        else:
            width = rng.randint(106, 476)
            period = (1053, 2381, 95238, 10000, 1219)[i % 5]
            gap = rng.randint(200000, 300000)
        for j, bit in enumerate(frame):
            w, p = width, period
            if case == "mixed":
                w += rng.randint(-(width // 20), width // 20)
                p += rng.randint(-(period // 20), period // 20)
            yield t, IDLE ^ (1 << (16 + int(bit)))
            yield t + w, IDLE
            t += gap if j == len(frame) - 1 else p
    yield t, IDLE


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("fast", "slow", "mixed", "phase"))
    case = parser.parse_args().case
    frames = messages(case)
    assert card(1, 2, 8, 16) == "10000000100000000000000100"
    items = [{"msg": frame, "bits": len(frame)} for frame in frames]
    (HERE / f"{case}.json").write_text(json.dumps(items, indent=2) + "\n")
    with (HERE / f"{case}.txt").open("w") as output:
        for clock, value in signal(case, frames):
            print(clock, f"{value:x}", file=output)
