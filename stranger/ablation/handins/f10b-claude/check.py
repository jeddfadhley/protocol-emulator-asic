"""Strict ORDINAL-4 decoder written from TASK.md, and a parallel test driver.
Run from the top directory:  python3 stranger/f10b/check.py
Each case (a message file, normal or slow host) is one run_tx.py process."""
import itertools
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

PERM = {p: v for v, p in enumerate(itertools.permutations(range(4)))}
D = os.path.dirname(os.path.abspath(__file__))
TMP = ".tmp"


def decode(edges, first, n):
    """edges: [(sample, old, new)]; returns messages, errors, spacing histogram"""
    out, errs, stats = [], [], Counter()
    if first != 15:
        errs.append("E1")
    if edges and n - edges[-1][0] < 400:
        errs.append("E4")
    ms = []
    for e in edges:
        if ms and e[0] - ms[-1][-1][0] < 400:
            ms[-1].append(e)
        else:
            if ms:
                stats["silence", e[0] - ms[-1][-1][0]] += 1
            ms.append([e])
    for m in ms:
        bad = lambda s: errs.append(f"{s} in message at {m[0][0]}")
        for j in range(1, len(m)):
            d = m[j][0] - m[j-1][0]
            stats["group" if j % 4 == 0 else "edge", d] += 1
            if not ((80 <= d <= 120) if j % 4 == 0 else (32 <= d <= 48)):
                bad(f"E3 {d}")
        w = [a ^ b for _, a, b in m]
        if any(x not in (1, 2, 4, 8) for x in w):
            bad("E2"); continue
        if len(w) % 4:
            bad("E5"); continue
        w = [x.bit_length() - 1 for x in w]
        g = [PERM.get(tuple(w[k:k+4])) for k in range(0, len(w), 4)]
        if None in g:
            bad("E6"); continue
        if len(g) % 2 or not 6 <= len(g) <= 36:
            bad("E7"); continue
        if g[0] != 23 or g[-1] != 18 or max(g[1:-1]) > 15:
            bad(f"E8 {g}"); continue
        b = [g[k] * 16 + g[k+1] for k in range(1, len(g) - 1, 2)]
        if b[-1] != (7 + sum(i * x for i, x in enumerate(b[:-1], 1))) % 251:
            bad("E9"); continue
        out.append({"tag": b[0], "data": b[1:-1]})
    return out, errs, stats


def cases():
    r = random.Random(1)
    rb = lambda n: [r.randrange(256) for _ in range(n)]
    yield "edge1", [{"tag": 5, "data": [200]}, {"tag": 0, "data": []}, {"tag": 255, "data": [255] * 15},
                    {"tag": 0, "data": [0] * 15}, {"tag": 244, "data": []}, {"tag": 243, "data": []},
                    {"tag": 255, "data": []}] + [{"tag": k * 17, "data": [k * 16 + 15 - k]} for k in range(16)]
    yield "edge2", [{"tag": n, "data": rb(n)} for n in range(1, 16)]
    yield "tags", [{"tag": k, "data": []} for k in range(0, 256, 5)]
    for s in range(2, 10):
        r = random.Random(s)
        yield f"rand{s}", [{"tag": r.randrange(256), "data": rb(r.randint(0, 15))} for _ in range(16)]


def one(job):
    name, msgs, how = job
    mf, tf = f"{TMP}/{name}.json", f"{TMP}/{name}-{how}.txt"
    kit = os.path.join(D, "..", "kit")
    cmd = [os.path.join(D, "slow_run.py")] if how == "slow" else \
        [os.path.join(kit, "ablation_check.py"), os.path.join(kit, "run_tx.py")]
    p = subprocess.run([sys.executable, "-B", *cmd, "f10b", mf, "--trace", tf], capture_output=True, text=True)
    log = p.stdout + p.stderr
    if p.returncode:
        return False, f"{name} {how}: RUN FAILED\n{log[-1500:]}"
    start = int(re.search(r"returned at clock (\d+)", log)[1])
    end = int(re.search(r"^(\d+) clocks", log, re.M)[1])
    prev, ed = None, []
    for l in open(tf):
        c, v = l.split()
        c, v = int(c), int(v, 16) & 15
        if c <= start:
            prev = v
        elif v != prev:
            ed.append((c - start, prev, v))
            prev = v
    got, errs, st = decode(ed, ed[0][1] if ed else prev, end - start)
    ok = got == msgs and not errs
    rules = " / ".join(re.findall(r"^(?:host rule|ABLATION RULE).*", log, re.M))
    sil = sorted(d for k, d in st if k == "silence")
    return ok, (f"{name} {how}: {'PASS' if ok else 'FAIL'} {len(got)}/{len(msgs)} errors {errs[:4] or 'none'}; "
                f"edge {sorted(d for k, d in st if k == 'edge')} group {sorted(d for k, d in st if k == 'group')} "
                f"silence {sil[:1]}..{sil[-1:]}; {end} clocks; {rules}")


if __name__ == "__main__":
    assert all((s + 5 * (s * 33421 >> 23)) & 255 == s % 251 for s in range(34688))
    jobs = []
    for name, msgs in cases():
        with open(f"{TMP}/{name}.json", "w") as f:
            json.dump([{"msg": m, "bits": 8 + 8 * len(m["data"])} for m in msgs], f)
        jobs += [(name, msgs, "normal"), (name, msgs, "slow")]
    good = True
    with ThreadPoolExecutor(6) as ex:
        for ok, text in ex.map(one, jobs):
            good &= ok
            print(text, flush=True)
    print("ALL PASS" if good else "SOME FAILED")
    sys.exit(not good)
