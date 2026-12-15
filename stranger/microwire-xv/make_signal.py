"""Generate a local Microwire test for run_receive.py.

Usage: python3 stranger/microwire/make_signal.py [fast|slow|mixed|stream|poll|wrap]
"""

import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
rng = random.Random(9346)
changes = {0: 8}
messages = []
now = 0


def interval(low, high):
    if mode in ("fast", "stream", "wrap"):
        return low
    if mode == "slow":
        return high
    return rng.randint(low, high)


def drive(t, cs=0, sk=0, di=0, do=1):
    changes[t] = cs | sk << 1 | int(di) << 2 | do << 3


def send(command, data="", read=0, busy=0):
    global now
    payload = command + data + "0" * read
    messages.append({"msg": payload, "bits": len(payload)})
    half = interval(13, 100)

    def period():
        if mode != "mixed":
            return half
        return rng.randint(max(13, half - half // 10), min(100, half + half // 10))

    now += interval(13, 500) if now else interval(1000, 2000)
    drive(now - 1, di=1)
    drive(now, 1, di=1)
    now += interval(5, 205)
    bits = "1" + payload
    dout = 1
    for index, bit in enumerate(bits):
        drive(now, 1, 1, bit, dout)
        high = period()
        now += high
        if read and index >= len(command):
            dout = 0 if index == len(command) else rng.getrandbits(1)
        drive(now, 1, 0, bit, dout)
        if index + 1 < len(bits):
            low = period()
            drive(now + interval(0, low - 5), 1, 0, bits[index + 1], dout)
            now += low
    now += interval(1, high)
    drive(now)
    if busy:
        ready = now + busy
        now += interval(13, 500)
        drive(now, 1)
        drive(now + interval(0, 12), 1, do=0)
        drive(ready, 1)
        now = ready + interval(5, 500)
        drive(now)


def random_bits(width):
    return format(rng.getrandbits(width), f"0{width}b")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "mixed"
    if mode == "wrap":
        # Two-word reads, with a one-word command so a read straddles RAM wrap.
        send("00110000")
        for i in range(550):
            send("10" + random_bits(7), read=8)
    elif mode == "stream":
        for i in range(1150):
            send(("0011" if i % 2 else "0000") + random_bits(4))
    elif mode == "poll":
        send("01111111", "0001001000110100", busy=50_000)
        send("11" + "1" * 11, busy=300_000)
        send("0010" + random_bits(5), busy=50_000)
        send("0001" + random_bits(8), "1" * 16, busy=750_000)
        send("10" + "0" * 10, read=32)
    elif mode in ("fast", "slow", "mixed"):
        for width in (16, 8):
            for size in range(5):
                addr = 6 + size + (width == 8)
                send("0000" + "0" * (addr - 2))
                send("0011" + random_bits(addr - 2))
                for words in (1, 2):
                    send("10" + random_bits(addr), read=words * width)
        if mode == "mixed":
            send("01" + random_bits(11), random_bits(8), busy=50_000)
            send("0001" + "0" * 4, "0" * 16, busy=50_000)
    else:
        raise ValueError(mode)

    with (HERE / "signal.txt").open("w") as f:
        prev = None
        for t, value in sorted(changes.items()):
            if value != prev:
                print(t, f"{value << 16:06x}", file=f)
                prev = value
        print(now + 1, "080000", file=f)
    (HERE / "messages.json").write_text(json.dumps(messages) + "\n")
