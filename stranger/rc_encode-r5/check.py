"""Independent check of a run_handin.py trace against TASK.md (EV1527).

    python3 stranger/rc_encode/check.py MSGS.json TRACE.txt

Decodes DOUT (bit 8 of the trace value) into pulses and checks: low at
start and end, every word = 24 data bits + sync, 1T/3T widths within
+-10 %, sync high 1T +-10 % and sync low >= 9.765 ms, bits match.
"""
import json
import sys

CLK = 20e-9
T = 350e-6
LO1, HI1 = 0.9 * T, 1.1 * T
LO3, HI3 = 0.9 * 3 * T, 1.1 * 3 * T
SYNC_LOW = 31 * T * 0.9


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> 8 & 1))
    # edges of DOUT only
    edges, last = [], None
    for n, b in ch:
        if b != last:
            edges.append((n, b))
            last = b
    end = int(sys.argv[3]) if len(sys.argv) > 3 else None
    errs = []
    if edges[0][1] != 0:
        errs.append("DOUT not low at clock 0")
    if edges[-1][1] != 0:
        errs.append("DOUT not low at end")
    # pulses: (rise, fall, next_rise or None)
    rises = [n for n, b in edges if b == 1]
    falls = [n for n, b in edges if b == 0 and n > 0]
    pulses = []
    for i, r in enumerate(rises):
        f = next(x for x in falls if x > r)
        nr = rises[i + 1] if i + 1 < len(rises) else None
        pulses.append((r, f, nr))
    if len(pulses) != 25 * len(msgs):
        errs.append(f"{len(pulses)} pulses, expected {25 * len(msgs)}")
    worst = {"1T": [1e9, 0], "3T": [1e9, 0], "synclow": 1e9}

    def note(k, w):
        worst[k][0] = min(worst[k][0], w)
        worst[k][1] = max(worst[k][1], w)

    for m, msg in enumerate(msgs):
        want = [(msg["code"] >> i) & 1 for i in range(20)] + [(msg["data"] >> k) & 1 for k in range(4)]
        got = []
        for j in range(25):
            idx = 25 * m + j
            if idx >= len(pulses):
                break
            r, f, nr = pulses[idx]
            hi = (f - r) * CLK
            lo = ((nr if nr is not None else ch[-1][0] + (end or 0)) - f) * CLK
            if j < 24:
                if LO1 <= hi <= HI1 and LO3 <= lo <= HI3:
                    got.append(0); note("1T", hi); note("3T", lo)
                elif LO3 <= hi <= HI3 and LO1 <= lo <= HI1:
                    got.append(1); note("3T", hi); note("1T", lo)
                else:
                    errs.append(f"msg {m} bit {j}: high {hi*1e6:.1f} us low {lo*1e6:.1f} us")
                    got.append(None)
            else:
                if not (LO1 <= hi <= HI1):
                    errs.append(f"msg {m} sync high {hi*1e6:.1f} us")
                note("1T", hi)
                if nr is not None:
                    worst["synclow"] = min(worst["synclow"], lo)
                    if lo < SYNC_LOW:
                        errs.append(f"msg {m} sync low {lo*1e3:.3f} ms")
                else:
                    tail = (ch[-1][0] - f) * CLK
                    print(f"last sync low until last trace change: {tail*1e3:.3f} ms (+ tail clocks)")
        if got != want:
            errs.append(f"msg {m}: bits {got} != {want}")
    print("first rise at clock", rises[0] if rises else None)
    print("1T range us:", [round(x * 1e6, 3) for x in worst["1T"]],
          "3T range us:", [round(x * 1e6, 3) for x in worst["3T"]],
          "min sync low ms (between words):", round(worst["synclow"] * 1e3, 3))
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:30]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
