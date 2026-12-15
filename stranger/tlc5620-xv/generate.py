"""Generate the two input files for run_receive.py beside this script."""

import json
import random
import sys
from pathlib import Path


def generate(mode):
    rng = random.Random(5620)
    events = {0: 4}  # LOAD high
    msgs = []

    # Queue DATA changes independently of the clock, including when a
    # change and a CLK or LOAD transition are simultaneous.
    data = []
    last_rise = last_fall = -1000
    ready = 0
    count = {"example": 1, "fast": 2048, "slow": 16, "mixed": 128, "narrow": 64}[mode]
    for i in range(count):
        if mode == "example":
            dac, scale, value = 2, 1, 200
        elif mode == "fast":
            # Odd multiplier permutes all 2048 possible words.
            w = (i * 1365) % 2048
            dac, scale, value = w >> 9, (w >> 8) & 1, w & 255
        else:
            dac, scale = i % 4, i // 4 % 2
            value = [0, 255, 170, 85][i] if i < 4 else rng.randrange(256)
        msgs.append({"msg": {"dac": dac, "rng": scale, "value": value}, "bits": 11})
        bits = f"{dac:02b}{scale}{value:08b}"
        if mode == "slow" or (mode in ("mixed", "narrow") and i % 2):
            bits = f"{(i // 2) % 32:05b}" + bits

        if mode in ("example", "fast"):
            period, high, extra, latch, width, gap = 50, 31, 0, 3, 13, 3
        elif mode == "narrow":
            period, high, extra = 50, (3 if i & 2 else 47), 0
            # Delay every fourth LOAD so the next 11-bit frame can use
            # a 3-clock first high immediately after a 3-clock gap.
            latch, width, gap = (31 if i % 4 == 1 else 3), 13, 3
        elif mode == "slow":
            period, high, extra = 600, (3 if i % 2 else 597), 500
            latch, width, gap = 500, 100, 1000
        else:
            period = rng.randint(50, 500)
            high = rng.choice([3, period - 3, rng.randint(3, period - 3)])
            extra = rng.choice([0, 500, rng.randint(0, 500)])
            latch, width, gap = rng.randint(3, 500), rng.randint(13, 100), rng.randint(3, 1000)

        for j, bit in enumerate(bits):
            # Keep both rise-to-rise and fall-to-fall stretches within 20%.
            limit = period // 5 if mode == "mixed" else 0
            dh = rng.randint(0, limit // 2)
            dl = rng.randint(0, limit - limit // 2) if limit else 0
            if j == 0:
                rise = max(ready + gap, last_rise + 50, last_fall + 50 - high - dh)
                if i == 0:
                    rise = 2000 if mode == "slow" else 1000
            else:
                rise = last_fall + period - high + dl
                if len(bits) == 16 and j == 8:
                    rise += extra
            fall = rise + high + dh
            assert rise >= last_rise + 50 and fall >= last_fall + 50
            assert rise >= last_fall + 3 and fall >= rise + 3
            early = last_fall + 3 if j else rise
            late = fall - 3
            change = rng.choice([early, late, rng.randint(early, late)])
            data.append((change, int(bit)))
            events[rise] = 5  # LOAD and CLK high
            events[fall] = 4  # only LOAD high
            last_rise, last_fall = rise, fall

        events[last_fall + latch] = 0
        ready = last_fall + latch + width
        events[ready] = 4

    data.append((ready, 0))
    directory = Path(__file__).resolve().parent
    with (directory / "signal.txt").open("w") as signal:
        changes = dict(data)
        pins = bit = 0
        previous = None
        for t in sorted(events.keys() | changes.keys()):
            pins = events.get(t, pins)
            bit = changes.get(t, bit)
            state = (pins | bit << 1) << 16
            if state != previous:
                print(t, f"{state:06x}", file=signal)
            previous = state
        print(ready + 1, "040000", file=signal)
    (directory / "msgs.json").write_text(json.dumps(msgs) + "\n")


if __name__ == "__main__":
    generate(sys.argv[1])
