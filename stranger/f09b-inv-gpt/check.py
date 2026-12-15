"""Local test only. Run python3 -B stranger/f09b/check.py from the repo root."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile


def crc(bits):
    # Polynomial long division with the initial register advanced len(bits) times.
    dividend = (0x5A << len(bits)) ^ (int(bits, 2) << 8)
    while dividend.bit_length() > 8:
        dividend ^= 0x131 << (dividend.bit_length() - 9)
    return dividend


def decode_frame(widths):
    assert widths[0] == 200, widths
    # Demand exact sender timing, stricter than the receiver's windows.
    classes = [0] + [(40, 60, 80).index(n) for n in widths[1:]]
    steps = [(b - a) % 3 for a, b in zip(classes, classes[1:])]
    assert steps[-1] == 0 and 0 not in steps[:-1], steps
    bits = "".join(str(s - 1) for s in steps[:-1])
    node = int(bits[:7], 2)
    count = int(bits[7:11], 2)
    assert count <= 14 and len(bits) == 19 + 8 * count, bits
    assert crc(bits[:-8]) == int(bits[-8:], 2), bits
    data = [int(bits[i:i+8], 2) for i in range(11, len(bits)-8, 8)]
    return {"node": node, "data": data}


def check(changes, start, stop, messages):
    edges = []
    level = None
    for clock, pins in changes:
        bit = pins & 1
        if clock <= start:
            level = bit
        elif bit != level:
            if not edges:
                assert level == 1
            edges.append(clock)
            level = bit
    assert level == 1 and len(edges) % 2 == 0
    decoded, frame, gaps = [], [], []
    for i, (a, b) in enumerate(zip(edges, edges[1:] + [stop])):
        if i % 2 and (b - a >= 500 or b == stop):
            assert b - a >= 1000
            decoded.append(decode_frame(frame))
            gaps.append(b - a)
            frame = []
        else:
            frame.append(b - a)
    assert not frame and decoded == messages, decoded
    print(f"Verified {len(decoded)} frames, {len(edges)} edges, "
          f"minimum gap {min(gaps, default=None)} clocks")


def run(messages):
    here = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=here) as work:
        source = Path(work) / "messages.json"
        trace = Path(work) / "trace.txt"
        source.write_text(json.dumps([
            {"msg": m, "bits": 7 + 8 * len(m["data"])} for m in messages
        ]))
        log = subprocess.check_output([
            sys.executable, "-B", "stranger/kit/run_tx.py", "f09b",
            str(source), "--trace", str(trace)
        ], text=True)
        assert "host rule: OK" in log, log
        times = re.search(r"(\d+) clocks, .*returned at clock (\d+)", log)
        print(times[0], "host rule OK")
        stop, start = map(int, times.groups())
        changes = [(int(t), int(v, 16)) for t, v in
                   (line.split() for line in trace.read_text().splitlines())]
        check(changes, start, stop, messages)


def cases():
    rng = random.Random(0xF09B)
    yield [{"node": 5, "data": [167]}] + [
        {"node": k * 9, "data": [rng.randrange(256) for _ in range(k)]}
        for k in range(15)
    ]
    yield [{"node": node, "data": [byte] * 14}
           for node in (127, 0) for byte in (0, 255, 85, 170)] * 2
    # Every node and every byte, with different surrounding bytes.
    yield [{"node": n, "data": [2*n, 2*n+1] + [rng.randrange(256)
            for _ in range(rng.randrange(13))]} for n in range(128)]


if __name__ == "__main__":
    assert crc("0000101000110100111") == 0x30
    assert crc("0" * 11) == 0xDD
    for batch in cases():
        run(batch)
