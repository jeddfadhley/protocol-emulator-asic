"""Independent checker for a J1850 VPW trace (written from TASK.md).

    python3 check.py MSGS.json TRACE.txt TOTAL_CLOCKS

Decodes pin 8 from run_handin.py's --trace and checks every limit in
TASK.md: Tv1/Tv2/Tv3 windows, EOF to the end, IFS between frames and from
reset, 8 symbols per byte, CRC, one frame per message, frame length.
"""
import json
import sys

CLK_US = 0.02


def crc8(data):
    c = 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c ^ 0xFF


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    total = int(sys.argv[3])
    ch = []
    for line in open(sys.argv[2]):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> 8 & 1))
    # edges of pin 8
    edges, last = [], 0
    if ch[0][1] != 0:
        print("FAIL: pin 8 not passive at clock 0")
        return 1
    for n, v in ch:
        if v != last:
            edges.append((n, v))
            last = v
    if last != 0:
        print("FAIL: line ends active")
        return 1
    errs = []
    frames, i, prev_end = [], 0, 0
    while i < len(edges):
        t0, v = edges[i]
        assert v == 1
        gap = (t0 - prev_end) * CLK_US
        if gap < 298:
            errs.append(f"IFS {gap:.2f} us before SOF at {t0}")
        sof = (edges[i + 1][0] - t0) * CLK_US
        if not 198 <= sof <= 202:
            errs.append(f"SOF {sof:.2f} us at {t0}")
        bits, j, minmax = [], i + 1, [1e9, 0]
        # symbols until a passive period longer than a long symbol (EOF)
        while True:
            ts, lvl = edges[j]
            nxt = edges[j + 1][0] if j + 1 < len(edges) else total
            d = (nxt - ts) * CLK_US
            if lvl == 0 and d > 200:      # EOF
                if j + 1 < len(edges) and False:
                    pass
                break
            if 62 <= d <= 66:
                short = True
            elif 126 <= d <= 130:
                short = False
            else:
                errs.append(f"bad symbol {d:.2f} us level {lvl} at {ts}")
                short = d < 96
            minmax = [min(minmax[0], d), max(minmax[1], d)]
            bits.append((1 if short else 0) if lvl else (0 if short else 1))
            j += 1
        eof_start = edges[j][0]
        nxt = edges[j + 1][0] if j + 1 < len(edges) else total
        eof = (nxt - eof_start) * CLK_US
        if eof < 278:
            errs.append(f"EOF {eof:.2f} us at {eof_start}")
        if len(bits) % 8:
            errs.append(f"frame at {t0}: {len(bits)} bits")
        by = [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits) // 8 * 8, 8)]
        frames.append((t0, by, minmax))
        prev_end = eof_start
        i = j + 1
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for k, (m, (t0, by, mm)) in enumerate(zip(msgs, frames)):
        want = list(m) + [crc8(m)]
        if by != want:
            errs.append(f"frame {k}: got {[hex(b) for b in by]} want {[hex(b) for b in want]}")
        if len(by) > 12:
            errs.append(f"frame {k}: {len(by)} bytes")
    syms = [mm for _, _, mm in frames]
    print(f"{len(frames)} frames; symbol range {min(s[0] for s in syms):.2f}..{max(s[1] for s in syms):.2f} us")
    for e in errs[:20]:
        print("FAIL:", e)
    print("OK" if not errs else f"{len(errs)} problems")
    return 1 if errs else 0


if __name__ == "__main__":
    assert crc8(b"123456789") == 0x4B
    sys.exit(main())
