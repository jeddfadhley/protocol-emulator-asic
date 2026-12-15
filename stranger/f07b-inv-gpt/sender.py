"""Write signal.txt and msgs.json beside this file, for run_receive.py."""
import json
import random
import sys
from pathlib import Path


def crc(values):
    c = 255
    for value in values:
        c ^= value
        for _ in range(8):
            c = ((c << 1) ^ (0x1D if c & 128 else 0)) & 255
    return c


def digits(tag, data, corrupt=False):
    check = crc([tag] + data) ^ int(corrupt)
    bits = f"{tag:04b}" + "".join(f"{b:08b}" for b in data + [check])
    return [int(bits[i:i+2], 2) for i in range(0, len(bits), 2)]


class Signal:
    def __init__(self, mode, rng):
        self.mode, self.rng = mode, rng
        self.events = [(0, 0)]
        self.expected = []
        self.scale = {"fast": .97, "slow": 1.03, "jitter": rng.uniform(.97, 1.03)}.get(mode)
        self.time = 0

    def edge(self, mask, interval=None):
        if self.scale:
            delta = self.rng.randint(1000, 2500) if interval == "gap" else 50
            self.time += delta * self.scale
            stamp = round(self.time) + self.rng.randint(-2, 2)
        else:
            if interval == "gap":
                interval = 500
            if interval is None:
                interval = {"min": 30, "max": 150, "mixed": self.rng.randint(30, 150)}.get(self.mode, 50)
            stamp = self.events[-1][0] + interval
        self.events.append((stamp, self.events[-1][1] ^ mask))

    def frame(self, tag, data, *, expect=True, corrupt=False, trim=0, extra=(),
              gap="gap", first=1, tail=True, intervals=None):
        if expect:
            msg = dict(tag=tag, data=data)
            self.expected.append(dict(msg=msg, bits=4 + 8 * len(data)))
        ds = digits(tag, data, corrupt)
        ds = ds[:len(ds)-trim] + list(extra)
        k = 0
        mask = first
        for d in ds + ([None, None] if tail else []):
            n = d + 1 if d is not None else 5 if self.events[-1][1] & mask else 6
            for _ in range(n):
                interval = gap if k == 0 else (intervals or {}).get(k)
                self.edge(mask, interval)
                k += 1
            mask = 3 - mask

    def write(self):
        here = Path(__file__).parent
        events = self.events + [(self.events[-1][0] + 1, self.events[-1][1])]
        (here / "signal.txt").write_text("".join(f"{t} {levels << 16:x}\n" for t, levels in events))
        (here / "msgs.json").write_text(json.dumps(self.expected))


def generate(mode, seed=7):
    assert crc([9]) == 0x31 and crc([0x31, 0x32, 0x33]) == 0x9D
    rng = random.Random(seed)
    s = Signal(mode, rng)
    if mode == "example":
        s.frame(9, [], gap=1)
        assert len(s.events) == 25 and s.events[-1] == (1151, 0)
    elif mode == "errors":
        s.frame(9, [])
        s.frame(2, [11, 128], expect=False, corrupt=True)
        s.frame(5, [255], expect=False, intervals={2: 29})
        s.frame(15, [], expect=False, gap=499)
        s.frame(8, [], expect=False, first=2)
        s.frame(7, [2], expect=False, tail=False)
        s.frame(0, [7], expect=False, trim=2)
        s.frame(7, [], expect=False, trim=4)
        s.frame(12, [251] * 15, expect=False)
        s.frame(1, [1], expect=False)
        s.edge(1)
        s.edge(1)
        s.frame(2, [], expect=False)
        s.events.pop()
        s.frame(5, [0, 255, 92])
    elif mode == "capacity":
        for tag in range(16):
            s.frame(tag, [tag * 17] * 14)
    else:
        for tag in range(16):
            n = tag if tag < 15 else 14
            if mode == "min":
                data = [0] * n
            elif mode == "max":
                data = [255] * n
            else:
                data = [rng.randrange(256) for _ in range(n)]
            s.frame(tag, data, gap=1 if not tag else "gap")
    return s


if __name__ == "__main__":
    generate(*sys.argv[1:2], **({"seed": int(sys.argv[2])} if len(sys.argv) > 2 else {})).write()
