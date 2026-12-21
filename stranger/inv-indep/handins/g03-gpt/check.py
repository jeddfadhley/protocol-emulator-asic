"""Run from the repository root with python3 stranger/g03/check.py."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def expected_edges(msg):
    """Generate the changes (tick, wire) from the four 8N1 characters."""
    edges = []
    for i, start in enumerate((0, 1100, 2200, 3300)):
        pair = msg[i] + 16 * msg[(i + 1) % 4]
        cells = [0] + [(pair >> k) & 1 for k in range(8)] + [1]
        previous = 1
        for cell, level in enumerate(cells):
            if level != previous:
                edges.append((start + 200 * cell, i % 2))
            previous = level
    return sorted(edges)


def check(msgs, changes, setup_end, end):
    """Require exact nominal timing, a sufficient condition with scale 1."""
    previous = 3
    groups = []
    for t, pins in changes:
        value = pins & 3
        delta = previous ^ value
        previous = value
        if t <= setup_end:
            assert value == 3, ("initial idle", t)
        elif delta:
            assert delta in (1, 2), ("simultaneous", t)
            if not groups or t - groups[-1][-1][0] >= 2000:
                groups.append([])
            groups[-1].append((t, delta - 1))

    assert len(groups) == len(msgs), (len(groups), len(msgs))
    earliest = setup_end
    for edges, msg in zip(groups, msgs):
        start = edges[0][0]
        assert start >= earliest, ("short period", start, earliest)
        actual = [(t - start, wire) for t, wire in edges]
        assert actual == expected_edges(msg), (msg, actual, expected_edges(msg))
        earliest = start + 7300
    assert previous == 3 and earliest <= end <= 16_000_000
    return [g[0][0] for g in groups]


def run(msgs):
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        inputs = Path(tmp) / "messages.json"
        trace = Path(tmp) / "trace.txt"
        inputs.write_text(json.dumps([{"msg": m, "bits": 16} for m in msgs]))
        report = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "g03", inputs,
             "--trace", trace], text=True)
        assert "host rule: OK" in report
        assert report.count("2 host writes (limit 6)") == len(msgs)
        end, setup_end = map(int, re.search(
            r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", report).groups())
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        starts = check(msgs, changes, setup_end, end)
        assert all(b - a == 7300 for a, b in zip(starts, starts[1:]))
        print(f"{len(msgs)} messages, {end} clocks, exact edges and host rule OK",
              flush=True)


if __name__ == "__main__":
    example = [1, 2, 12, 7]
    for wire, times in enumerate(([0, 4, 8, 24, 28, 36, 44, 56, 76, 80],
                                  [22, 30, 34, 50, 66, 70, 82, 86, 90, 102])):
        assert [t for t, w in expected_edges(example) if w == wire] == [50 * u for u in times]
    run([])
    run([example, example, [0] * 4, [15] * 4, [5] * 4, [10] * 4,
         [0, 15, 0, 15], [15, 0, 15, 0], [8, 4, 2, 1], [3, 6, 9, 12],
         [15, 1, 0, 14], [7, 7, 7, 7], [13, 0, 4, 11], [0, 0, 0, 0],
         [1, 3, 7, 15], example])
    run([[int(i == j) << k for i in range(4)] for j in range(4) for k in range(4)])
    # Every possible byte occurs in each of the four character positions.
    run([[a, b, 15 - a, 15 - b] for a in range(16) for b in range(16)])
