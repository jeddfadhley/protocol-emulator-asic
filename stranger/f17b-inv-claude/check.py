"""Strict NOTCH decoder written from TASK.md's receiver procedure.

    python3 stranger/f17b/check.py MSGS.json TRACE.txt SETUP_END

Decodes the capture (from clock SETUP_END to the end of the trace) and
compares with the messages in MSGS.json. Also reports slot lengths and
MARK fractions seen, and the check of TASK.md's worked example.
"""
import json
import sys


class DecodeError(Exception):
    pass


def check_value(addr, data):
    syms = []
    for val, k in [(addr, 4), (len(data), 4)] + [(b, 8) for b in data]:
        for s in range(k - 2, -1, -2):
            syms.append(val >> s & 3)
    x = 0
    for v in syms:
        x = (7 * x + v + 1) & 0xFF
    return x


def load(trace, start):
    changes = []
    for line in open(trace):
        n, v = line.split()
        changes.append((int(n), int(v, 16)))
    end = changes[-1][0] + 1  # model ran past; trace end = last change at least
    return changes, end


def edges_from(changes, start, total):
    """Return (FRAME level list as runs, frame edge samples, mark edge samples, level at 0)."""
    # sample i of the capture = clock start + i
    lvl = 0
    for n, v in changes:
        if n <= start:
            lvl = v
    f0, m0 = lvl & 1, lvl >> 1 & 1
    fe, me = [], []
    pf, pm = f0, m0
    for n, v in changes:
        if n <= start:
            continue
        f, m = v & 1, v >> 1 & 1
        if f != pf:
            fe.append(n - start)
        if m != pm:
            me.append(n - start)
        pf, pm = f, m
    return f0, m0, fe, me


def decode(f0, m0, fe, me, nsamples, stats):
    if f0 or m0:
        raise DecodeError("wire high at sample 0")
    msgs = []
    used_marks = set()
    i = 0  # index into fe; fe[i] should be a rising edge when starting a message
    level_after = lambda k: (k + 1) % 2  # FRAME starts 0, so after edge k level is (k+1)%2
    while i < len(fe):
        assert level_after(i) == 1
        slots = []
        k = i
        while True:
            s = fe[k]
            e = fe[k + 1] if k + 1 < len(fe) else nsamples
            run_len = e - s
            high = level_after(k) == 1
            if high:
                if k + 1 >= len(fe):
                    raise DecodeError("cut off (high run reaches end)")
                if not 240 <= run_len <= 1040:
                    raise DecodeError(f"HIGH slot length {run_len} at {s}")
                slots.append((s, e))
            else:
                if run_len > 1040:
                    break  # GAP
                if k + 1 >= len(fe):
                    raise DecodeError("cut off (low run <= 1040 reaches end)")
                if run_len < 240:
                    raise DecodeError(f"LOW slot length {run_len} at {s}")
                slots.append((s, e))
            k += 1
        # message slots
        syms = []
        for idx, (s, e) in enumerate(slots):
            owned = [m for m in me if s <= m < e]
            used_marks.update(owned)
            T = e - s
            stats.setdefault("T", set()).add(T)
            if idx == 0:
                if owned:
                    raise DecodeError(f"MARK in HEADER slot at {s}")
                continue
            if len(owned) != 1:
                raise DecodeError(f"data slot at {s} owns {len(owned)} MARK edges")
            d = owned[0] - s
            vs = [v for v in range(4) if 10 * abs(5 * d - (v + 1) * T) <= 3 * T]
            if not vs:
                raise DecodeError(f"no window: d={d} T={T} at {s}")
            stats.setdefault("frac", set()).add((d, T))
            syms.append(vs[0])
        if len(syms) < 8:
            raise DecodeError("fewer than 8 data slots")
        addr = syms[0] << 2 | syms[1]
        n = syms[2] << 2 | syms[3]
        if len(syms) != 4 * n + 8:
            raise DecodeError(f"data slot count {len(syms)} != 4N+8 (N={n})")
        x = 0
        for v in syms[:-4]:
            x = (7 * x + v + 1) & 0xFF
        chk = syms[-4] << 6 | syms[-3] << 4 | syms[-2] << 2 | syms[-1]
        if chk != x:
            raise DecodeError(f"CHECK {chk} != {x}")
        data = []
        for j in range(n):
            q = syms[4 + 4 * j: 8 + 4 * j]
            data.append(q[0] << 6 | q[1] << 4 | q[2] << 2 | q[3])
        msgs.append({"addr": addr, "data": data})
        gap = (fe[k + 1] if k + 1 < len(fe) else nsamples) - fe[k]
        stats.setdefault("gap", []).append(gap)
        i = k + 1
    stray = [m for m in me if m not in used_marks]
    if stray:
        raise DecodeError(f"MARK edges outside every message: {stray[:5]}")
    return msgs


def main():
    msgs_file, trace, start = sys.argv[1], sys.argv[2], int(sys.argv[3])
    total = int(sys.argv[4]) if len(sys.argv) > 4 else None
    want = [it["msg"] for it in json.load(open(msgs_file))]
    changes, last = load(trace, start)
    nsamples = (total - start) if total else last - start
    f0, m0, fe, me = edges_from(changes, start, nsamples)
    stats = {}
    try:
        got = decode(f0, m0, fe, me, nsamples, stats)
    except DecodeError as e:
        print("DECODE ERROR:", e)
        return 1
    print("slot lengths seen:", sorted(stats.get("T", [])))
    print("(d, T) seen:", sorted(stats.get("frac", [])))
    print("gaps (FRAME low after a message, last one to capture end):", stats.get("gap"))
    print("tail after last FRAME edge:", nsamples - (fe[-1] if fe else 0))
    ok = got == want
    print("decoded", len(got), "messages; match:", ok)
    if not ok:
        for a, b in zip(got, want):
            if a != b:
                print("got", a, "want", b)
    return 0 if ok else 1


if __name__ == "__main__":
    assert check_value(5, [27]) == 75
    sys.exit(main())
