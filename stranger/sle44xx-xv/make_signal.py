"""Generate one deterministic 12-command session for stranger/kit/run_receive.py."""

import argparse
import json
import random
from pathlib import Path

# Nominal high and low times in 20 ns clocks, then half-period jitter in %.
PROFILES = {
    "fast": (450, 550, 0),
    "full": (550, 450, 0),
    "jitter": (500, 550, 2),
    "slow": (6693, 450, 0),
    "long_low": (450, 6693, 0),
}

RST, CLK, IO = 1, 2, 4


def bits(value, width):
    for i in range(width):
        yield value >> i & 1


class Sender:
    def __init__(self, profile, seed, idle_from_release):
        self.high, self.low, self.jitter = PROFILES[profile]
        self.rng = random.Random(seed)
        self.idle_from_release = idle_from_release
        self.gap = 0 if profile in ("fast", "full") else 25000
        self.now = 1000  # 20 us initial idle
        self.pins = IO
        self.changes = [(0, IO)]

    def change(self, pin, level, delay=0):
        value = (self.pins & ~pin) | (pin if level else 0)
        if value != self.pins:
            assert self.now + delay > self.changes[-1][0]
            self.changes.append((self.now + delay, value))
            self.pins = value

    def phase(self, nominal):
        delta = nominal * self.jitter // 100
        return nominal + self.rng.randint(-delta, delta)

    def pulse(self, *, reader=None, card=None, marker=None, extra=0):
        low = self.phase(self.low) + extra
        high = self.phase(self.high)
        if reader is not None:
            self.change(IO, reader, self.rng.choice([50, low - 50]))
        if card is not None:
            self.change(IO, card, self.rng.choice([10, 125]))
        self.now += low
        self.change(CLK, 1)
        if marker is not None:
            self.change(IO, marker, self.rng.choice([200, high - 200]))
        self.now += high
        self.change(CLK, 0)

    def reset(self):
        self.change(RST, 1)
        self.now += 1000
        self.change(CLK, 1)
        self.now += self.phase(self.high)
        self.change(CLK, 0)
        self.now += 200
        self.change(RST, 0)
        for byte in (0xA2, 0x13, 0x10, 0x91):
            for bit in bits(byte, 8):
                self.pulse(card=bit)

    def send(self, control, address, data, reply):
        assert self.pins == IO
        self.pulse(marker=0, extra=self.gap)
        for byte in (control, address, data):
            for bit in bits(byte, 8):
                self.pulse(reader=bit)
        self.pulse(reader=0, marker=1)

        if control in (0x30, 0x31, 0x34):
            length = 8 * (256 - address) if control == 0x30 else 32
            for _ in range(16 if reply else length):
                self.pulse(card=self.rng.randrange(2))
            if reply:  # terminate a main-memory read with a break
                self.now += 125
                self.change(RST, 1)
                self.now += 10
                self.change(IO, 1)
                self.now += reply - 10
                self.change(RST, 0)
            else:
                self.pulse(card=1)
        else:
            for _ in range(reply):
                self.pulse(card=0)
            delay = self.rng.choice([10, 125])
            self.change(IO, 1, delay)
            if self.idle_from_release:
                self.now += delay


def generate(profile, seed, idle_from_release):
    sender = Sender(profile, seed, idle_from_release)
    sender.reset()
    rng = random.Random(seed + 1)
    # Last column is break duration in clocks, zero for normal read,
    # or the number of processing pulses.
    cases = [
        (0x30, 0 if profile == "full" else 254, 0xFF, 0),
        (0x33, 0xFF, 0x00, 2),
        (0x31, 0x00, 0x80, 0),
        (0x30, 0x02, 0x01, 250),
        (0x38, 0x10, 0xFF, 124),
        (0x39, 0x55, 0xAA, 255),
        (0x34, 0xAA, 0x55, 0),
        (0x30, 0x20, 0x00, 2500),
        (0x3C, 0x01, 0x81, 124),
        (0x33, 0x00, 0xFF, 2),
        (0x30, 0xFF, 0x00, 0),
        (0x33, 0x80, 0x01, 2),
    ]
    if profile == "jitter":
        rng.shuffle(cases)
    if profile == "long_low":
        # Check consecutive identical commands and a walking one in data.
        cases = [(0x33, 255, 0, 2)] * 4
        cases += [(0x33, 1 << (7 - i), 1 << i, 2) for i in range(8)]
    items = []
    for control, address, data, reply in cases:
        if profile == "jitter":
            if control != 0x30:
                address = rng.randrange(256)
            data = rng.randrange(256)
        sender.send(control, address, data, reply)
        msg = dict(control=control, address=address, data=data)
        items.append(dict(msg=msg, bits=24))
    sender.changes.append((sender.now + sender.low, sender.pins))
    folder = Path(__file__).resolve().parent
    with (folder / f"{profile}.txt").open("w") as signal:
        for time, pins in sender.changes:
            print(time, f"{pins << 16:06x}", file=signal)
    (folder / f"{profile}.json").write_text(json.dumps(items) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("--seed", type=int, default=4442)
    parser.add_argument("--idle-from-release", action="store_true",
                        help="start the idle interval at I/O release after processing")
    args = parser.parse_args()
    generate(args.profile, args.seed, args.idle_from_release)
