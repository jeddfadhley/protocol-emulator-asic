"""Independent decoder/checker for a Qi trace (from run_handin.py --trace),
written from TASK.md. Usage: python3 check.py MSGS.json TRACE.txt"""
import json
import sys

BIT = (24039, 26041)
HALF = (12020, 13020)
QUIET = 50000
PIN = 8


def edges(path):
    out, last = [], None
    for line in open(path):
        n, v = line.split()
        lvl = int(v, 16) >> PIN & 1
        if last is not None and lvl != last:
            out.append(int(n))
        last = lvl
    return out


def inr(d, r):
    return r[0] <= d <= r[1]


def decode(ts, msgs):
    errs, packets = [], []
    i, prev_end = 0, 0
    while i < len(ts):
        if ts[i] - prev_end < QUIET:
            errs.append(f"quiet before packet at {ts[i]}: {ts[i] - prev_end}")
        bits, durs, halves = [], [], []
        while True:
            t = ts[i]
            if i + 1 >= len(ts):
                errs.append(f"trace ends inside a bit at {t}")
                return packets, errs
            d = ts[i + 1] - t
            if d > 30000:       # no closing transition
                errs.append(f"bit at {t} not closed ({d})")
                i += 1
                break
            if d < 18000:       # ONE: half, then the next transition ends it
                if i + 2 >= len(ts):
                    errs.append(f"ONE at {t} without end")
                    return packets, errs
                d2 = ts[i + 2] - ts[i + 1]
                halves += [d, d2]
                durs.append(ts[i + 2] - t)
                bits.append(1)
                i += 2
            else:
                durs.append(d)
                bits.append(0)
                i += 1
            # packet over if the next transition is far (this one closed it)
            if i + 1 >= len(ts) or ts[i + 1] - ts[i] > 30000:
                prev_end = ts[i]
                i += 1
                break
        for d in durs:
            if not inr(d, BIT):
                errs.append(f"bit duration {d}")
        for h in halves:
            if not inr(h, HALF):
                errs.append(f"half {h}")
        # parse
        p = 0
        while p < len(bits) and bits[p] == 1:
            p += 1
        pre = p
        if not 11 <= pre <= 25:
            errs.append(f"preamble {pre}")
        body = bits[p:]
        if len(body) % 11:
            errs.append(f"body length {len(body)} not a multiple of 11")
        bs = []
        for k in range(0, len(body) - 10, 11):
            fr = body[k:k + 11]
            if fr[0] != 0 or fr[10] != 1:
                errs.append(f"framing {fr}")
            v = sum(b << j for j, b in enumerate(fr[1:9]))
            if (sum(fr[1:10]) & 1) != 1:
                errs.append(f"parity byte {v:#x}")
            bs.append(v)
        packets.append((pre, bs, min(durs), max(durs), min(halves), max(halves)))
    return packets, errs


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ts = edges(sys.argv[2])
    # a lone setup edge (the idle level) is allowed before the first packet
    if ts and len(ts) > 1 and ts[1] - ts[0] > QUIET:
        print("setup edge at", ts[0])
        start = ts[0]
        ts = ts[1:]
    else:
        start = 0
    packets, errs = decode(ts, msgs) if True else None
    if len(packets) != len(msgs):
        errs.append(f"{len(packets)} packets for {len(msgs)} messages")
    for k, (pk, m) in enumerate(zip(packets, msgs)):
        pre, bs, dmin, dmax, hmin, hmax = pk
        x = 0
        for b in m:
            x ^= b
        want = list(m) + [x]
        ok = bs == want
        print(f"#{k} pre={pre} bytes={len(bs)} {'OK' if ok else 'MISMATCH'} "
              f"bit {dmin}..{dmax} half {hmin}..{hmax}")
        if not ok:
            errs.append(f"#{k}: got {[hex(b) for b in bs]} want {[hex(b) for b in want]}")
    print("first edge", ts[0] if ts else None, "from", start)
    print("ERRORS:" if errs else "ALL OK", *errs[:20], sep="\n  ")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
