"""My own checker, written from TASK.md: random messages -> run_handin.py ->
decode the trace (latched words at CLK rising edges) and check the limits.

    python3 stranger/numbers_and_state/check.py [seed] [count]
"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def sext6(v):
    return v - 64 if v & 32 else v


def check(msgs, trace_path):
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    # expand to per-clock samples
    end = ch[-1][0] + 2
    samples = []
    k = 0
    cur = 0
    for t in range(end):
        while k < len(ch) and ch[k][0] == t:
            cur = ch[k][1]
            k += 1
        samples.append(cur)
    probs = []
    clk = [s >> 8 & 1 for s in samples]
    dat = [s >> 9 & 63 for s in samples]
    other = [s & 0x8000 for s in samples]  # uio 0-7 float (released, read high); not driven
    if any(other):
        probs.append("other pins driven")
    edges = [t for t in range(1, len(clk)) if clk[t] and not clk[t - 1]]
    if clk[0]:
        probs.append("CLK high at clock 0")
    got = []
    for i, t in enumerate(edges):
        if dat[t - 1] != dat[t]:
            probs.append(f"setup violated at {t}")
        if t + 1 < len(dat) and dat[t + 1] != dat[t]:
            probs.append(f"hold violated at {t}")
        if i and t - edges[i - 1] < 3:
            probs.append(f"edges too close at {t}")
        got.append(sext6(dat[t]))
    pre = dat[:edges[0]] if edges else dat
    first = next((i for i, d in enumerate(pre) if d), len(pre))
    if edges and (any(d != dat[edges[0]] for d in pre[first:]) or (first < len(pre) and first == 0)):
        probs.append("data not 0 before first word")
    want = []
    for m in msgs:
        want += m + [0]
    if got != want:
        probs.append(f"words differ: got {got[:40]}... want {want[:40]}...")
    if clk[-1] or dat[-1]:
        probs.append("bus not resting at 0 / CLK low at end")
    return probs, len(edges), (edges[1] - edges[0]) if len(edges) > 1 else None


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    rng = random.Random(seed)
    msgs = []
    fixed = [[-32, 31, 31, 0, -1, 7], [0], [-32], [31] * 16, [-1] * 15,
             [0] * 16, [-32] * 16]
    msgs += fixed
    for _ in range(count):
        n = rng.randint(1, 16)
        msgs.append([rng.randint(-32, 31) for _ in range(n)])
    rng.shuffle(msgs)
    os.makedirs(TMP, exist_ok=True)
    mj = os.path.join(TMP, f"msgs{seed}.json")
    tr = os.path.join(TMP, f"t{seed}.txt")
    json.dump([{"msg": m, "bits": 6 * len(m)} for m in msgs], open(mj, "w"))
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_handin.py"),
                        "numbers_and_state", mj, "--trace", tr],
                       capture_output=True, text=True)
    out = r.stdout + r.stderr
    tail = out.strip().splitlines()[-3:]
    probs, nedges, gap = check(msgs, tr)
    print("\n".join(tail))
    print(f"{len(msgs)} messages, {nedges} edges, first gap {gap} clocks")
    over = [l for l in out.splitlines() if "send" in l and "host writes" in l]
    worst = max(over, key=lambda l: int(l.split(":")[1].split()[0]) - int(l.split("limit ")[1].rstrip(")")))
    print("tightest:", worst)
    print("PROBLEMS:" if probs or r.returncode else "OK", probs[:10])
    return 1 if probs or r.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
