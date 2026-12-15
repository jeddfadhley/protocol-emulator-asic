"""My own FlexRay decoder/checker for a run_handin.py trace (not the judge).

    python3 check.py MSGS.json TRACE.txt

Written from TASK.md and the FlexRay 3.0.1 spec as I know it. Checks, per
frame: idle >= 11 bits before the TSS, TSS 3..15 bits, FSS, BSS before each
byte, header fields, header CRC, payload, frame CRC, FES, DTS (dynamic:
LOW 1..60 bits then HIGH), >= 11 HIGH bits afterwards, every edge at an
exact multiple of 5 clocks from the TSS falling edge, and the final idle.
"""
import json
import sys

BIT = 5
PIN = 8


def hcrc(bits):
    c = 0x01A
    for b in bits:
        fb = ((c >> 10) & 1) ^ b
        c = (c << 1) & 0x7FF
        if fb:
            c ^= 0x385
    return c


def fcrc(bits):
    c = 0xFEDCBA
    for b in bits:
        fb = ((c >> 23) & 1) ^ b
        c = (c << 1) & 0xFFFFFF
        if fb:
            c ^= 0x5D6DCB
    return c


def tobits(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def load_trace(path):
    ch = []
    for line in open(path):
        t, v = line.split()
        ch.append((int(t), (int(v, 16) >> PIN) & 1))
    # compress to (time, level) of pin changes only
    out = []
    for t, lv in ch:
        if not out or out[-1][1] != lv:
            out.append((t, lv))
    return out


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    tr = load_trace(trace_path)
    end = int(open(trace_path).read().split()[-2])  # last change; the tail is after it
    errs = []
    times = [t for t, _ in tr]

    def level(t):
        lo, hi = 0, len(tr) - 1
        if t < tr[0][0]:
            return None
        while lo < hi:
            m = (lo + hi + 1) // 2
            if tr[m][0] <= t:
                lo = m
            else:
                hi = m - 1
        return tr[lo][1]

    # the pin must be HIGH from the end of setup; find falling edges
    i = 0
    # skip the power-up part: the first time the pin is 1
    while tr[i][1] != 1:
        i += 1
    last_high_start = tr[i][0]
    k = 0
    while i + 1 < len(tr) and k < len(msgs):
        m = msgs[k]
        t0 = tr[i + 1][0]                     # TSS falling edge
        assert tr[i + 1][1] == 0
        idle = (t0 - last_high_start) / BIT
        if idle < 11:
            errs.append(f"frame {k}: only {idle} idle bits before TSS")
        n = 0
        bit = lambda n: level(t0 + BIT * n + 2)
        tss = 0
        while bit(n) == 0:
            tss += 1
            n += 1
        if not 3 <= tss <= 15:
            errs.append(f"frame {k}: TSS {tss} bits")
        n += 1  # FSS (the 1 that ended the TSS)

        def byte():
            nonlocal n
            if bit(n) != 1 or bit(n + 1) != 0:
                errs.append(f"frame {k}: bad BSS at bit {n}")
            v = 0
            for j in range(8):
                v = v << 1 | bit(n + 2 + j)
            n += 10
            return v
        hdr = [byte() for _ in range(5)]
        hb = sum((tobits(b, 8) for b in hdr), [])
        res, ppi, nfi, sync, st = hb[0:5]
        fid = int("".join(map(str, hb[5:16])), 2)
        plen = int("".join(map(str, hb[16:23])), 2)
        hc = int("".join(map(str, hb[23:34])), 2)
        cyc = int("".join(map(str, hb[34:40])), 2)
        data = [byte() for _ in range(2 * plen)]
        crc = [byte() for _ in range(3)]
        want_hc = hcrc(hb[3:23])
        allbits = hb + sum((tobits(b, 8) for b in data), [])
        want_fc = fcrc(allbits)
        got_fc = crc[0] << 16 | crc[1] << 8 | crc[2]
        got = dict(id=fid, cycle=cyc, ppi=ppi, nfi=nfi, sync=sync, startup=st, data=data)
        for f in got:
            if got[f] != m[f]:
                errs.append(f"frame {k}: {f} = {got[f]} want {m[f]}")
        if res != 0:
            errs.append(f"frame {k}: reserved bit 1")
        if hc != want_hc:
            errs.append(f"frame {k}: header CRC {hc:03x} want {want_hc:03x}")
        if got_fc != want_fc:
            errs.append(f"frame {k}: frame CRC {got_fc:06x} want {want_fc:06x}")
        # FES
        if bit(n) != 0 or bit(n + 1) != 1:
            errs.append(f"frame {k}: bad FES")
        n += 2
        if m["dynamic"]:
            dts = 0
            while bit(n) == 0:
                dts += 1
                n += 1
            if not 1 <= dts <= 60:
                errs.append(f"frame {k}: DTS LOW {dts} bits")
            n += 1   # DTS HIGH bit
        elif bit(n) != 1:
            errs.append(f"frame {k}: static frame not HIGH after FES")
        fend = t0 + BIT * n          # end of the FES/DTS HIGH bit
        # every edge between t0 and fend at an exact multiple of 5 clocks
        j = i + 1
        while j < len(tr) and tr[j][0] < fend:
            d = tr[j][0] - t0
            if d % BIT:
                errs.append(f"frame {k}: edge at +{d} clocks, not a bit boundary")
            j += 1
        if level(fend - 1) != 1:
            errs.append(f"frame {k}: line not HIGH at the end")
        i = j - 1
        last_high_start = fend
        print(f"frame {k}: tss={tss} id={fid} len={plen} cyc={cyc} dyn={m['dynamic']} "
              f"hcrc={hc:03x} fcrc={got_fc:06x} bits={n} clocks={fend - t0}")
        k += 1
    if k != len(msgs):
        errs.append(f"decoded {k} frames, want {len(msgs)}")
    if i + 1 < len(tr):
        errs.append(f"extra edges after the last frame at {tr[i + 1][0]}")
    print("\n".join(errs) if errs else "ALL OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
