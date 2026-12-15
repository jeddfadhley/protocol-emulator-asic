"""Strict TRIRUN decoder (from TASK.md only) and a test driver.

    python3 stranger/x00a/check.py [N_RANDOM] [SEED]

Writes test message files to stranger/x00a/tests/, runs stranger/kit/run_tx.py
on each, decodes the trace from the clock setup() returned, and compares.
Also checks every run is exactly nominal (50/75/100, SYNC 200, gap >= 1000).
"""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
VALID_M = {3, 6, 8, 11, 14, 16, 19, 22, 24, 27, 30, 32, 35, 38, 40, 43}


def runs_from_trace(path, start, end):
    """Runs of bit 0 from clock `start` to `end` (exclusive): [(level, length)]."""
    changes = []
    for line in open(path):
        c, v = line.split()
        changes.append((int(c), int(v, 16) & 1))
    level = 0
    for c, v in changes:
        if c <= start:
            level = v
    edges = [(c, v) for c, v in changes if start < c < end]
    runs, t, cur = [], start, level
    for c, v in edges:
        if v != cur:
            runs.append((cur, c - t))
            t, cur = c, v
    runs.append((cur, end - t))
    return runs


def trit(n):
    if 40 <= n <= 60:
        return 0
    if 65 <= n <= 85:
        return 1
    if 90 <= n <= 110:
        return 2
    return None


def decode(runs):
    if not runs:
        return []
    if runs[0][0] != 0:
        raise ValueError("first run high")
    if runs[-1][0] != 0:
        raise ValueError("last run high: cut off")
    msgs, i = [], 1
    while True:
        if i >= len(runs):
            return msgs
        lv, n = runs[i]
        assert lv == 1
        if not 180 <= n <= 220:
            raise ValueError(f"run {i}: expected SYNC, got {n}")
        i += 1
        digits = []
        while True:
            if i >= len(runs):
                raise ValueError("cut off in frame")
            n = runs[i][1]
            a = trit(n)
            if a is None:
                raise ValueError(f"run {i}: low run {n} not a trit" + (" (cut off)" if n >= 900 or i == len(runs) - 1 else ""))
            i += 1
            if i >= len(runs):
                raise ValueError("cut off")
            n = runs[i][1]
            b = trit(n)
            if b is None:
                raise ValueError(f"run {i}: high run {n} not a trit")
            i += 1
            v = 3 * a + b
            if v == 8:
                break
            digits.append(v)
        if i >= len(runs) or runs[i][1] < 900:
            raise ValueError(f"run {i}: gap too short")
        i += 1
        if len(digits) < 2:
            raise ValueError("fewer than 2 digits")
        data, c1, c2 = digits[:-2], digits[-2], digits[-1]
        m = len(data)
        if m not in VALID_M:
            raise ValueError(f"bad m {m}")
        s = t = 0
        for d in data:
            s = (s + d) % 8
            t = (t + s) % 8
        if (c1, c2) != (s, t):
            raise ValueError(f"check mismatch {c1},{c2} != {s},{t}")
        bits = "".join(format(d, "03b") for d in data)
        n = (3 * m) // 8
        if any(ch != "0" for ch in bits[8 * n:]):
            raise ValueError("nonzero padding")
        msgs.append([int(bits[8 * k:8 * k + 8], 2) for k in range(n)])


def nominal_problems(runs):
    """Our own stricter check: every frame run exactly nominal."""
    out = []
    for k, (lv, n) in enumerate(runs[1:-1], 1):
        if n in (50, 75, 100) or (lv == 1 and n == 200) or (lv == 0 and n >= 1000):
            continue
        out.append((k, lv, n))
    if len(runs) > 1 and runs[-1][1] < 1000:
        out.append(("last", 0, runs[-1][1]))
    return out


def run_case(name, msgs):
    os.makedirs(os.path.join(HERE, "tests"), exist_ok=True)
    mf = os.path.join(HERE, "tests", name + ".json")
    tf = os.path.join(HERE, "tests", name + ".trace")
    json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], open(mf, "w"))
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger", "kit", "run_tx.py"), "x00a", mf,
                        "--trace", tf], capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode or "host rule: OK" not in out:
        return False, "runner: " + out
    start = int(re.search(r"setup\(\) returned at clock (\d+)", out).group(1))
    total = int(re.search(r"(\d+) clocks,", out).group(1))
    runs = runs_from_trace(tf, start, total)
    try:
        got = decode(runs)
    except ValueError as e:
        return False, f"decode error: {e}"
    if got != msgs:
        return False, f"mismatch: got {got}"
    nom = nominal_problems(runs)
    if nom:
        return False, f"non-nominal runs: {nom[:5]}"
    gaps = [n for lv, n in runs[1:] if lv == 0 and n >= 900]
    return True, f"{len(msgs)} msgs ok, {total - start} clocks, min gap {min(gaps)}"


def main():
    nrand = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    cases = {
        "example": [[165, 60]],
        "lengths": [[(37 * k + j) & 255 for j in range(k)] for k in range(1, 17)],
        "extremes": [[0], [255], [0] * 16, [255] * 16, [0x80], [1], [0xFF, 0], [0, 0, 1]],
    }
    for k in range(nrand):
        n = rng.randint(8, 16)
        cases[f"rand{seed}_{k}"] = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(n)]
    bad = 0
    for name, msgs in cases.items():
        ok, info = run_case(name, msgs)
        bad += not ok
        print(("PASS " if ok else "FAIL ") + name + ": " + info)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
