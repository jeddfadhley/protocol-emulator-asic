"""Run from repository root with python3 -B stranger/f04b/check.py."""

from collections import Counter
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


def cases():
    rng = random.Random(404)
    yield []
    yield [{"addr": 5, "data": [128]}]
    yield [{"addr": a, "data": [rng.randrange(256) for _ in range(a)]}
           for a in range(16)]
    yield [{"addr": a, "data": []} for a in range(16)]
    yield [{"addr": a, "data": [x] * 15}
           for a, x in enumerate([255, 0, 127, 128, 1, 254, 85, 170,
                                  248, 7, 16, 126, 129, 252, 63, 255])]
    for start in (0, 128):
        yield [{"addr": a, "data": list(range(i, i + 8))}
               for a in range(16) for i in [start + 8 * a]]


def decode(steps):
    assert steps.startswith("FFFF")
    first = steps.index("RRRR", 4)
    end = first + 4
    while end < len(steps) and steps[end] == "R":
        end += 1
    park = steps[end:]
    assert len(park) <= 3 and park == "F" * len(park)
    body = steps[4:end - 4]
    zeros = 0
    bits = []
    for step in body:
        if zeros == 3:
            assert step == "F"
            zeros = 0
            continue
        bits.append(int(step == "F"))
        zeros = zeros + 1 if step == "R" else 0
    assert zeros < 3 and len(bits) >= 16 and len(bits) % 8 == 0
    frame = [sum(b << k for k, b in enumerate(bits[i:i+8]))
             for i in range(0, len(bits), 8)]
    header, *data, check = frame
    assert header & 15 == len(data)
    c = 0
    for x in frame[:-1]:
        c = (c * 2 + (c >> 7) + x) % 256
    assert c == check, (frame, c)
    return {"addr": header >> 4, "data": data}, len(park)


def verify(changes, start, stop, messages):
    state = last = None
    frames = []
    gaps = []
    for t, value in changes:
        new = value & 3
        if t <= start:
            state = new
            continue
        if new == state:
            continue
        if last is None or t - last >= 500:
            assert state == 3
            frames.append("")
            gaps.append(t - (last if last is not None else start))
        else:
            assert t - last == 50, (last, t)
        changed = new ^ state
        assert changed in (1, 2)
        forward = (changed == 1) == (state in (0, 3))
        frames[-1] += "F" if forward else "R"
        last, state = t, new
    assert state == 3
    gaps.append(stop - (last if last is not None else start))
    assert min(gaps) >= 1500
    results = [decode(f) for f in frames]
    assert [m for m, _ in results] == messages
    if messages == [{"addr": 5, "data": [128]}]:
        # Continuous stuffing. H ends in zero, so 0x80 starts RR F(stuff).
        assert frames == ["FFFF" + "FRRRFFRFR" + "RRFRRRFRRF" + "RFRRRFFRR" + "RRRR"]
    print(f"{len(frames)} frames, {sum(map(len, frames))} edges, "
          f"minimum gap {min(gaps)}, parking counts {dict(Counter(n for _, n in results))}")


def run(messages, folder):
    inputs = folder / "messages.json"
    trace = folder / "trace.txt"
    inputs.write_text(json.dumps([{"msg": m, "bits": 4 + 8 * len(m["data"])}
                                  for m in messages]))
    result = subprocess.check_output(
        [sys.executable, "-B", "stranger/kit/pio_check.py", "stranger/kit/run_tx.py",
         "f04b", inputs, "--trace", trace], text=True)
    assert "host rule: OK" in result and "PLAIN-PIO RULE: OK" in result
    stop = int(re.search(r"(\d+) clocks,", result)[1])
    start = int(re.search(r"setup\(\) returned at clock (\d+)", result)[1])
    verify([(int(t), int(v, 16)) for t, v in
            (row.split() for row in trace.read_text().splitlines())], start, stop, messages)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
        for batch in cases():
            run(batch, Path(directory))
