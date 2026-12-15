"""Run from the repository root with python3 -B stranger/tdm_audio/check.py.

Generate sender events in ns, quantize the pins to chip clocks, and ask the
provided runner to compare complete messages. No hand-in code is imported.
"""

import json
import math
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"
MASK = 0xFFFFFFFF


def frames(rng):
    result = [[rng.getrandbits(32) for _ in range(8)] for _ in range(12)]
    result[0] = [0x80000000, 0, MASK, 1, 0x12345678, 0xAAAAAAAA, 0x800000, 0xFF800000]
    result[1] = [0] * 8
    result[2] = [MASK] * 8
    result[3] = [0x55555555, 0xAAAAAAAA, 0x7FFFFFFF, 0x80000000] * 2
    result[-1][-1] |= 1
    return result


def signal(messages, rng, ppm, duty, delay, width, lead, tail, phase, jitter):
    # A sync pulse begins on the capture before each slot 0 MSB.
    bits = [(0, 0)] * lead + [(1, 0)]
    for n, frame in enumerate(messages):
        for slot, word in enumerate(frame):
            for bit in range(31, -1, -1):
                offset = slot * 32 + 32 - bit
                fs = offset < width or (offset == 256 and n + 1 < len(messages))
                bits.append((int(fs), word >> bit & 1))
    bits.extend([(0, 0)] * tail)

    # Pin transitions become visible on the first chip edge at or after
    # their time. Update all three together if quantization collapses events.
    period = 1e9 / (12_288_000 * (1 + ppm * 1e-6))
    high = duty * period
    change = min(high + delay, 0.8 * period)
    start = 1004 * 20 + phase
    events = {0: 0}
    for i, (fs, data) in enumerate(bits):
        if jitter == "random":
            delta = rng.uniform(-0.5, 0.5)
        elif jitter == "alternate":
            delta = 0.5 if i % 2 else -0.5
        else:
            delta = 0
        rise = start + i * period + delta
        value = (fs << 1) | (data << 2)
        if i == 0:
            # The initial low interval has no preceding physical fall.
            update = math.ceil((rise - period + change) / 20)
        events[update] = value
        events[math.ceil(rise / 20)] = value | 1
        events[math.ceil((rise + high) / 20)] = value
        update = math.ceil((rise + change) / 20)
    events[update] = 0
    events[update + 1] = 0
    return "".join(f"{k} {v << 16:x}\n" for k, v in sorted(events.items()))


def cases(rng, extra):
    for name, timing in [
        ("fast", (100, 0.35, 0, 1, 0, 0)),
        ("slow", (-100, 0.65, 20, 128, 63, 8)),
    ]:
        for phase, jitter in [(0, "none"), (9.9, "random"), (19.9, "alternate")]:
            yield name, (*timing, phase, jitter), [0, 220]
    for i in range(extra):
        yield f"mixed-{i}", (
            rng.uniform(-100, 100), rng.uniform(0.35, 0.65), rng.uniform(0, 20),
            rng.randint(1, 128), rng.randint(0, 63), rng.randint(0, 8),
            rng.uniform(0, 20), "random",
        ), [220 if i % 2 else 0]
    # With no lead-in, force sync and clock to first appear together,
    # then force a one-sample high followed immediately by FS going low.
    yield "simultaneous", (0, 0.65, 20, 1, 0, 8, 19, "none"), [0, 220]
    yield "short-high", (0, 0.35, 0, 1, 0, 0, 2, "none"), [0, 220]


def run_cases(directory, extra):
    count = 0
    timing_rng = random.Random(48_000)
    msg_path = directory / "MSGS.json"
    sig_path = directory / "SIGNAL.txt"
    for seed, (name, timing, pads) in enumerate(cases(timing_rng, extra)):
        rng = random.Random(seed)
        messages = frames(rng)
        msg_path.write_text(json.dumps([{"msg": m, "bits": 256} for m in messages]))
        sig_path.write_text(signal(messages, rng, *timing))
        for pad in pads:
            run = subprocess.run([sys.executable, "-B", str(RUNNER), "tdm_audio",
                                  str(sig_path), str(msg_path), "--slow", str(pad)],
                                 stdout=subprocess.PIPE, text=True)
            print(name, timing, "pad", pad, flush=True)
            if run.returncode:
                print(run.stdout)
                raise SystemExit(run.returncode)
            print(run.stdout.split("\n", 1)[1].strip(), flush=True)
            count += 1
    print(f"{count} runs passed")


if __name__ == "__main__":
    with TemporaryDirectory(dir=HERE) as directory:
        run_cases(Path(directory), int(sys.argv[1]) if len(sys.argv) > 1 else 16)
