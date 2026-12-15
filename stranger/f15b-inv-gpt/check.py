"""Offline check of run_tx.py traces. Run from the repository root with python3 -B."""
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def decode(changes, start, end):
    """Decode by changed wire and edge polarity. Require exact nominal intervals."""
    rest = None
    events = []
    for t, value in changes:
        pins = value & 3
        if t <= start:
            rest = previous = pins
        elif pins != previous:
            wire = previous ^ pins
            assert wire in (1, 2) and t < end, (t, previous, pins)
            events.append((t, wire, bool(pins & wire), pins))
            previous = pins
    assert rest == 2
    if events:
        assert end - events[-1][0] >= 400

    frames = []
    for event in events:
        if not frames or event[0] - frames[-1][-1][0] >= 400:
            if frames:
                assert event[0] - frames[-1][-1][0] >= 800
            frames.append([])
        frames[-1].append(event)

    messages = []
    for frame in frames:
        assert 20 <= len(frame) <= 132 and len(frame) % 8 == 4
        assert frame[-1][3] == rest
        data = []
        for i in range(0, len(frame), 2):
            t, wire, up, level = frame[i]
            r, back, rise, idle = frame[i + 1]
            if i:
                assert t - frame[i - 1][0] == 50
            assert level == (3 if up else 0)
            assert idle in (1, 2) and rise != up
            cross = back != wire
            if i == 0:
                assert up and not cross and r - t == 150
            elif i == len(frame) - 2:
                assert not up and r - t == 150
            else:
                assert r - t == 50
                if (i - 2) % 8 == 0:
                    data.append(0)
                data[-1] = (data[-1] << 2) | (up << 1) | cross
        check = data.pop()
        assert check == sum(17 + k * b for k, b in enumerate(data, 1)) % 256
        messages.append(data)
    return messages


def check_run(name, messages):
    inputs = HERE / (name + ".json")
    trace = HERE / (name + ".txt")
    inputs.write_text(json.dumps([dict(msg=m, bits=8 * len(m)) for m in messages]))
    log = subprocess.check_output(
        [sys.executable, "-B", "stranger/kit/run_tx.py", "f15b", str(inputs),
         "--trace", str(trace)], text=True)
    assert "host rule: OK" in log
    end, count, start = map(int, re.search(
        r"(\d+) clocks, (\d+) pin changes; setup\(\) returned at clock (\d+)", log).groups())
    changes = [(int(t), int(v, 16)) for t, v in
               (line.split() for line in trace.read_text().splitlines())]
    assert len(changes) == count
    assert decode(changes, start, end) == messages
    print(name, len(messages), "messages OK,", end, "clocks,", count, "pin changes", flush=True)


if __name__ == "__main__":
    check_run("idle", [])
    check_run("examples", [[78], [1, 2, 3]])
    check_run("lengths", [list(range(n)) for n in range(1, 16)])
    check_run("maximum", [[b] * 15 for b in
              (0, 255, 85, 170, 1, 2, 4, 8, 16, 32, 64, 128, 27, 228, 255, 0)])
    check_run("singles", [[b] for b in range(256)])
    # Each position covers all 256 bytes since its multiplier is odd.
    check_run("positions", [[(b * (2 * i + 1) + i * i) % 256 for i in range(15)]
                            for b in range(256)])
