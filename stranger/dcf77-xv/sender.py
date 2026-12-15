"""Create SIGNAL.txt and MSGS.json for run_receive.py in this folder."""
import argparse
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
SECOND = 50_000


def message(special, call, summer, cest, leap, minute, hour, day, weekday, month, year):
    return dict(special=special, call=call, summer_announce=summer, cest=cest,
                cet=1 - cest, leap_announce=leap, minute=minute, hour=hour,
                day=day, weekday=weekday, month=month, year=year)


EXAMPLE = message(5, 0, 0, 1, 0, 7, 13, 29, 4, 2, 24)
HIGH = message(16383, 1, 1, 0, 1, 59, 23, 31, 5, 12, 99)
LOW = message(0, 0, 0, 0, 0, 0, 0, 1, 6, 1, 0)
MIXED = message(0x2AAA, 0, 1, 1, 1, 40, 20, 30, 7, 10, 22)


def encode(msg):
    def bits(value, size):
        return [(value >> i) & 1 for i in range(size)]

    def decimal(name, size):
        tens, units = divmod(msg[name], 10)
        return bits(units, 4) + bits(tens, size - 4)

    def checked(data):
        return data + [sum(data) % 2]

    flags = [msg[name] for name in ("call", "summer_announce", "cest", "cet", "leap_announce")]
    date = decimal("day", 6) + bits(msg["weekday"], 3) + decimal("month", 5) + decimal("year", 8)
    frame = ([0] + bits(msg["special"], 14) + flags + [1] +
             checked(decimal("minute", 7)) + checked(decimal("hour", 6)) + checked(date))
    assert len(frame) == 59
    return frame


def signal(messages, timing):
    rng = random.Random(77)
    origin = {"early": 85500, "late": 87000}.get(timing, 86250)
    yield 0, 0
    for m, msg in enumerate(messages):
        for s, bit in enumerate(encode(msg)):
            if timing == "early":
                offset, width = -500, 4000 + 5000 * bit
            elif timing == "late":
                offset, width = 500, 6000 + 5000 * bit
            elif timing == "close":
                offset = 500 if (s + m) % 2 == 0 else -500
                width = 6000 + 3000 * bit
            else:
                offset = rng.randint(-500, 500)
                width = rng.randint(4000, 6000) + 5000 * bit
            rise = origin + (60 * m + s) * SECOND + offset
            yield rise, 1 << 16
            yield rise + width, 0
    yield origin + 60 * len(messages) * SECOND, 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cases = {"early": [LOW], "late": [HIGH], "close": [EXAMPLE, HIGH, LOW],
             "random": [MIXED, EXAMPLE]}
    parser.add_argument("timing", choices=cases)
    timing = parser.parse_args().timing
    messages = cases[timing]
    (HERE / "SIGNAL.txt").write_text("".join(
        f"{clock} {value:x}\n" for clock, value in signal(messages, timing)))
    (HERE / "MSGS.json").write_text(json.dumps([{"msg": msg, "bits": 54} for msg in messages]))
