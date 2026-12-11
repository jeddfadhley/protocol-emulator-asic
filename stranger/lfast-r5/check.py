"""Independent checker for the LFAST waveform (written from TASK.md).

    python3 stranger/lfast/check.py MSGS.json TRACE.txt

Decodes TXP (pin 8 = bit 8 of the trace value) and checks: idle 0 at start,
sync 0xA84B, header (size code, channel type 4+ch, CTS), payload, sleep bit
0, every edge within +-1 clock of a multiple of 10 from the frame's first
rising edge, >= 100 clocks of 0 between the end of the sleep bit and the
next frame's first edge, no other edges, one frame per message in order.
"""
import json
import sys

BIT = 10
SIZE = {1: 0, 4: 1, 8: 2, 12: 3, 16: 4, 32: 5, 64: 6, 36: 7}
CODE2LEN = {v: k for k, v in SIZE.items()}


def load_trace(path, pin=8):
    edges = []          # (clock, new level)
    last = None
    end = 0
    for line in open(path):
        c, v = line.split()
        c, v = int(c), int(v, 16)
        end = c
        lvl = v >> pin & 1
        if last is None:
            if lvl != 0:
                raise SystemExit(f"TXP is {lvl} at clock {c} (trace start)")
        elif lvl != last:
            edges.append((c, lvl))
        last = lvl
    return edges


def level_at(edges, t):
    lvl = 0
    for c, l in edges:
        if c > t:
            break
        lvl = l
    return lvl


def main():
    items = json.load(open(sys.argv[1]))
    msgs = [it["msg"] for it in items]
    edges = load_trace(sys.argv[2])
    errs = []
    i = 0
    prev_end = None
    for k, m in enumerate(msgs):
        if i >= len(edges):
            errs.append(f"msg {k}: no frame")
            break
        t0, l0 = edges[i]
        if l0 != 1:
            errs.append(f"msg {k}: first edge at {t0} is falling")
        if prev_end is not None and t0 - prev_end < 100:
            errs.append(f"msg {k}: idle gap {t0 - prev_end} < 100 clocks")
        n = len(m["data"])
        nbits = 16 + 8 + 8 * n + 1
        bits = [level_at(edges, t0 + BIT * j + BIT // 2) for j in range(nbits)]
        frame_end = t0 + BIT * nbits
        # alignment of every edge inside the frame
        j = i
        while j < len(edges) and edges[j][0] < frame_end + 1:
            off = (edges[j][0] - t0) % BIT
            if off not in (0, 1, BIT - 1):
                errs.append(f"msg {k}: edge at {edges[j][0]} off by {off} clocks")
            j += 1
        i = j
        val = lambda a, b: int("".join(map(str, bits[a:b])), 2)
        if val(0, 16) != 0xA84B:
            errs.append(f"msg {k}: sync {val(0,16):04x}")
        hdr = val(16, 24)
        code, ctype, cts = hdr >> 5, hdr >> 1 & 15, hdr & 1
        if CODE2LEN.get(code) != n:
            errs.append(f"msg {k}: size code {code:03b} for {n} bytes")
        if ctype != 4 + m["ch"]:
            errs.append(f"msg {k}: channel type {ctype} for ch {m['ch']}")
        if cts != m["cts"]:
            errs.append(f"msg {k}: cts {cts}")
        data = [val(24 + 8 * b, 32 + 8 * b) for b in range(n)]
        if data != list(m["data"]):
            errs.append(f"msg {k}: data {data} != {m['data']}")
        if bits[-1] != 0:
            errs.append(f"msg {k}: sleep bit 1")
        if level_at(edges, frame_end) != 0:
            errs.append(f"msg {k}: line not 0 after frame")
        prev_end = frame_end
        print(f"msg {k}: start {t0} hdr {hdr:08b} len {n} ok so far: {not errs}")
    if i < len(edges):
        errs.append(f"{len(edges) - i} extra edges from clock {edges[i][0]}")
    print("\n".join(errs) if errs else "ALL OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
