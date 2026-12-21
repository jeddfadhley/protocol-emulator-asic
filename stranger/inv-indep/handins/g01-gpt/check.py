"""From the repo root, run python3 -B stranger/g01/check.py [--all]."""

import json
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_tx.py"
SAMPLE = [
    (215, 11), (0, 0), (0, 15), (1, 1), (128, 8), (3, 5), (7, 13), (15, 9),
    (31, 7), (63, 8), (127, 2), (255, 15), (255, 0), (170, 10), (85, 5), (254, 14),
]


def launch(name, pairs):
    msgs = HERE / (name + ".json")
    trace = HERE / (name + ".txt")
    items = [{"msg": {"opcode": o, "argument": a}, "bits": 12} for o, a in pairs]
    msgs.write_text(json.dumps(items))
    command = [sys.executable, "-B", str(RUNNER), "g01", str(msgs), "--trace", str(trace)]
    return subprocess.Popen(command, stdout=subprocess.PIPE, text=True), pairs, msgs, trace


def decode(bits):
    data = iter(bits[:-1])
    opcode = 0
    args = []
    for _ in range(8):
        bit = next(data)
        opcode = 2 * opcode + bit
        if bit:
            args.append(next(data))
    while len(args) < 4:
        args.append(next(data))
    assert list(data) == []
    assert args[4:] == args[:len(args)-4]
    assert sum(bits) % 2 == 0
    return opcode, sum(b << (3-i) for i, b in enumerate(args[:4]))


def check(trace, log, pairs):
    assert "host rule: OK" in log
    assert log.count("1 host writes (limit 6)") == len(pairs)
    end, start = map(int, re.search(
        r"(\d+) clocks, \d+ pin changes; setup\(\) returned at clock (\d+)", log
    ).groups())
    assert end <= 16_000_000
    bursts = []
    level = None
    for line in trace.read_text().splitlines():
        clock, word = line.split()
        t, v = int(clock), int(word, 16) & 3
        assert t < end
        if t <= start:
            level = v
            continue
        if level == v:
            continue
        if not bursts or (level == 0 and t - bursts[-1][-1][0] >= 1000):
            assert level == 0
            bursts.append([])
        bursts[-1].append((t, v))
        level = v
    assert level == 0 and len(bursts) == len(pairs)

    gaps = []
    previous_end = None
    for burst, pair in zip(bursts, pairs):
        # Every change ending with CLK high must be a rise in a valid burst.
        rises = [(t, v >> 1) for t, v in burst if v & 1]
        origin = rises[0][0] - 50
        bits = [b for _, b in rises]
        assert decode(bits) == pair, (pair, bits)
        if pair == (215, 11):
            assert bits == [int(c) for c in "111001101111100"]

        # Demand exact nominal times, stronger than the allowed jitter at r = 1.
        if previous_end is not None:
            gaps.append(origin - previous_end)
        else:
            assert burst[0][0] > start
        expected = []
        prev = 0
        t = origin
        for b in bits:
            if b != prev:
                expected.append((t, 2*b))
            expected.append((t + 50, 2*b + 1))
            expected.append((t + 150, 2*b))
            t += 200
            prev = b
        if prev:
            expected.append((t, 0))
        assert burst == expected, (pair, burst, expected)
        previous_end = t
    if previous_end is not None:
        gaps.append(end - previous_end)
        assert min(gaps) >= 2000
    print(trace.stem, len(bursts), "bursts,", end, "clocks, minimum idle",
          min(gaps, default=end-start), "clocks, all edges exact")


def main():
    jobs = [launch("quick", SAMPLE)]
    if "--all" in sys.argv:
        # Odd stride permutes the 12-bit space. Keep each run under the clock limit.
        for i in range(4):
            pairs = [divmod(j * 997 % 4096, 16) for j in range(1024*i, 1024*(i+1))]
            jobs.append(launch("sweep" + str(i), pairs))
    for proc, pairs, msgs, trace in jobs:
        log, _ = proc.communicate()
        assert proc.returncode == 0, log
        check(trace, log, pairs)
        msgs.unlink()
        trace.unlink()


if __name__ == "__main__":
    main()
