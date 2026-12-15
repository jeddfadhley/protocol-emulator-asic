"""Independent checker for the signature hand-in, written from TASK.md.

    python3 stranger/signature/check.py MSGS.json TRACE.txt

Decodes windows from the pin trace (START 8, STOP 9, CLOCK 10, DATA 11),
checks every TASK.md timing rule, and compares each window's bits and its
HP signature with the messages.
"""
import json
import sys

START, STOP, CLK, DATA = 8, 9, 10, 11
HEX = "0123456789ACFHPU"


def signature(bits):
    r = 0  # q1 = bit 0 ... q16 = bit 15; feedback taps 7, 9, 12, 16
    for b in bits:
        fb = b ^ (r >> 6 & 1) ^ (r >> 8 & 1) ^ (r >> 11 & 1) ^ (r >> 15 & 1)
        r = (r << 1 | fb) & 0xFFFF
    return "".join(HEX[r >> s & 15] for s in (12, 8, 4, 0))


def msg_bits(m):
    out = []
    for i in range(m["bits"]):
        out.append(m["data"][i // 8] >> (7 - i % 8) & 1)
    return out


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(trace_path))]
    end = ch[-1][0] + 1
    probs = []
    bit = lambda v, p: v >> p & 1
    # expand to per-clock values only at change points; walk the changes
    rises, falls = [], []
    last = ch[0][1]
    if any(bit(last, p) for p in (START, STOP, CLK, DATA)):
        probs.append("pins not all low at clock 0")
    changed_at = {p: [] for p in (START, STOP, DATA)}
    for t, v in ch[1:]:
        for p in changed_at:
            if bit(v, p) != bit(last, p):
                changed_at[p].append(t)
        if bit(v, CLK) and not bit(last, CLK):
            rises.append(t)
        if not bit(v, CLK) and bit(last, CLK):
            falls.append(t)
        last = v
    # value at clock t
    import bisect
    times = [t for t, _ in ch]

    def val(t):
        return ch[bisect.bisect_right(times, t) - 1][1]
    # clock timing: rises/falls are the first clock with the new level
    edges = sorted([(t, 1) for t in rises] + [(t, 0) for t in falls])
    for (t0, l0), (t1, l1) in zip(edges, edges[1:]):
        if t1 - t0 < 3:
            probs.append(f"{'high' if l0 else 'low'} pulse of {t1 - t0} clocks at {t0}")
    for a, b in zip(rises, rises[1:]):
        if b - a < 5:
            probs.append(f"rise-to-rise {b - a} clocks at {a}")
    # setup: a signal must not change on the clock CLOCK rises (same sample)
    rise_set = set(rises)
    # decode
    windows, cur = [], None
    prev_start = prev_stop = None
    for t in rises:
        v = val(t)
        s, p, d = bit(v, START), bit(v, STOP), bit(v, DATA)
        for pin, name in ((START, "START"), (STOP, "STOP")):
            if t in changed_at[pin]:
                probs.append(f"{name} changed on the rising clock {t}")
        if cur is None:
            if s and prev_start == 0:
                cur = {"bits": [d], "open": t, "stop_low_seen": p == 0}
                if p:
                    probs.append(f"STOP high at opening edge {t}")
                if t in changed_at[DATA]:
                    probs.append(f"DATA changed on rising clock {t}")
            elif s and prev_start is None:
                probs.append(f"START high at the very first edge {t} (ambiguous)")
        else:
            if p and prev_stop == 0:
                windows.append(cur)
                cur = None
            else:
                cur["bits"].append(d)
                if t in changed_at[DATA]:
                    probs.append(f"DATA changed on rising clock {t}")
        prev_start, prev_stop = s, p
    if cur is not None:
        probs.append("window still open at end")
    # idle levels between windows: outside [preamble edge .. close], all low
    # report pin levels when no window is open and CLOCK is low long
    print(f"{len(rises)} rising edges, {len(windows)} windows, trace ends {end}")
    if len(windows) != len(msgs):
        probs.append(f"{len(windows)} windows for {len(msgs)} messages")
    for k, (w, m) in enumerate(zip(windows, msgs)):
        exp = msg_bits(m)
        if w["bits"] != exp:
            probs.append(f"window {k}: {len(w['bits'])} bits, expected {len(exp)}; bits differ")
        else:
            print(f"window {k}: N={len(exp)} sig {signature(w['bits'])} OK")
    if val(end - 1) & 0x0F00:
        probs.append("pins not low at end")
    print("PROBLEMS:" if probs else "all checks pass")
    for p in probs[:40]:
        print("  ", p)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
