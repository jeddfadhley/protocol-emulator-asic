"""My own strict NINEPAIR receiver (written from TASK.md) + a test driver.

    python3 stranger/f09a/check.py [seed] [count]

Generates messages, runs stranger/kit/run_tx.py on them with --trace, decodes
wire 0 from the clock setup() returned, and compares. Also reports the exact
run lengths seen (should be only 50/75/100 inside frames) and the gaps.
"""
import json
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.abspath(os.path.join(HERE, "..", ".."))
TMP = os.path.join(TOP, ".tmp")
SLOW = os.environ.get("SLOW")
RUNNER = ([sys.executable, os.path.join(HERE, "slowhost.py"), SLOW] if SLOW
          else [sys.executable, os.path.join(TOP, "stranger/kit/run_tx.py")])


def cls(n):
    if 38 <= n <= 62:
        return 0
    if 63 <= n <= 87:
        return 1
    if 88 <= n <= 112:
        return 2
    return None


def decode(runs):
    """runs: list of (level, length). Returns (messages, problems, stats)."""
    problems, msgs = [], []
    inframe = []
    stats = {"lens": {}, "gaps": []}
    if not runs:
        return msgs, problems, stats
    if runs[0][0] != 0:
        problems.append("capture does not start at 0")
    frames = []
    i = 1
    while i < len(runs):
        if runs[i][0] == 1:
            fr = []
            while i < len(runs):
                lv, ln = runs[i]
                if lv == 0 and (ln >= 500 or i == len(runs) - 1):
                    stats["gaps"].append(ln)
                    break
                fr.append(runs[i])
                i += 1
            else:
                problems.append("CUT OFF")
            frames.append(fr)
        i += 1
    for fr in frames:
        cl = []
        for lv, ln in fr:
            stats["lens"][(lv, ln)] = stats["lens"].get((lv, ln), 0) + 1
            c = cls(ln)
            if c is None:
                problems.append(f"TIMING run {lv}x{ln}")
                break
            cl.append(c)
        else:
            K = len(cl)
            if K % 2 == 0 or K < 9:
                problems.append(f"FRAMING K={K}")
                continue
            m = (K - 1) // 2
            g = m - 3
            if g > 40:
                problems.append("FRAMING g>40")
                continue
            pairs = [3 * cl[2 * k] + cl[2 * k + 1] for k in range(m)]
            if pairs[0] != 8 or 8 in pairs[1:]:
                problems.append("FRAMING marker")
                continue
            p = cl[-1]
            G = pairs[1:1 + g]
            A, B = 1, 0
            for v in G + [p]:
                A = (A + v) % 8
                B = (B + A) % 8
            if [A, B] != pairs[1 + g:1 + g + 2]:
                problems.append("CHECK")
                continue
            bits = "".join(format(v, "03b") for v in G)
            if p and bits[-p:] != "0" * p:
                problems.append("FRAMING pad")
                continue
            msgs.append({"bits": bits[:len(bits) - p]})
    return msgs, problems, stats


def runs_from_trace(path, start):
    ch = []
    for line in open(path):
        c, v = line.split()
        ch.append((int(c), int(v, 16) & 1))
    end = ch[-1][0] + 1 if ch else start
    # level at `start`
    level, pts = 0, []
    for c, v in ch:
        if c <= start:
            level = v
        else:
            pts.append((c, v))
    runs, t, cur = [], start, level
    for c, v in pts:
        if v != cur:
            runs.append((cur, c - t))
            t, cur = c, v
    return runs, cur, t


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    rng = random.Random(seed)
    lens = [1, 2, 3, 4, 120, 119, 118, 16, 17, 15, 48, 49, 50]
    msgs = []
    for k in range(count):
        n = lens[k] if seed == 0 and k < len(lens) else rng.randint(1, 120)
        kind = rng.random()
        if kind < 0.15:
            b = "0" * n
        elif kind < 0.3:
            b = "1" * n
        else:
            b = "".join(rng.choice("01") for _ in range(n))
        msgs.append({"bits": b})
    if seed == -1:   # worst cases: fastest word use, shortest frames, longest frames
        msgs = ([{"bits": "0" * 120}] * 4 + [{"bits": "0"}, {"bits": "1"}] + [{"bits": "1" * 120}] * 2
                + [{"bits": "0" * 118}, {"bits": "10"}, {"bits": "0" * 16}] + [{"bits": "0" * 120}] * 5)
    os.makedirs(TMP, exist_ok=True)
    mp = os.path.join(TMP, f"msgs_{seed}.json")
    tp = os.path.join(TMP, f"trace_{seed}.txt")
    json.dump([{"msg": m, "bits": len(m["bits"])} for m in msgs], open(mp, "w"))
    out = subprocess.run(RUNNER + ["f09a", mp,
                          "--trace", tp], capture_output=True, text=True)
    print(out.stdout[-600:], out.stderr[-2000:])
    start = int(re.search(r"setup\(\) returned at clock (\d+)", out.stdout).group(1))
    runs, last_level, _ = runs_from_trace(tp, start)
    # add the final run up to the end of capture: the trace ends at the last change;
    # the run_tx tail is 100k idle clocks, so append an idle run if the last level is 0
    total = int(re.search(r"(\d+) clocks,", out.stdout).group(1))
    t_last = start + sum(l for _, l in runs)
    runs.append((last_level, total - t_last))
    got, problems, stats = decode(runs)
    ok = got == msgs and not problems and "host rule: OK" in out.stdout
    print("run lengths in frames:", sorted(stats["lens"].items()))
    print("gaps: min", min(stats["gaps"]) if stats["gaps"] else None, "first idle", runs[0])
    print("problems:", problems)
    if got != msgs:
        for a, b in zip(got, msgs):
            if a != b:
                print("MISMATCH", a, b)
        print(len(got), "decoded vs", len(msgs), "sent")
    print("PASS" if ok else "FAIL", f"seed={seed}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
