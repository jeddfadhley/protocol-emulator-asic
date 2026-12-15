"""Generate AC-link senders and run the kit from the repository root.

python3 -B stranger/ac97/check.py
Pass --slow 220 to repeat the suite with the slow host. The generated
files are kept beside this script if a case fails.
"""

import argparse
import json
import math
from pathlib import Path
import random
import subprocess
import sys


HERE = Path(__file__).parent


def messages(rng, count, mode):
    items = []
    for i in range(count):
        codec = i % 4
        cmd = rng.choice(["read", "write"] if codec else ["read", "write", None])
        mask = rng.randrange(1024)
        if mode == "sparse":
            codec, cmd, mask = 1 + i % 3, "read", 0
        elif mode == "full":
            codec, cmd, mask = 0, "write", 1023
        elif mode == "single":
            codec, cmd, mask = 0, None, 1 << (i % 10)
        elif i == 0:
            codec, cmd, mask = 0, "write", 0x200
        elif i in (1, 2, 3):
            cmd, mask = ("write" if i == 2 else "read"), 0
        elif i == 4:
            cmd, mask = "read", 0
        elif i == 5:
            cmd, mask = "write", 1023

        bits = 14
        slots = [0] * 12
        if cmd:
            bits += 8
            slots[0] = ((cmd == "read") << 19) | (rng.randrange(64) << 13)
            if cmd == "write":
                bits += 16
                slots[1] = rng.getrandbits(16) << 4
            if not codec:
                mask |= 0x800 if cmd == "read" else 0xC00
        for j in range(2, 12):
            if mask & (1 << (11 - j)):
                width = 16 if j == 11 else 20
                bits += width
                value = rng.getrandbits(width)
                if mode == "full" and i < 4:
                    value = [0, 0xFFFFF, 0xAAAAA, 0x55555][i] & ((1 << width) - 1)
                slots[j] = value << (20 - width)
        if i == 0 and mode == "mixed":
            slots[:3] = [0x02000, 0x12340, 0xFFFF0]  # TASK.md example
        items.append(dict(msg=dict(codec=codec, valid=mask, slots=slots), bits=bits))
    return items


def signal(items, rng, ppm, phase, duty, launch, lead, tail, jitter):
    data = ""
    for item in items:
        m = item["msg"]
        tag = 0x8000 | (m["valid"] << 3) | m["codec"]
        data += f"{tag:016b}" + "".join(f"{v:020b}" for v in m["slots"])

    # Times in ns. Quantize the event times only after computing all
    # continuous clock and data edges, retaining the fractional phase.
    period = 1e9 / (12_288_000 * (1 + ppm * 1e-6))
    cycles = lead + 1 + len(data) + tail
    rises = [40 + phase + i * period + rng.uniform(-jitter, jitter)
             for i in range(cycles + 1)]
    events = []
    sync_at = None
    falls = []
    for i in range(cycles):
        start, end = rises[i:i + 2]
        earliest = max(start + 32.56, end - 48.84)
        latest = min(start + 48.84, end - 32.56)
        fraction = {"short": 0, "long": 1, "half": 0.5,
                    "alternate": i % 2, "random": rng.random()}[duty]
        fall = earliest + fraction * (latest - earliest)
        falls.append(math.ceil(fall / 20))
        pos = i - lead
        sync = 0 <= pos < len(data) and pos % 256 < 16
        bit = int(data[pos - 1]) if 1 <= pos <= len(data) else 0
        events.extend([(start, 1, 1), (fall, 1, 0)])
        for pin, level in [(0, sync), (2, bit)]:
            delay = {"early": 0, "late": 1, "random": rng.random(),
                     "alternate": i % 2}[launch]
            when = start + delay * (fall - start - 10)
            events.append((when, pin, level))
            if pos == 0 and pin == 0:
                sync_at = math.ceil(when / 20)

    samples = {}
    value = 0
    for t, pin, level in sorted(events):
        value = (value & ~(1 << pin)) | (int(level) << pin)
        samples[math.ceil(t / 20)] = value
    lines = ["0 0"]
    prev = 0
    for tick, value in samples.items():
        if value != prev:
            lines.append(f"{tick} {value << 16:x}")
            prev = value
    assert prev == 0
    lines.append(f"{math.ceil(rises[-1] / 20)} 0")
    return "\n".join(lines) + "\n", falls[lead] - sync_at, min(
        b - a for a, b in zip(falls, falls[1:]))


def cases():
    for ppm in (-100, 100):
        for duty in ("short", "long"):
            for launch in ("early", "late"):
                yield "full", 16, ppm, 7.25, duty, launch, 4, 1, 0
    yield "sparse", 10, 0, 0, "half", "late", 64, 16, 0
    yield "single", 10, 0, 19.99, "alternate", "early", 64, 1, 0
    for i in range(7):
        yield ("mixed", 10 + i, [-100, 0, 100][i % 3], 3.25 * i,
               "alternate" if i % 2 else "random", "random" if i % 2 else "alternate",
               4 + i * 10, 1 + 2 * i, 0.375)
    # SYNC appears on the fall, the next rise is two ticks later,
    # and the first two falls carrying tag bits are three then five ticks apart
    # from their respective predecessors.
    yield "mixed", 16, 0, 16, "alternate", "late", 5, 1, 0
    yield "mixed", 16, 100, 0, "short", "late", 4, 16, 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slow", type=int, default=0)
    args = parser.parse_args()
    wire = HERE / "check-signal.txt"
    truth = HERE / "check-messages.json"
    for seed, (mode, count, *timing) in enumerate(cases()):
        rng = random.Random(seed)
        items = messages(rng, count, mode)
        text, sync_gap, min_gap = signal(items, rng, *timing)
        wire.write_text(text)
        truth.write_text(json.dumps(items))
        run = subprocess.run([sys.executable, "-B", "stranger/kit/run_receive.py", "ac97",
                              wire, truth, "--slow", str(args.slow)],
                             stdout=subprocess.PIPE, text=True)
        if run.returncode:
            print(run.stdout)
            raise SystemExit(f"failed {seed} {mode} {timing}")
        print(seed, mode, "SYNC-to-fall", sync_gap, "min fall spacing", min_gap,
              *run.stdout.splitlines()[1:], sep=" | ", flush=True)
    wire.unlink()
    truth.unlink()


if __name__ == "__main__":
    main()
