"""Generate a pair of run_receive.py inputs beside this file."""

import argparse
import json
import random
from pathlib import Path


def messages(count, pattern, rng):
    special = [0, 0xffffff, 1, 0x800000, 0x555555, 0xaaaaaa, 0x123456, 0xabcdef]
    for frame in range(count):
        c = 0 if frame == 0 or pattern == "zero" else rng.randrange(2)
        msg = {}
        for channel in (1, 2):
            k = 2 * frame + channel - 1
            if pattern == "zero":
                audio = v = u = 0
            elif pattern == "ones":
                audio, v, u = 0xffffff, 1, 1
            elif pattern == "mixed" and k < len(special):
                audio, v, u = special[k], k & 1, (k >> 1) & 1
            else:
                audio, v, u = rng.getrandbits(24), rng.randrange(2), rng.randrange(2)
            msg[f"ch{channel}"] = dict(audio=audio, v=v, u=u, c=c)
        yield {"msg": msg, "bits": 54}


def levels(items):
    for i, item in enumerate(items):
        first = "11101000" if i == 0 else "11100010"
        for channel, preamble in (("ch1", first), ("ch2", "11100100")):
            yield from map(int, preamble)
            data = item["msg"][channel]
            bits = [(data["audio"] >> b) & 1 for b in range(24)]
            bits.extend([data["v"], data["u"], data["c"]])
            bits.append(sum(bits) % 2)
            line = 0
            for bit in bits:
                line ^= 1
                yield line
                line ^= bit
                yield line
            assert line == 0
    yield from (1, 1, 1, 0)


def edges(items, args):
    rng = random.Random(args.seed + 1000)
    phase = rng.uniform(-0.25, 0.25)
    last, last_ui, last_clock = 0, 0, 0
    yield 0, 0
    for ui, line in enumerate(levels(items)):
        if line == last:
            continue
        offset = {"none": 0, "random": rng.uniform(-0.025, 0.025),
                  "early": -0.025 if line else 0.025,
                  "late": 0.025 if line else -0.025}[args.jitter]
        ideal = args.idle + phase + ui * args.ui
        clock = round(ideal + offset * args.ui)
        if ui:
            span = ui - last_ui
            # At 8.13 a 3-UI run can just round down to 23. Keep the
            # explicit pulse bounds on the sheet by removing that jitter.
            if span == 3 and clock - last_clock < 24:
                clock = round(ideal)
            assert clock - last_clock in {1: (7, 8, 9), 2: (15, 16, 17),
                                          3: (24, 25)}[span]
        else:
            assert clock == args.idle
        yield clock, line << 16
        last, last_ui, last_clock = line, ui, clock
    yield last_clock + args.tail, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui", type=float, default=50e6 / 6144000)
    parser.add_argument("--idle", type=int, default=1250)
    parser.add_argument("--count", type=int, choices=range(10, 17), default=16)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--tail", type=int, default=1)
    parser.add_argument("--pattern", choices=["mixed", "zero", "ones", "random"],
                        default="mixed")
    parser.add_argument("--jitter", choices=["none", "random", "early", "late"],
                        default="random")
    args = parser.parse_args()
    items = list(messages(args.count, args.pattern, random.Random(args.seed)))
    folder = Path(__file__).resolve().parent
    (folder / "MSGS.json").write_text(json.dumps(items) + "\n")
    (folder / "SIGNAL.txt").write_text("".join(
        f"{clock} {value:x}\n" for clock, value in edges(items, args)))


if __name__ == "__main__":
    main()
