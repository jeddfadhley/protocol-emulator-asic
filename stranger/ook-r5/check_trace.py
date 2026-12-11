"""Decode an OOK (Oregon Scientific v3.0) trace from run_handin.py and check it
against TASK.md: python3 check_trace.py MSGS.json TRACE.txt"""
import json
import sys

CLK = 50e6
H = 24414.0625            # half cell, clocks
CELL = 2 * H
PIN = 8


def expected_bits(m):
    nib = [(m["id"] >> s) & 15 for s in (12, 8, 4, 0)] + [m["channel"] & 15,
           (m["rolling"] >> 4) & 15, m["rolling"] & 15, m["flags"] & 15] + list(m["data"])
    s = sum(nib) & 0xFF
    allnib = [0xA] + nib + [s & 15, s >> 4]
    bits = [1] * 24
    for n in allnib:
        bits += [(n >> i) & 1 for i in range(4)]
    return bits


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    edges, last, end = [], 0, 0
    first = True
    for line in open(trace_path):
        c, v = line.split()
        c, lvl = int(c), (int(v, 16) >> PIN) & 1
        end = c
        if first:
            first = False
            if lvl:
                print("FAIL: line high at clock 0")
            last = lvl
            continue
        if lvl != last:
            edges.append((c, lvl))
            last = lvl
    if last:
        print("FAIL: line high at end")
    # split into messages at low gaps longer than 3 bit cells
    groups, cur = [], []
    for e in edges:
        if cur and e[1] == 1 and e[0] - cur[-1][0] > 3 * CELL:
            groups.append(cur)
            cur = []
        cur.append(e)
    if cur:
        groups.append(cur)
    ok = len(groups) == len(msgs)
    if not ok:
        print(f"FAIL: {len(groups)} bursts for {len(msgs)} messages")
    prev_end = None
    worst = 0.0
    for i, (g, m) in enumerate(zip(groups, msgs)):
        t0 = g[0][0]
        ks = [round((t - t0) / H) for t, _ in g]
        # least-squares fit t = a + b k
        n = len(g)
        mk = sum(ks) / n
        mt = sum(t for t, _ in g) / n
        b = sum((k - mk) * (t - mt) for k, (t, _) in zip(ks, g)) / sum((k - mk) ** 2 for k in ks)
        a = mt - b * mk
        rate = CLK / (2 * b)
        dev = max(abs(t - (a + b * k)) for k, (t, _) in zip(ks, g))
        worst = max(worst, dev)
        if abs(rate - 1024) > 10.24:
            ok = False
            print(f"FAIL msg {i}: rate {rate:.3f}")
        if dev > 0.1 * CELL:
            ok = False
            print(f"FAIL msg {i}: edge off grid by {dev:.0f} clocks")
        for (t1, _), (t2, _) in zip(g, g[1:]):
            if t2 - t1 > CELL * 1.1:
                ok = False
                print(f"FAIL msg {i}: level lasts {t2 - t1} clocks")
        # half-cell levels
        kmax = ks[-1]
        halves = []
        j = 0
        lvl = 0
        for k in range(kmax):
            while j < len(ks) and ks[j] <= k:
                lvl = g[j][1]
                j += 1
            halves.append(lvl)
        if len(halves) % 2:
            halves.append(0)
        bits = []
        for h in range(0, len(halves), 2):
            p = (halves[h], halves[h + 1])
            bits.append({(1, 0): 1, (0, 1): 0}.get(p, "X"))
        exp = expected_bits(m)
        if bits != exp:
            ok = False
            print(f"FAIL msg {i}: bits differ\n got {bits}\n exp {exp}")
        cell_end = a + b * len(halves)
        if prev_end is not None:
            gap = (t0 - prev_end) / CLK * 1e3
            if gap < 10:
                ok = False
                print(f"FAIL msg {i}: gap {gap:.3f} ms")
        else:
            gap = None
        print(f"msg {i}: {len(bits)} bits, rate {rate:.4f} Hz, worst edge {dev:.1f} clk, "
              f"gap before {gap if gap is None else round(gap, 3)} ms, start {t0}")
        prev_end = cell_end
    if end > 100_000_000:
        ok = False
        print("FAIL: past 100M clocks")
    print("last change at", end, "| worst edge deviation", round(worst, 1), "clocks")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
