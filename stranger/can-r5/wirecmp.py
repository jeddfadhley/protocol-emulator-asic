"""Compare the wire, bit by bit, with an independent reference encoder
(frame_bits + stuffing + CRC delimiter/ACK/EOF), and report the gaps.

    python3 stranger/can/wirecmp.py MSGS.json TRACE.txt
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import frame_bits, level_at, load_trace  # noqa: E402


def stuffed(m):
    out, rv, rn = [], None, 0
    for b in frame_bits(m):
        out.append(b)
        rn = rn + 1 if b == rv else 1
        rv = b
        if rn == 5:
            out.append(1 - b)
            rv, rn = 1 - b, 1
    return out + [1] * 10


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load_trace(sys.argv[2])
    falls = [t for t, v in ch[1:] if v == 0]
    t, bad, gaps, first, prev_end = 0, 0, [], None, None
    for i, m in enumerate(msgs):
        sof = next(f for f in falls if f >= t)
        ref = stuffed(m)
        wire = [level_at(ch, sof + 100 * k + 50) for k in range(len(ref))]
        inside = [tt for tt, v in ch[1:] if sof <= tt < sof + 100 * len(ref)]
        off = [tt for tt in inside if (tt - sof) % 100]
        if wire != ref or off:
            bad += 1
            print("MISMATCH", i, m, off[:3])
        if prev_end is None:
            first = sof
        else:
            gaps.append(sof - prev_end)
        prev_end = sof + 100 * len(ref)
        t = prev_end
    print(f"{len(msgs)} frames, {bad} mismatches; first SOF at clock {first}; "
          f"min EOF-end-to-SOF {min(gaps) if gaps else None} clocks; "
          f"last pin change {ch[-1][0]}, last EOF end {prev_end}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
