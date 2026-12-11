"""Independent checker for a run_handin.py trace against TASK.md (PS/2 device->host).

    python3 stranger/ps2/check.py MSGS.json TRACE.txt

Clock = bit 0, Data = bit 1 of the trace value. 1 us = 50 clocks.
"""
import json
import sys

US = 50


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    expect = [b for m in msgs for b in m]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    # edges: (clock, line, new level)
    edges = []
    pc, pd = ch[0][1] & 1, (ch[0][1] >> 1) & 1
    if not (pc and pd):
        print("bus not idle at start", hex(ch[0][1]))
    for n, v in ch[1:]:
        c, d = v & 1, (v >> 1) & 1
        if c != pc and d != pd:
            print(f"ERR {n}: clock and data change on the same clock")
        if c != pc:
            edges.append((n, "C", c))
        if d != pd:
            edges.append((n, "D", d))
        pc, pd = c, d
    end_c, end_d = pc, pd
    errs = []
    got = []
    i = 0
    last_rise = 0          # start of recording counts as clock high since 0
    clock = 1
    while i < len(edges):
        n, l, v = edges[i]
        if l == "C":
            errs.append(f"{n}: clock edge outside a frame")
            i += 1
            continue
        if v != 0:
            errs.append(f"{n}: data rises outside a frame")
            i += 1
            continue
        # start bit
        t_start = n
        if t_start - last_rise < 50 * US:
            errs.append(f"{n}: start only {(t_start - last_rise) / US} us after clock rise")
        bits = []
        data = 0
        last_data_t = t_start
        last_rise_t = None
        prev_fall = None
        i += 1
        for k in range(11):
            # optional data transition (only in high phase, before the fall)
            if k > 0:
                if i < len(edges) and edges[i][1] == "D":
                    dn, _, dv = edges[i]
                    if dn - last_rise_t < 5 * US:
                        errs.append(f"{dn}: T2 {(dn - last_rise_t) / US} us")
                    data = dv
                    last_data_t = dn
                    i += 1
            else:
                data = 0
            # falling clock
            if i >= len(edges) or edges[i][1] != "C" or edges[i][2] != 0:
                errs.append(f"frame at {t_start}: expected clock fall for bit {k}, got {edges[i] if i < len(edges) else None}")
                break
            fn = edges[i][0]
            i += 1
            if last_data_t is not None and last_data_t > (last_rise_t or -1) and (k == 0 or last_data_t != None):
                if last_data_t >= (last_rise_t if last_rise_t is not None else -1):
                    t1 = fn - last_data_t
                    if (k == 0 or last_data_t > last_rise_t) and not (5 * US <= t1 <= 25 * US):
                        errs.append(f"{fn}: T1 {t1 / US} us (bit {k})")
            if last_rise_t is not None:
                hi = fn - last_rise_t
                if not (30 * US <= hi <= 50 * US):
                    errs.append(f"{fn}: clock high {hi / US} us")
            if prev_fall is not None:
                per = fn - prev_fall
                if not (60 * US <= per <= 100 * US):
                    errs.append(f"{fn}: period {per / US} us")
            prev_fall = fn
            bits.append(data)
            # rising clock, no data change while low
            if i >= len(edges) or edges[i][1] != "C" or edges[i][2] != 1:
                errs.append(f"frame at {t_start}: data change while clock low or no rise, bit {k}")
                break
            rn = edges[i][0]
            i += 1
            lo = rn - fn
            if not (30 * US <= lo <= 50 * US):
                errs.append(f"{rn}: clock low {lo / US} us")
            last_rise_t = rn
        last_rise = last_rise_t or last_rise
        if len(bits) == 11:
            if bits[0] != 0:
                errs.append(f"frame {t_start}: start bit 1")
            byte = sum(b << j for j, b in enumerate(bits[1:9]))
            if (sum(bits[1:10]) & 1) != 1:
                errs.append(f"frame {t_start}: parity wrong")
            if bits[10] != 1:
                errs.append(f"frame {t_start}: stop bit 0")
            got.append(byte)
    if not (end_c and end_d):
        errs.append("bus not idle at end")
    if got != expect:
        errs.append(f"bytes differ: got {len(got)} want {len(expect)}; first diff at "
                    f"{next((j for j, (a, b) in enumerate(zip(got, expect)) if a != b), min(len(got), len(expect)))}")
    for e in errs[:30]:
        print("ERR", e)
    print(f"{len(got)} frames decoded, {len(expect)} expected, {len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
