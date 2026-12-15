"""Independent checker for a microwire trace (written from TASK.md and the
93LC46B data sheet as I know it). Usage:

    python3 stranger/microwire/check.py MSGS.json TRACE.txt

Trace lines are "<clock> <hex>" at pin changes (run_handin.py --trace);
CS = bit 8, SK = bit 9, DI = bit 10, DO = bit 0. 1 clock = 20 ns.
"""
import json
import sys

NS = 20
CS, SK, DI = 8, 9, 10


def need(ns):           # minimum whole clocks covering ns
    return -(-ns // NS)


def expected_bits(m):
    c = m["cmd"]
    a = m.get("addr", 0)
    abits = [(a >> i) & 1 for range_ in [0] for i in range(5, -1, -1)]
    head = {"READ": [1, 1, 0] + abits, "WRITE": [1, 0, 1] + abits,
            "ERASE": [1, 1, 1] + abits,
            "EWEN": [1, 0, 0, 1, 1, 0, 0, 0, 0], "EWDS": [1, 0, 0, 0, 0, 0, 0, 0, 0],
            "ERAL": [1, 0, 0, 1, 0, 0, 0, 0, 0], "WRAL": [1, 0, 0, 0, 1, 0, 0, 0, 0]}[c]
    if "data" in m:
        head += [(m["data"] >> i) & 1 for i in range(15, -1, -1)]
    if c == "READ":
        head += [0] * (16 * m["words"])
    return head


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split()))
          for l in open(trace_path)]
    errs = []
    # segment into per-signal edge lists
    events = []                       # (clock, cs, sk, di)
    for n, v in ch:
        events.append((n, v >> CS & 1, v >> SK & 1, v >> DI & 1))
    periods, cur = [], None
    prev = (0, 0, 0)
    last_cs_fall = None
    di_changes = []
    for n, cs, sk, di in events:
        pcs, psk, pdi = prev
        if di != pdi:
            di_changes.append(n)
        if cs and not pcs:
            if sk:
                errs.append(f"{n}: CS rose with SK high")
            if last_cs_fall is not None and n - last_cs_fall < need(250):
                errs.append(f"{n}: TCSL {n - last_cs_fall} clocks")
            cur = {"rise": n, "rises": [], "falls": [], "bits": []}
        if cur is not None and cs and pcs or (cs and not pcs):
            pass
        if sk != psk:
            if not cs and not (pcs and not cs):
                errs.append(f"{n}: SK moved with CS low")
            if cur is not None and cs:
                (cur["rises"] if sk else cur["falls"]).append(n)
                if sk:
                    cur["bits"].append(di)
        if pcs and not cs:
            if sk or psk:
                errs.append(f"{n}: SK not low when CS fell (sk={sk}, before={psk})")
            cur["fall"] = n
            periods.append(cur)
            cur = None
            last_cs_fall = n
        prev = (cs, sk, di)
    end = ch[-1][0]
    if cur is not None:
        errs.append("trace ends with CS high")
    if end > 10_000_000:
        errs.append(f"run is {end} clocks > 10M")
    if len(periods) != len(msgs):
        errs.append(f"{len(periods)} CS periods for {len(msgs)} messages")
    import bisect
    enabled = False
    busy_until = None
    for k, (p, m) in enumerate(zip(periods, msgs)):
        r, f = p["rises"], p["falls"]
        if not r:
            errs.append(f"msg {k}: no clocks")
            continue
        if r[0] - p["rise"] < need(100):
            errs.append(f"msg {k}: TCSS {r[0] - p['rise']}")
        if busy_until is not None and r[0] < busy_until:
            errs.append(f"msg {k}: start bit {busy_until - r[0]} clocks too early (busy)")
        busy_until = None
        for i, t in enumerate(r):
            # SK high: from rise to the next fall
            fi = bisect.bisect_right(f, t)
            if fi < len(f):
                if f[fi] - t < need(250):
                    errs.append(f"msg {k} bit {i}: TCKH {f[fi] - t}")
            if i:
                if t - r[i - 1] < need(500):
                    errs.append(f"msg {k} bit {i}: period {t - r[i - 1]}")
                lo = t - f[bisect.bisect_right(f, t) - 1]
                if lo < need(200):
                    errs.append(f"msg {k} bit {i}: TCKL {lo}")
            j = bisect.bisect_right(di_changes, t)
            before = di_changes[j - 1] if j else -10**9
            after = di_changes[j] if j < len(di_changes) else 10**12
            if t - before < need(100) or after - t < need(100):
                errs.append(f"msg {k} bit {i}: TDIS {t - before} / TDIH {after - t}")
        want = expected_bits(m)
        if p["bits"] != want:
            errs.append(f"msg {k} {m}: bits {''.join(map(str, p['bits']))} "
                        f"want {''.join(map(str, want))}")
        c = m["cmd"]
        if c == "EWEN":
            enabled = True
        elif c == "EWDS":
            enabled = False
        elif enabled and c in ("WRITE", "ERASE", "ERAL"):
            busy_until = p["fall"] + 6_000_000 // NS
        elif enabled and c == "WRAL":
            busy_until = p["fall"] + 15_000_000 // NS
    print(f"{len(periods)} CS periods, {len(msgs)} messages, run {end} clocks "
          f"({end * NS / 1e6:.2f} ms)")
    for e in errs[:40]:
        print("ERROR", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
