"""Local sender for run_receive.py. Run with smoke, sweep, wrap, or mixed."""

import json
import random
import sys
from pathlib import Path


class Sender:
    def __init__(self):
        self.rng = random.Random(0x5E6A)
        self.clock = 0
        self.level = None
        self.signal = []
        self.messages = []

    def hold(self, a, b, clocks):
        level = (a | b << 1) << 16
        if level != self.level:
            self.signal.append(f"{self.clock} {level:x}\n")
            self.level = level
        self.clock += clocks

    def frame(self, message, period, timing, gap):
        data = message["data"]
        self.messages.append({"msg": message, "bits": 32 * (1 + len(data))})
        header = (message["command"] << 24 | message["recipient"] << 16 |
                  message["sender"] << 8 | len(data))
        octets = []
        checksum = 0
        for word in [header] + data:
            for shift in range(0, 32, 8):
                byte = (word >> shift) & 255
                octets.append(byte)
                checksum ^= byte
        octets.append(checksum)
        bits = [(byte >> i) & 1 for byte in octets for i in range(7, -1, -1)]

        half = period // 2
        self.hold(1, 1, gap)
        self.hold(0, 1, half)
        for _ in range(4):
            self.hold(0, 0, period - half)
            self.hold(0, 1, half)
        self.hold(1, 1, half)
        self.hold(1, bits[0], period - half)

        for i, bit in enumerate(bits):
            t = period
            if timing == "jitter":
                delta = period // 10
                t = self.rng.randint(max(24, t - delta), min(50, t + delta))
            low, high = (t + 3) // 4, t // 2
            if timing == "short":
                hold = low
            elif timing == "long":
                hold = high
            else:
                hold = self.rng.randint(low, high)
            if i % 2 == 0:
                self.hold(0, bit, hold)
                self.hold(bits[i + 1], 1, t - hold)
            else:
                self.hold(bit, 0, hold)
                if i + 1 < len(bits):
                    self.hold(1, bits[i + 1], t - hold)

        self.hold(1, 0, half)
        for _ in range(2):
            self.hold(0, 0, period - half)
            self.hold(1, 0, half)

    def random_message(self, length):
        return dict(command=self.rng.randrange(256), recipient=self.rng.randrange(256),
                    sender=self.rng.randrange(256),
                    data=[self.rng.getrandbits(32) for _ in range(length)])

    def save(self, name):
        self.hold(1, 1, 1)
        self.signal.append(f"{self.clock} {self.level:x}\n")
        base = Path(__file__).resolve().parent / name
        base.with_suffix(".txt").write_text("".join(self.signal))
        base.with_suffix(".json").write_text(json.dumps(self.messages))


def generate(case):
    tx = Sender()
    if case == "smoke":
        tx.frame(dict(command=3, recipient=0, sender=32, data=[0x12345678]),
                 25, "jitter", 1)
        tx.frame(dict(command=0, recipient=0, sender=0, data=[]), 24, "short", 100)
        tx.frame(dict(command=255, recipient=255, sender=255,
                      data=[0, 0xffffffff, 0xaaaaaaaa, 0x55555555]),
                 50, "long", 10000)
    elif case == "sweep":
        for t in range(24, 51):
            for mode, gap in [("short", 100), ("long", 10000), ("jitter", 200)]:
                tx.frame(tx.random_message(t % 4), t, mode, gap)
    elif case == "wrap":
        for n in (255, 255, 255):
            tx.frame(tx.random_message(n), 24, "short", 100)
    elif case == "mixed":
        for n in (0, 1, 127, 128, 2, 254, 255, 0, 3):
            tx.frame(tx.random_message(n), tx.rng.randint(24, 50), "jitter",
                     tx.rng.randint(100, 10000))
    else:
        raise ValueError(case)
    tx.save(case)


if __name__ == "__main__":
    generate(sys.argv[1])
