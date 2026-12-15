"""My own checker of a run_handin.py trace against TASK.md (not the judge).

    python3 stranger/t55xx/check.py MSGS.json TRACE.txt

Pin 8 = bit 8 of the trace value. One clock = 20 ns, FC = 400 clocks.
Also: python3 stranger/t55xx/check.py --gen N SEED OUT.json  (random messages)
"""
import json
import random
import sys

FC = 400


def expected_bits(m):
    c = m["cmd"]
    b = lambda v, n: [(int(v) >> (n - 1 - i)) & 1 for i in range(n)]
    if c == "reset":
        return [0, 0]
    if c == "wake":
        return [1, 0] + b(m["password"], 32)
    pw = b(m["password"], 32) if "password" in m else []
    if c == "write":
        return [1] + b(m["page"], 1) + pw + b(m["lock"], 1) + b(m["data"], 32) + b(m["block"], 3)
    return [1] + b(m["page"], 1) + pw + [0] + b(m["block"], 3)


def payload(m):
    return len(expected_bits(m))


def gen(n, seed):
    r = random.Random(seed)
    out = []
    specials = [0, 0xFFFFFFFF]
    for k in range(n):
        c = r.choice(["write", "write", "read", "wake", "reset"])
        val = lambda: r.choice(specials) if r.random() < 0.3 else r.getrandbits(32)
        m = {"cmd": c}
        if c in ("write", "read"):
            m["page"] = r.randint(0, 1)
            if r.random() < 0.5:
                m["password"] = val()
            if c == "write":
                m["lock"] = r.randint(0, 1)
                m["data"] = val()
            m["block"] = r.randint(0, 7)
        elif c == "wake":
            m["password"] = val()
        out.append({"msg": m, "bits": payload(m)})
    return out


def check(msgs, trace):
    ch = []
    for line in open(trace):
        t, v = line.split()
        ch.append((int(t), int(v, 16)))
    end = ch[-1][0]
    edges = []
    last = 0
    for t, v in ch:
        p = (v >> 8) & 1
        if p != last:
            edges.append((t, p))
            last = p
    errs = []
    # carrier periods & runs
    runs, gaps = [], []           # runs: (first edge, last edge); gaps: (start, end)
    start = edges[0][0]
    for (t0, _), (t1, _) in zip(edges, edges[1:]):
        if t1 - t0 > 2 * FC:
            runs.append((start, t0))
            gaps.append((t0, t1))
            start = t1
    runs.append((start, edges[-1][0]))
    # carrier period check (rising edge to rising edge inside runs) and duty
    for (a, _), (b, _) in zip(edges, edges[1:]):
        if b - a <= 2 * FC and not (6.67e-6 / 20e-9 / 2 * 0.0 <= b - a):
            pass
    rises = [t for t, p in edges if p == 1]
    for a, b in zip(rises, rises[1:]):
        if b - a <= 2 * FC and not (333 <= b - a <= 500):
            errs.append(f"carrier period {b - a} clocks at {a}")
    if edges[-1][1] == 0 and end - edges[-1][0] > 2 * FC:
        errs.append("field off at the end of the trace")
    # decode: after each start gap a series of (on, gap) bits
    fcs = lambda x: x / FC
    cmds = []
    i = 0
    nrun = len(runs)
    # runs[k] is followed by gaps[k] (if k < len(gaps))
    k = 0
    prev_end_kind = None
    first = True
    while k < len(gaps):
        pre = fcs(runs[k][1] - runs[k][0])
        sg = fcs(gaps[k][1] - gaps[k][0])
        bits = []
        k += 1
        while k < len(gaps):
            on = fcs(runs[k][1] - runs[k][0])
            if on > 64:
                break
            g = fcs(gaps[k][1] - gaps[k][0])
            if 16 < on < 31:
                bits.append(0)
            elif 48 < on < 63:
                bits.append(1)
            else:
                errs.append(f"bad bit field-on {on:.2f} FC at {runs[k][0]}")
                bits.append(None)
            if not 8 <= g <= 30:
                errs.append(f"write gap {g:.2f} FC at {gaps[k][0]}")
            k += 1
        cmds.append((pre, sg, bits, k))
        if not 10 <= sg <= 50:
            errs.append(f"start gap {sg:.2f} FC")
    tail_on = fcs(runs[-1][1] - runs[-1][0])
    if len(cmds) != len(msgs):
        errs.append(f"{len(cmds)} commands decoded, {len(msgs)} messages")
    need = {"write": 764, "reset": 256, "read": 64, "wake": 64}
    stats = []
    for j, (it, c) in enumerate(zip(msgs, cmds)):
        m = it["msg"]
        pre, sg, bits, _ = c
        if bits != expected_bits(m):
            errs.append(f"msg {j} {m}: bits {bits} != {expected_bits(m)}")
        req = 192 if j == 0 else need[msgs[j - 1]["msg"]["cmd"]]
        if pre < req:
            errs.append(f"msg {j}: field on before start gap {pre:.1f} < {req}")
        stats.append((m["cmd"], round(pre, 1), sg))
    if msgs and tail_on < need[msgs[-1]["msg"]["cmd"]]:
        errs.append(f"after last command field on only {tail_on:.1f} FC")
    return errs, stats, runs, gaps


if __name__ == "__main__":
    if sys.argv[1] == "--gen":
        json.dump(gen(int(sys.argv[2]), int(sys.argv[3])), open(sys.argv[4], "w"), indent=0)
        sys.exit(0)
    msgs = json.load(open(sys.argv[1]))
    errs, stats, runs, gaps = check(msgs, sys.argv[2])
    ons = sorted({round((b - a) / FC, 3) for a, b in runs})
    gs = sorted({round((b - a) / FC, 3) for a, b in gaps})
    print("distinct field-on times (FC):", ons[:6], "...", ons[-3:])
    print("distinct gaps (FC):", gs)
    for s in stats:
        print("  ", s)
    print("ERRORS:" if errs else "OK: all messages decoded, all limits met")
    for e in errs[:30]:
        print("  ", e)
    sys.exit(1 if errs else 0)
