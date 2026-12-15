"""My own strict TRIWALK receiver (TASK.md "Receiver, exactly") plus a
nominal-timing check, applied to run_tx.py traces.

    python3 check.py [N_RANDOM_TESTS] [SEED]

Writes test files to ../../.tmp/, runs stranger/kit/run_tx.py for each, decodes
the trace from the clock setup() returned, and compares with the messages.
"""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def crc8(bits):
    reg = 0x5A
    for b in bits:
        t = (reg >> 7) ^ b
        reg = (reg << 1) & 0xFF
        if t:
            reg ^= 0x31
    return reg


def bits_of(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def runs_of(trace_lines, start, end):
    """(level, length) runs of bit 0 from clock start to clock end (exclusive)."""
    ch = [(int(a), int(b, 16) & 1) for a, b in (l.split() for l in trace_lines)]
    lvl = None
    for t, v in ch:
        if t <= start:
            lvl = v
    edges = [(t, v) for t, v in ch if start < t < end]
    runs, cur, t0 = [], lvl, start
    for t, v in edges:
        if v != cur:
            runs.append((cur, t - t0))
            cur, t0 = v, t
    runs.append((cur, end - t0))
    return runs


def decode(runs):
    """TASK.md receiver. Returns (messages, problems)."""
    probs, msgs = [], []
    if not runs or runs[0][0] != 1:
        return msgs, ["capture does not start at 1"]
    i = 1
    while i < len(runs):
        lvl, ln = runs[i]
        if lvl == 1:
            i += 1
            continue
        j = i
        frame = []
        while j < len(runs):
            l2, n2 = runs[j]
            if l2 == 1 and (n2 >= 500 or j == len(runs) - 1):
                break
            frame.append(runs[j])
            j += 1
        if j >= len(runs):
            probs.append("CUT OFF")
            break
        i = j
        if not 170 <= frame[0][1] <= 230:
            probs.append(f"START {frame[0][1]}")
            continue
        cls = [0]
        bad = False
        for _, n in frame[1:]:
            if 30 <= n <= 49:
                cls.append(0)
            elif 50 <= n <= 69:
                cls.append(1)
            elif 70 <= n <= 89:
                cls.append(2)
            else:
                probs.append(f"TIMING {n}")
                bad = True
                break
        if bad:
            continue
        steps = [(cls[k] - cls[k - 1]) % 3 for k in range(1, len(cls))]
        if 0 not in steps:
            probs.append("no END MARK")
            continue
        e = steps.index(0)
        if e != len(steps) - 1:
            probs.append("END MARK not last")
            continue
        bits = [s - 1 for s in steps[:-1]]
        n = len(bits)
        if n < 19 or (n - 19) % 8:
            probs.append(f"FRAMING n={n}")
            continue
        k = (n - 19) // 8
        node = int("".join(map(str, bits[:7])), 2)
        cnt = int("".join(map(str, bits[7:11])), 2)
        if cnt != k or k > 14:
            probs.append("FRAMING count")
            continue
        data = [int("".join(map(str, bits[11 + 8 * m:19 + 8 * m])), 2) for m in range(k)]
        crc = int("".join(map(str, bits[-8:])), 2)
        if crc != crc8(bits[:-8]):
            probs.append("CHECK")
            continue
        msgs.append({"node": node, "data": data})
    return msgs, probs


def nominal(runs):
    """Every frame run exactly 200/40/60/80, gaps >= 1000 between frames."""
    bad = []
    infr = False
    for k, (lvl, n) in enumerate(runs):
        if k == 0:
            continue
        if lvl == 0 and not infr:
            infr = True
            if n != 200:
                bad.append(f"run {k}: START {n}")
            continue
        if infr and lvl == 1 and n >= 500:
            infr = False
            if k != len(runs) - 1 and n < 1000:
                bad.append(f"run {k}: gap {n}")
            continue
        if infr and n not in (40, 60, 80):
            bad.append(f"run {k}: {n}")
    return bad


def run_case(name, msgs):
    os.makedirs(TMP, exist_ok=True)
    mf = os.path.join(TMP, name + ".json")
    tf = os.path.join(TMP, name + ".trace")
    json.dump([{"msg": m, "bits": 7 + 8 * len(m["data"])} for m in msgs], open(mf, "w"))
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_tx.py"), "f09b", mf,
                        "--trace", tf], capture_output=True, text=True)
    outp = r.stdout + r.stderr
    m = re.search(r"(\d+) clocks, .*setup\(\) returned at clock (\d+)", outp)
    if r.returncode or not m:
        return False, outp
    total, start = int(m.group(1)), int(m.group(2))
    lines = open(tf).read().split("\n")
    lines = [l for l in lines if l.strip()]
    runs = runs_of(lines, start, total)
    got, probs = decode(runs)
    nom = nominal(runs)
    ok = got == msgs and not probs and not nom
    detail = "" if ok else f"{outp}\nprobs={probs} nominal={nom[:10]}\ngot={got}\nexp={msgs}"
    return ok, detail


def rand_msg(rng):
    k = rng.choice([0, 1, 14, rng.randint(0, 14)])
    return {"node": rng.randint(0, 127), "data": [rng.randint(0, 255) for _ in range(k)]}


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    # self-test of the decoder's CRC against the spec examples
    assert crc8(bits_of(5, 7) + bits_of(1, 4) + bits_of(0xA7, 8)) == 0x30
    assert crc8(bits_of(0, 7) + bits_of(0, 4)) == 0xDD
    cases = [("example", [{"node": 5, "data": [167]}]),
             ("edges", [{"node": 0, "data": []}, {"node": 127, "data": [255] * 14},
                        {"node": 0, "data": [0] * 14}, {"node": 85, "data": [0xAA, 0x55]},
                        {"node": 127, "data": []}, {"node": 1, "data": [1]}]),
             ("empty", [])]
    rng = random.Random(seed)
    for t in range(n):
        cases.append((f"rand{seed}_{t}", [rand_msg(rng) for _ in range(rng.randint(8, 16))]))
    fails = 0
    for name, msgs in cases:
        ok, detail = run_case(name, msgs)
        print(name, len(msgs), "OK" if ok else "FAIL")
        if not ok:
            fails += 1
            print(detail[:3000])
    print("fails:", fails)


if __name__ == "__main__":
    main()
