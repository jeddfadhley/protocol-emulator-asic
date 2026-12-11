"""Independent SDQ waveform checker, written from TASK.md's limits.

usage: python3 check.py MSGS.json TRACE.txt      (trace from run_handin.py --trace)
       python3 check.py --gen N SEED OUT.json    (random test messages)
"""
import json
import random
import sys


def gen(n, seed, path):
    r = random.Random(seed)
    ms = [[0xCC, 0x12, 0x00], [0xFF], [0x00], [0x55, 0xAA], [0xFF] * 24, [0] * 24]
    ms += [[r.randrange(256) for _ in range(r.randint(1, 24))] for _ in range(n)]
    json.dump([{"msg": m, "bits": 8 * len(m)} for m in ms], open(path, "w"))


def check(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [(int(a), int(b, 16)) for a, b in (ln.split() for ln in open(trace_path))]
    runs, lvl, t0 = [], None, 0
    for t, v in ch:
        b = v & 1
        if b != lvl:
            if lvl is not None:
                runs.append((lvl, t0, t - t0))
            lvl, t0 = b, t
    runs.append((lvl, t0, None))
    errs = []
    if runs[0][0] != 1:
        errs.append("line not high at start")
    if runs[-1][0] != 1:
        errs.append("line not high at end")
    out, cur, bits, prev = [], None, [], None
    stats = {"break low": [], "1 low": [], "0 low": [], "tBR": [], "tc": [], "tREC": []}
    for lv, s, d in runs:
        if lv != 0:
            continue
        if d is None:
            errs.append("ends low"); break
        if d >= 650:
            kind = "B"
        elif 300 <= d <= 475:
            kind = "0"
        elif 50 <= d <= 175:
            kind = "1"
        else:
            errs.append(f"bad low {d} clocks at {s}")
            continue
        if prev:
            pk, pf, pr = prev
            if pk == "B":
                stats["tBR"].append(s - pr)
                if s - pr < 100:
                    errs.append(f"tBR {s - pr} at {s}")
            else:
                stats["tc"].append(s - pf)
                stats["tREC"].append(s - pr)
                if s - pf < 450:
                    errs.append(f"tc {s - pf} at {s}")
                if s - pr < 50:
                    errs.append(f"tREC {s - pr} at {s}")
        if kind == "B":
            stats["break low"].append(d)
            if cur is not None:
                out.append(bits)
            cur, bits = True, []
        else:
            stats[kind + " low"].append(d)
            if cur is None:
                errs.append(f"bit before any break at {s}")
                continue
            bits.append(int(kind == "1"))
        prev = (kind, s, s + d)
    if cur is not None:
        out.append(bits)
    got = []
    for bits in out:
        if len(bits) % 8:
            errs.append(f"message with {len(bits)} bits")
        got.append([sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits) - len(bits) % 8, 8)])
    if got != msgs:
        errs.append(f"decoded {len(got)} messages of {len(msgs)}: mismatch")
        for i, (g, m) in enumerate(zip(got, msgs)):
            if g != m:
                errs.append(f"msg {i}: got {g} want {m}")
                break
    for k, v in stats.items():
        if v:
            print(f"{k:10s} min {min(v):5d} max {max(v):6d}  n {len(v)}")
    print(f"{len(got)} messages decoded, last change at clock {ch[-1][0]}")
    print("OK" if not errs else "FAIL:\n  " + "\n  ".join(errs[:20]))
    return 0 if not errs else 1


if __name__ == "__main__":
    if sys.argv[1] == "--gen":
        gen(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    else:
        sys.exit(check(sys.argv[1], sys.argv[2]))
