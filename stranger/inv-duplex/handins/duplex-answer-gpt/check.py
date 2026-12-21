"""Generate cases, run the supplied runner, and independently decode its trace.

Run with python3 -B stranger/duplex-answer/check.py from the repository root.
"""
import json
from pathlib import Path
import random
import re
import subprocess
import sys

from peer import check, digits, encode, timed

HERE = Path(__file__).resolve().parent


def generate(mode, seed=111):
    rng = random.Random(seed)
    items = []
    for i in range(16):
        n = i % 7 + 1
        data = [rng.randrange(256) for _ in range(n)]
        if i in (0, 7):
            data = [0] * n
        if i in (6, 13):
            data = [255] * n
        if i == 15:
            data = [0, 1, 2, 127, 128, 254, 255]
        errors = (0, 1, 2, 3)[i % 4]
        for k in range(min(3, errors+1)):
            gap = (2000, 16000, rng.randint(2000, 16000))[i % 3]
            if mode == "limits":
                gap = 2000
            item = dict(tag=i, data=data, gap=gap, **{"try": k})
            if k < errors:
                if i == 3:
                    item["wrong_c"] = 1021 + k
                else:
                    item["flip"] = rng.randrange(8 + 4*n)
            if mode == "limits":
                item["limits"] = [[-1], [1], [-1, 1], [1, -1]][len(items) % 4]
            else:
                item["rate"] = {"fast": 0.975, "slow": 1.025}.get(mode, rng.uniform(.975, 1.025))
                item["jitter"] = (5, -5, "random")[len(items) % 3]
            items.append(item)
    if mode == "capacity":
        items = []
        for tag in range(16):
            data = [rng.randrange(256) for _ in range(7)]
            if tag < 4:
                for v in range(65536):
                    data[-2:] = [v >> 8, v & 255]
                    seq = [2] + digits(tag, 2) + digits(int.from_bytes(bytes(data), "big"), 28)
                    c = check(1, seq, 1021)
                    r = check(c, digits(sum(data), 6), 251)
                    if (c == 0, c == 1020, r == 0, r == 250)[tag]:
                        break
                else:
                    raise AssertionError(tag)
            for k in range(3):
                item = {"try": k, "data": data, "tag": tag, "gap": 2000, "jitter": "random"}
                if k < 2:
                    item["flip"] = 0 if k == 1 else tag + 10
                items.append(item)
    if mode == "malformed":
        items = []
        for f in ("try", "first", "repeat", "length", "short", "over", "mark"):
            items.append({"try": 3 if f == "try" else 0, "data": [255]*7 if f == "over" else [0],
                          "tag": 11, "gap": 8000, "fault": f})
            items.append({"try": 0, "data": [12, 31], "tag": 0, "gap": 8000})
    clock = 6000
    timing = random.Random(seed)
    for it in items:
        ask, reply = encode(it)
        clock += it["gap"] + sum(timed(ask, it, timing)) + (2600 + sum(reply) if reply else 0)
    return dict(items=items, seed=seed, clocks=clock, bits=[4+8*len(it["data"]) for it in items])


def value(seq):
    v = 0
    for d in seq:
        v = 4*v + d
    return v


def decode(runs):
    prev = 0
    ds = []
    for width in runs[1:]:
        cls = round((width - 100)/60)
        assert 0 <= cls <= 4 and abs(width-100-60*cls) <= 20 and cls != prev
        ds.append((cls-prev-1) % 5)
        prev = cls
    return ds


def verify(test, trace, start, end, result):
    edges = []
    level = 1
    for line in trace.splitlines():
        t, w = line.split()
        bit = int(w, 16) & 1
        if bit != level:
            edges.append(int(t))
            level = bit
    assert level and end - edges[-1] >= 5001
    last = start
    gaps = []
    records = []
    bursts = []
    while edges:
        first = edges.pop(0)
        t = first
        widths = []
        while edges and (len(widths) % 2 == 0 or edges[0] - t < 600):
            widths.append(edges[0] - t)
            t = edges.pop(0)
        assert len(widths) % 2
        bursts.append((first - last, widths))
        last = t
    timing = random.Random(test.get("seed", 7))
    for it in test["items"]:
        gap, ask = bursts.pop(0)
        assert gap == it["gap"]
        assert ask == timed(encode(it)[0], it, timing)
        if "fault" in it:
            continue
        assert abs(ask[0] - 500) <= 35
        ds = decode(ask)
        assert 12 <= len(ds) <= 36 and len(ds) % 4 == 0
        c = value(ds[-5:])
        state = 1
        for d in ds[:-5]:
            state = (state*37 + d + 1) % 1021
        gap, answer = bursts.pop(0)
        assert 1000 <= gap <= 5000
        gaps.append(gap)
        if state != c:
            assert answer == [900, 340, 160, 340, 100]
            continue
        data = [value(ds[i:i+4]) for i in range(3, len(ds)-5, 4)]
        record = {"try": ds[0], "tag": value(ds[1:3]), "data": data}
        assert all(it[key] == v for key, v in record.items())
        records.append(record)
        assert len(answer) == 11 and answer[0] == 700
        r = decode(answer)
        assert value(r[:6]) == sum(data)
        for d in r[:6]:
            c = (c*37 + d + 1) % 251
        assert value(r[6:]) == c
    assert not bursts
    assert result == records, (result, records)
    assert set(gaps) == {2500}
    return len(records), min(gaps), max(gaps)


def run(mode, slow):
    if mode == "examples":
        path = HERE / "examples.json"
        test = json.loads(path.read_text())
    else:
        test = generate(mode)
        path = HERE / "session.json"
        path.write_text(json.dumps(test))
    trace = HERE / "trace.txt"
    cmd = [sys.executable, "-B", "stranger/kit/run_duplex.py", "duplex-answer",
           str(HERE / "peer.py"), str(path), "--slow", str(slow), "--trace", str(trace)]
    out = subprocess.check_output(cmd, text=True)
    assert "host rule: OK" in out, out
    got = json.loads(out.splitlines()[0].split(": ", 1)[1])
    end, start = map(int, re.search(r"(\d+) clocks; setup\(\) returned at clock (\d+)", out).groups())
    yes, low, high = verify(test, trace.read_text(), start, end, got)
    print(mode, slow, len(test["items"]), "ASK,", yes, "YES, gap", low, high, out.splitlines()[1], flush=True)


if __name__ == "__main__":
    for case in sys.argv[1:] or ["examples", "fast", "slow", "mixed", "limits", "malformed", "capacity"]:
        run(case, 220 if case in ("slow", "mixed", "examples", "capacity") else 0)
