"""My own checker (not part of the firmware): make random messages, run the
hand-in through stranger/kit/run_handin.py, decode DATA (pin 8) from the
trace and check it against TASK.md.

    python3 stranger/dcf77/check.py [N_MESSAGES] [SEED]
"""
import datetime
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def make_msgs(n, rng):
    out = []
    d = datetime.datetime(2000, 1, 1) + datetime.timedelta(minutes=rng.randrange(100 * 365 * 24 * 60))
    for k in range(n):
        if k == 0 or rng.random() < 0.3:      # sometimes a jump, to cover more values
            d = datetime.datetime(2000, 1, 1) + datetime.timedelta(minutes=rng.randrange(100 * 365 * 24 * 60))
        else:
            d += datetime.timedelta(minutes=1)
        out.append({
            "special": rng.choice([0, 16383, rng.randrange(16384)]),
            "call": rng.randrange(2), "dst_announce": rng.randrange(2), "cest": rng.randrange(2),
            "leap_announce": rng.randrange(2),
            "minute": d.minute, "hour": d.hour, "day": d.day, "weekday": d.isoweekday(),
            "month": d.month, "year": d.year % 100,
        })
    return out


def bcd(v, n):
    b = (v // 10) << 4 | v % 10
    return [(b >> i) & 1 for i in range(n)]


def expected_bits(m):
    bits = [0] + [(m["special"] >> i) & 1 for i in range(14)]
    bits += [m["call"], m["dst_announce"], m["cest"], 1 - m["cest"], m["leap_announce"], 1]
    mi = bcd(m["minute"], 7)
    bits += mi + [sum(mi) & 1]
    ho = bcd(m["hour"], 6)
    bits += ho + [sum(ho) & 1]
    date = bcd(m["day"], 6) + [(m["weekday"] >> i) & 1 for i in range(3)] + bcd(m["month"], 5) + bcd(m["year"], 8)
    bits += date + [sum(date) & 1]
    assert len(bits) == 59
    return bits


def marks(trace_path, pin=8):
    """(start, length) of every high pulse on the pin."""
    out, level, start = [], 0, None
    for line in open(trace_path):
        t, v = line.split()
        t, b = int(t), (int(v, 16) >> pin) & 1
        if b != level:
            if b:
                start = t
            else:
                out.append((start, t - start))
            level = b
    if level:
        out.append((start, None))
    return out


def check(msgs, trace):
    errs = []
    ms = marks(trace)
    want = 1 + 59 * len(msgs)
    if len(ms) != want:
        errs.append(f"{len(ms)} marks, want {want}")
    if ms and ms[0][0] < 3000:
        errs.append(f"first mark at {ms[0][0]} < 3000")
    if ms and ms[-1][1] is None:
        errs.append("DATA high at the end")
    exp = []
    for m in msgs:
        exp += expected_bits(m)
    got = []
    for i, (s, w) in enumerate(ms):
        if i == 0:
            if w is None or not (99 <= w <= 101 or 199 <= w <= 201):
                errs.append(f"lead-in width {w}")
            continue
        sec = (i - 1) % 59
        gap = s - ms[i - 1][0]
        want_gap = 2000 if sec == 0 else 1000
        if abs(gap - want_gap) > 1:
            errs.append(f"mark {i} (second {sec}): gap {gap}, want {want_gap}")
        if w is not None and abs(w - 100) <= 1:
            got.append(0)
        elif w is not None and abs(w - 200) <= 1:
            got.append(1)
        else:
            got.append(None)
            errs.append(f"mark {i}: width {w}")
    for k in range(len(msgs)):
        g, e = got[59 * k:59 * k + 59], exp[59 * k:59 * k + 59]
        if g != e:
            errs.append(f"message {k}: bits differ at seconds {[i for i in range(59) if i >= len(g) or g[i] != e[i]]}")
    widths = sorted({w for _, w in ms})
    gaps = sorted({ms[i][0] - ms[i - 1][0] for i in range(1, len(ms))})
    return errs, ms, widths, gaps


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    msgs = make_msgs(n, rng)
    os.makedirs(TMP, exist_ok=True)
    mpath = os.path.join(TMP, f"msgs_{seed}.json")
    tpath = os.path.join(TMP, f"t_{seed}.txt")
    json.dump([{"msg": m, "bits": 48} for m in msgs], open(mpath, "w"))
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger", "kit", "run_handin.py"),
                        "dcf77", mpath, "--trace", tpath], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    errs, ms, widths, gaps = check(msgs, tpath)
    print(f"marks: {len(ms)}, first at {ms[0][0] if ms else None}, last ends {ms[-1][0] + (ms[-1][1] or 0) if ms else None}")
    print("widths seen:", widths, " gaps seen:", gaps)
    print("PASS" if not errs and r.returncode == 0 else "FAIL")
    for e in errs[:20]:
        print("  ", e)
    return 0 if not errs and r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
