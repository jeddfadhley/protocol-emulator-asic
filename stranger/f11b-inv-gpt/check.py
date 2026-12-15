"""Local waveform check. Run from the repository root with python3 -B."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def crc8(values):
    crc = 0xff
    for value in values:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (0x31 if crc & 0x80 else 0)) & 0xff
    return crc


def check(changes, start, payloads):
    # Decode from actual edges, requiring *exact* timing at U=100.
    levels = None
    edges = []
    for t, pins in changes:
        pins &= 3
        if t <= start:
            levels = pins
            continue
        if pins != levels:
            if not edges:
                assert levels == 3
            diff = pins ^ levels
            assert diff in (1, 2), (t, levels, pins)
            edges.append((t, diff - 1, pins))
            levels = pins
    assert levels == 3
    cursor = 0
    gaps = []
    symbols = [set(), set()]
    for data in payloads:
        t0 = edges[cursor][0]
        if cursor:
            gaps.append(t0 - edges[cursor - 1][0])
            assert gaps[-1] >= 1000
        assert edges[cursor:cursor+4] == [
            (t0, 0, 2), (t0+400, 1, 0), (t0+800, 0, 1), (t0+1200, 1, 3)
        ]
        cursor += 4
        bits = ""
        k = 2  # first pair contains the length
        cell = 0
        while cell < k:
            (t, w, _), (u, z, state) = edges[cursor:cursor+2]
            cursor += 2
            assert t == t0 + 1800 + 600 * cell
            assert z != w and u-t in (100, 200, 300, 400)
            assert state == (3 if cell % 2 else 0)
            value = 4*w + (u-t)//100 - 1
            symbols[cell % 2].add(value)
            bits += f"{value:03b}"
            cell += 1
            if cell == 2:
                n = int(bits[:4], 2)
                k = 2 * ((12 + 8*n + 5) // 6)
        end = 4 + 8*n
        received = [int(bits[j:j+8], 2) for j in range(4, end, 8)]
        assert int(bits[end:end+8], 2) == crc8([n] + received)
        assert "1" not in bits[end+8:]
        assert received == data, (received, data)
    assert cursor == len(edges)
    print(f"Checked {cursor} edges, shortest gap {min(gaps, default=None)}, "
          f"distinct falling/rising symbols {list(map(len, symbols))}")


def run(payloads):
    items = [{"msg": {"data": data}, "bits": 8*len(data)} for data in payloads]
    with TemporaryDirectory(dir=HERE) as folder:
        msgs, trace = Path(folder)/"msgs.json", Path(folder)/"trace.txt"
        msgs.write_text(json.dumps(items))
        log = subprocess.check_output(
            [sys.executable, "-B", "stranger/kit/run_tx.py", "f11b",
             msgs, "--trace", trace], text=True)
        print(log, end="")
        assert "host rule: OK" in log
        start = int(re.search(r"setup\(\) returned at clock (\d+)", log)[1])
        rows = (line.split() for line in trace.read_text().splitlines())
        check(((int(t), int(v, 16)) for t, v in rows), start, payloads)


if __name__ == "__main__":
    assert crc8(b"123456789") == 0xf7
    assert crc8([1]) == 0x9d and crc8([1, 167]) == 0x1e
    rng = random.Random(0xf11b)
    run([[], [167]] + [[rng.randrange(256) for _ in range(n)] for n in range(2, 16)])
    run([[0]*15, [255]*15, [], [], [0x55]*15, [0xaa]*15, [0], [255]]
        + [list(range(i, i+15)) for i in range(0, 120, 15)])
    run([list(range(i, i+15)) for i in range(16, 256, 15)])
