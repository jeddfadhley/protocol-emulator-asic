"""Independent checker for a run_handin.py trace (written from TASK.md).

    python3 check.py MSGS.json TRACE.txt

Decodes D+ (bit 8) / D- (bit 9) per clock: finds packets, fits each packet's
bit period to its J/K transitions, samples bits at mid-cell, undoes NRZI and
stuffing, checks SYNC, PID check nibble, CRC16 and compares with the messages;
checks the TASK.md timing limits.
"""
import json
import sys

CLK_NS = 20.0


def crc16_usb(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def load_trace(path, n_tail=1000):
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(path)]
    end = ch[-1][0] + n_tail
    lv = []
    for k, (t, v) in enumerate(ch):
        t2 = ch[k + 1][0] if k + 1 < len(ch) else end
        st = {(0, 1): "J", (1, 0): "K", (0, 0): "0", (1, 1): "1"}[(v >> 8 & 1, v >> 9 & 1)]
        lv.append((t, t2, st))
    return lv


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    runs = load_trace(sys.argv[2])
    errs = []
    # merge equal-state runs
    m = []
    for r in runs:
        if m and m[-1][2] == r[2]:
            m[-1] = (m[-1][0], r[1], r[2])
        else:
            m.append(r)
    runs = m
    if any(s == "1" for _, _, s in runs):
        errs.append("SE1 seen")
    # first J
    i = next(k for k, r in enumerate(runs) if r[2] == "J")
    pk = 0
    last_eop_end = None
    first_j = runs[i][0]
    while i < len(runs):
        t0, t1, s = runs[i]
        if s == "J":
            i += 1
            continue
        if s != "K":
            errs.append(f"unexpected {s} at {t0}")
            i += 1
            continue
        sop = t0
        jstart = runs[i - 1][0] if last_eop_end is None else last_eop_end
        if (sop - jstart) < 2 * 33.333 - 1:
            errs.append(f"pkt {pk}: only {sop - jstart} clocks of J before SOP")
        # collect transitions until SE0
        k = i
        trans = []
        while k < len(runs) and runs[k][2] in "JK":
            trans.append(runs[k][0])
            k += 1
        se0 = runs[k]
        assert se0[2] == "0", se0
        # fit period: transitions at sop + n*T; estimate n by rough T
        T0 = 100 / 3
        ns = [round((t - sop) / T0) for t in trans]
        for _ in range(3):
            # least squares t = a + n*T
            N = len(ns)
            sx, sy = sum(ns), sum(trans)
            sxx = sum(n * n for n in ns)
            sxy = sum(n * t for n, t in zip(ns, trans))
            T = (N * sxy - sx * sy) / (N * sxx - sx * sx) if N > 1 else T0
            a = (sy - T * sx) / N
            ns = [round((t - a) / T) for t in trans]
        rate = 1e3 / (T * CLK_NS)  # Mb/s
        if not 1.4775 <= rate <= 1.5225:
            errs.append(f"pkt {pk}: rate {rate:.4f}")
        # jitter
        for j in range(1, len(trans)):
            d = trans[j] - trans[j - 1]
            e = (d - round(d / T) * T) * CLK_NS
            if abs(e) > 95:
                errs.append(f"pkt {pk}: TUDJ1 {e:.1f} ns")
        for j in range(2, len(trans)):
            d = trans[j] - trans[j - 2]
            e = (d - round(d / T) * T) * CLK_NS
            if abs(e) > 150:
                errs.append(f"pkt {pk}: TUDJ2 {e:.1f} ns")
        nbits = round((se0[0] - a) / T)
        dl = (se0[0] - (a + nbits * T)) * CLK_NS
        # sample levels
        lvl = []
        for b in range(nbits):
            tt = a + (b + 0.5) * T
            st = next(r[2] for r in runs[i:k] if r[0] <= tt < r[1])
            lvl.append(st)
        # NRZI decode (line J before)
        prev = "J"
        bits = []
        for st in lvl:
            bits.append(1 if st == prev else 0)
            prev = st
        # destuff
        out, ones, stuffed = [], 0, 0
        skipnext = False
        for b in bits:
            if skipnext:
                if b != 0:
                    errs.append(f"pkt {pk}: stuff bit is 1")
                skipnext = False
                ones = 0
                stuffed += 1
                continue
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                skipnext = True
        if skipnext:
            errs.append(f"pkt {pk}: missing stuff bit before EOP")
        if not -40 <= dl <= 100:
            errs.append(f"pkt {pk}: EOP start offset {dl:.1f} ns")
        se0_ns = (se0[1] - se0[0]) * CLK_NS
        if not 1250 <= se0_ns <= 1500:
            errs.append(f"pkt {pk}: SE0 {se0_ns} ns")
        if k + 1 >= len(runs) or runs[k + 1][2] != "J":
            errs.append(f"pkt {pk}: SE0 not followed by J")
        if len(out) % 8:
            errs.append(f"pkt {pk}: {len(out)} bits, not whole bytes")
        by = [sum(out[8 * q + j] << j for j in range(8)) for q in range(len(out) // 8)]
        if by[0] != 0x80:
            errs.append(f"pkt {pk}: SYNC {by[0]:02x}")
        pid = by[1] & 0xF
        if (by[1] >> 4) != (~pid & 0xF):
            errs.append(f"pkt {pk}: PID check nibble bad {by[1]:02x}")
        if pid & 3 == 3:
            data, crc = by[2:-2], by[-2] | by[-1] << 8
            if crc != crc16_usb(data):
                errs.append(f"pkt {pk}: CRC {crc:04x} != {crc16_usb(data):04x}")
        else:
            data = by[2:]
        exp = msgs[pk] if pk < len(msgs) else None
        got = {"pid": pid, "data": data}
        if exp is None or exp["pid"] != pid or list(exp["data"]) != data:
            errs.append(f"pkt {pk}: got {got} expected {exp}")
        print(f"pkt {pk}: pid {pid:x} n={len(data)} bits={nbits} stuffed={stuffed} "
              f"T={T:.3f}clk rate={rate:.4f} eop_off={dl:+.1f}ns se0={se0_ns:.0f}ns")
        last_eop_end = se0[1]
        pk += 1
        i = k + 1
    if pk != len(msgs):
        errs.append(f"{pk} packets, {len(msgs)} messages")
    tail = runs[-1]
    if tail[2] != "J" or (tail[1] - tail[0]) < 34:
        errs.append("line not J long enough after last EOP")
    print("first J at clock", first_j)
    print("ERRORS:" if errs else "ALL OK", *errs, sep="\n  ")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
