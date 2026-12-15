"""Local waveform test. Run python3 -B stranger/f17b/check.py at repo root."""

import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def cases():
    rng = random.Random(0xf17b)
    patterns = {1: [27], 2: [0, 255], 3: [0] * 3, 4: [255] * 4,
                5: [0x1b, 0xe4, 0x55, 0xaa, 0], 15: list(range(240, 255))}
    yield "max", [(a, list(range(15*a, 15*a+15))) for a in range(16)]
    yield "mixed", [((n+4) % 16, patterns.get(n, [rng.randrange(256) for _ in range(n)]))
                    for n in range(16)]
    yield "empty", [(a, []) for a in range(16)]


def value(pairs):
    result = 0
    for v in pairs:
        result = 4 * result + v
    return result


def unpack(symbols):
    assert len(symbols) >= 8
    n = value(symbols[2:4])
    assert len(symbols) == 4*n + 8
    check = 0
    for v in symbols[:-4]:
        check = (7*check + v + 1) & 255
    assert value(symbols[-4:]) == check
    data = [value(symbols[i:i+4]) for i in range(4, 4+4*n, 4)]
    return value(symbols[:2]), data


def decode(changes, start, stop):
    frame, mark = [], []
    level = None
    for t, pins in changes:
        if t > start:
            if not frame:
                assert level == 0
            if (pins ^ level) & 1:
                frame.append(t)
            if (pins ^ level) & 2:
                mark.append(t)
        level = pins & 3
    assert level == 0 and len(frame) % 2 == 0
    assert all(b-a >= 100 for a, b in zip(mark, mark[1:]))

    messages, gaps = [], []
    symbols = None
    k = 0
    for i, (s, e) in enumerate(zip(frame, frame[1:] + [stop])):
        length = e - s
        if i % 2 and length > 1040:
            assert length >= (1200 if e == stop else 1600)
            gaps.append(length)
            messages.append(unpack(symbols))
            symbols = None
            continue
        # Require exact nominal timing in addition to the receiver windows.
        assert e < stop and length == 500, (s, length)
        if symbols is None:
            assert i % 2 == 0
            symbols = []
            continue
        # Taking the very next edge also catches stray edges in gaps/headers.
        assert k < len(mark) and s <= mark[k] < e, (s, k)
        d = mark[k] - s
        k += 1
        v, = [v for v in range(4) if 10*abs(5*d - (v+1)*length) <= 3*length]
        assert d == (v+1)*100
        symbols.append(v)
    assert symbols is None and k == len(mark)
    print(f"{len(messages)} messages, {k} symbols, shortest gap {min(gaps)} clocks,"
          f" tail {gaps[-1]} clocks")
    return messages


def run(folder, name, expected):
    inputs, trace = folder / "inputs.json", folder / "trace.txt"
    items = [dict(msg=dict(addr=a, data=d), bits=4+8*len(d)) for a, d in expected]
    inputs.write_text(json.dumps(items))
    log = subprocess.check_output([sys.executable, "-B", "stranger/kit/run_tx.py",
                                   "f17b", inputs, "--trace", trace], text=True)
    assert "host rule: OK" in log
    stop = int(re.search(r"(\d+) clocks,", log)[1])
    start = int(re.search(r"setup\(\) returned at clock (\d+)", log)[1])
    changes = [(int(t), int(p, 16)) for t, p in
               (line.split() for line in trace.read_text().splitlines())]
    print(name, stop, "clocks, host rule OK")
    assert decode(changes, start, stop) == expected


if __name__ == "__main__":
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
        for name, expected in cases():
            run(Path(folder), name, expected)
