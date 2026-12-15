"""Local test only. Run with Python 3 from the repository root, without -O."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def suites():
    yield "patterns", [
        (0, []), (5, [128]), (0, [0]), (15, [255]), (0, [0]*15),
        (15, [255]*15), (0, [0, 1, 2, 3]), (8, [85, 170]*7),
        (4, [128, 64, 32, 16, 8, 4, 2, 1]), (1, [1]*15),
        (15, list(range(240, 255))), (15, [0]*15), (10, [0x24]*9),
        (3, [0x80]*10), (7, [0xfe, 0, 255]*5), (0, []),
    ]
    yield "long", [(a, list(range(a*15, a*15+15))) for a in range(16)]
    yield "empty", []
    rng = random.Random(0xf04b)
    yield "cover", [(a, [rng.randrange(256) for _ in range(n)])
                    for a in range(16) for n in range(16)]


def decode(steps):
    assert steps.startswith("FFFF")
    close = re.search("R{4,}", steps[4:])
    assert close
    run_end = 4 + close.end()
    park = steps[run_end:]
    assert park in ("", "F", "FF", "FFF")
    body = steps[4:run_end-4]
    bits = []
    zeros = 0
    for s in body:
        if zeros == 3:
            assert s == "F"
            zeros = 0
            continue
        bits.append(int(s == "F"))
        zeros = zeros + 1 if s == "R" else 0
    assert zeros < 3 and len(bits) >= 16 and len(bits) % 8 == 0
    frame = [sum(b << j for j, b in enumerate(bits[i:i+8]))
             for i in range(0, len(bits), 8)]
    assert frame[0] % 16 == len(frame) - 2
    c = 0
    for value in frame[:-1]:
        c = (2*c + (c >= 128) + value) % 256
    assert frame[-1] == c
    msg = {"addr": frame[0] >> 4, "data": frame[1:-1]}
    return msg, len(park), len(close.group()), body.endswith("RRRF")


def verify(trace, log, expected):
    assert "host rule: OK" in log
    end, start = map(int, re.search(
        r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", log).groups())
    assert end <= 16_000_000
    old = last = None
    gaps, frames = [], []
    for row in trace.splitlines():
        t, v = row.split()
        t, new = int(t), int(v, 16) & 3
        if t <= start:
            old = new
            continue
        if old == new:
            continue
        if last is None or t - last >= 500:
            assert old == 3
            gap = t - (start if last is None else last)
            assert gap >= 1500
            gaps.append(gap)
            frames.append([])
        else:
            assert t - last == 50, (t, t - last)
        changed = new ^ old
        assert changed in (1, 2)
        # The spec defines F by which wire changed and prior equality.
        forward = (changed == 1) == (old in (0, 3))
        frames[-1].append(("F" if forward else "R", "A" if changed == 1 else "B"))
        old, last = new, t
    assert old == 3 and end - (last if last is not None else start) >= 1500
    assert len(frames) == len(expected)
    parks, runs, final_stuff = set(), set(), 0
    for edges, target in zip(frames, expected):
        steps, wires = map("".join, zip(*edges))
        msg, park, run, stuffed = decode(steps)
        assert msg == target, (msg, target)
        if target == {"addr": 5, "data": [128]}:
            assert wires == "ABAB" "AABAABBBB" "ABBBABBBAA" "AAABAABBA" "BABA"
        parks.add(park)
        runs.add(run)
        final_stuff += stuffed
    print(len(frames), "frames,", sum(map(len, frames)), "edges,", end, "clocks,",
          "first gap", gaps[:1], "min between", min(gaps[1:], default=None),
          "parks", sorted(parks), "runs", sorted(runs), "final stuff", final_stuff)


def main():
    scratch = HERE / "check-output"
    scratch.mkdir()
    for name, cases in suites():
        messages = [{"addr": a, "data": data} for a, data in cases]
        items = [{"msg": msg, "bits": 4 + 8*len(msg["data"])} for msg in messages]
        source = scratch / (name + ".json")
        trace = scratch / (name + ".txt")
        source.write_text(json.dumps(items))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f04b", source,
             "--trace", trace], text=True)
        print(name, end=" ")
        verify(trace.read_text(), log, messages)
        source.unlink()
        trace.unlink()
    scratch.rmdir()


if __name__ == "__main__":
    main()
