"""Local trace tests. Run from the repo root with python3 stranger/f10b/check.py."""

import json
import random
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def decode(changes, start, end):
    """Decode the low four pins, also requiring nominal timing within frames."""
    levels = None
    frames = []
    gaps = []
    last = None
    for clock, value in changes:
        value &= 15
        if clock <= start:
            levels = value
            continue
        if clock >= end:
            break
        if last is None:
            assert levels == 15, "capture did not start idle"
        diff = levels ^ value
        if not diff:
            continue
        assert diff in (1, 2, 4, 8), (clock, levels, value)
        if last is None or clock - last >= 400:
            if last is not None:
                gaps.append(clock - last)
            frames.append([])
        else:
            expected = 40 if len(frames[-1]) % 4 else 100
            assert clock - last == expected, (clock, clock - last, expected)
        frames[-1].append(diff.bit_length() - 1)
        last = clock
        levels = value
    assert levels == 15 and (last is None or end - last >= 400)

    messages = []
    for edges in frames:
        assert len(edges) % 8 == 0 and 24 <= len(edges) <= 144
        groups = []
        for i in range(0, len(edges), 4):
            a, x, y, z = edges[i:i + 4]
            assert sorted([a, x, y, z]) == [0, 1, 2, 3]
            b = int(y < x) + int(z < x)
            c = int(z < y)
            groups.append(6 * a + 2 * b + c)
        assert groups[0] == 23 and groups[-1] == 18
        assert max(groups[1:-1]) <= 15
        body = [16 * hi + lo for hi, lo in zip(groups[1:-1:2], groups[2:-1:2])]
        check = body.pop()
        assert check == (7 + sum(i * v for i, v in enumerate(body, 1))) % 251, body
        messages.append({"tag": body[0], "data": body[1:]})
    return messages, gaps


def cases():
    def msg(tag, data=()):
        return {"tag": tag, "data": list(data)}

    yield "examples and boundaries", [
        msg(5, [200]), msg(0), msg(243), msg(244), msg(245),
        msg(255, [255] * 15), msg(0, [0] * 15),
        msg(255, [255] * 14 + [135]),  # S = 32767
        msg(240, [255] * 14 + [136]),  # S = 32768
        msg(255, [255] * 14 + [136]),  # S = 32783
        msg(0), msg(0), msg(0), msg(0),
    ]
    yield "all byte values", [msg(i, range(i + 1, i + 16)) for i in range(0, 256, 16)]
    yield "maximum sums", [msg(255, [255] * 15) for _ in range(16)]
    yield "empty data", [msg(tag) for tag in range(240, 256)]
    rng = random.Random(0xF10B)
    yield "all lengths", [msg(rng.randrange(256), rng.choices(range(256), k=n))
                          for n in range(16)]


def run_case(folder, name, messages):
    source, trace = folder / "messages.json", folder / "trace.txt"
    source.write_text(json.dumps([{"msg": m, "bits": 8 * (1 + len(m["data"]))}
                                  for m in messages]))
    output = subprocess.check_output(
        [sys.executable, "-B", "stranger/kit/run_tx.py", "f10b", source, "--trace", trace],
        text=True,
    )
    assert "host rule: OK" in output
    match = re.search(r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", output)
    end, start = map(int, match.groups())
    changes = [(int(t), int(v, 16)) for t, v in
               (line.split() for line in trace.read_text().splitlines())]
    result, gaps = decode(changes, start, end)
    assert result == messages, (result, messages)
    assert all(g == 1500 for g in gaps), gaps
    print(f"{name} passed, {len(result)} messages, {end} clocks", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory(dir=HERE) as scratch:
        for test_name, batch in cases():
            run_case(Path(scratch), test_name, batch)
