"""Strict RATIOSTROBE decoder, written from TASK.md only (for self-checking).

    python3 decode.py TRACE.txt START END [MSGS.json]

TRACE is run_tx.py's --trace output ("<clock> <hex>" per change). The capture
is samples START..END-1 (START = the clock setup() returned, END = total
clocks). Wire 0 = STB = bit 0, wire 1 = DAT = bit 1. Prints the messages and
every error; with MSGS.json compares against the expected messages. Also
prints min/max of slot lengths, pulse widths, digit offsets and gaps.
"""
import json
import sys


def rotl5(c):
    return ((c << 5) | (c >> 7)) & 0xFFF


def check_of(h, words):
    c = 0x5A3
    for x in [h] + list(words):
        c = rotl5(c) ^ x
    return c


def load(path, start, end):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    # level at sample `start`
    lvl = 0
    i = 0
    while i < len(ch) and ch[i][0] <= start:
        lvl = ch[i][1]
        i += 1
    first = lvl & 3
    edges = {0: [], 1: []}  # wire -> list of (index, new level)
    prev = first
    for n, v in ch[i:]:
        if n >= end:
            break
        cur = v & 3
        for w in (0, 1):
            if (cur ^ prev) >> w & 1:
                edges[w].append((n - start, cur >> w & 1))
        prev = cur
    return first, prev, edges, end - start


def decode(first, last, edges, nsamp):
    errs, msgs = [], []
    st = {"T": [], "W": [], "off": [], "gap": []}
    if first:
        errs.append("1: first sample high")
    if last:
        errs.append("1: last sample high")
    stb = [i for i, _ in edges[0]]
    rises = [i for i, l in edges[1] if l == 1]
    falls = [i for i, l in edges[1] if l == 0]
    # pulses
    pulses = []
    for r in rises:
        f = next((x for x in falls if x > r), None)
        pulses.append((r, f))
        if f is None:
            errs.append(f"8/1: DAT pulse at {r} never falls")
        else:
            w = f - r
            st["W"].append(w)
            if not 31 <= w <= 49:
                errs.append(f"2: pulse width {w} at {r}")
    used = set()
    k = 0
    prev_end = None
    while k < len(stb):
        e0 = stb[k]
        if prev_end is not None:
            st["gap"].append(e0 - prev_end)
            if e0 - prev_end < 2000:
                errs.append(f"6: gap {e0 - prev_end} at {e0}")
        digits = []
        D = None
        j = 0
        while True:
            if k + j + 1 >= len(stb):
                errs.append(f"8: frame at {e0} cut off after {j} slots")
                return msgs, errs, st
            a, b = stb[k + j], stb[k + j + 1]
            T = b - a
            st["T"].append(T)
            if not 530 <= T <= 670:
                errs.append(f"3: slot length {T} at {a}")
            inslot = [p for p in pulses if a <= p[0] < b]
            if len(inslot) != 1:
                errs.append(f"4: {len(inslot)} DAT rises in slot [{a},{b})")
                digits.append(None)
            else:
                r, f = inslot[0]
                used.add(r)
                if f is None or f >= b:
                    errs.append(f"4: pulse at {r} does not end in its slot")
                d = r - a
                fit = [kk for kk in range(8) if 4 * abs(10 * d - (kk + 1) * T) <= T]
                if len(fit) != 1:
                    errs.append(f"4: position {d} (T={T}) fits {fit}")
                    digits.append(None)
                else:
                    digits.append(fit[0])
                    st["off"].append(10 * d - (fit[0] + 1) * T)
            j += 1
            if j == 1 and digits[0] is not None:
                D = 4 * (digits[0] + 1) + 5
            if D is None:
                errs.append("slot 0 undecodable")
                return msgs, errs, st
            if j == D:
                break
        # STB level check: rise at e0, fall at e_D
        if None not in digits:
            h = digits[0]
            vals = []
            for m in range(h + 2):
                d4 = digits[1 + 4 * m: 5 + 4 * m]
                vals.append(512 * d4[0] + 64 * d4[1] + 8 * d4[2] + d4[3])
            words, chk = vals[:-1], vals[-1]
            if check_of(h, words) != chk:
                errs.append(f"7: CHECK {chk} != {check_of(h, words)} in frame at {e0}")
            msgs.append(words)
        prev_end = stb[k + D]
        k += D + 1
    for r, _ in pulses:
        if r not in used:
            errs.append(f"5: DAT rise at {r} outside every frame")
    return msgs, errs, st


def main():
    path, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    first, last, edges, n = load(path, start, end)
    msgs, errs, st = decode(first, last, edges, n)
    for k, v in st.items():
        if v:
            print(f"{k}: min {min(v)} max {max(v)} n {len(v)}")
    print("decoded", len(msgs), "messages")
    print("errors:", errs[:20] if errs else "none")
    ok = not errs
    if len(sys.argv) > 4:
        exp = [it["msg"] for it in json.load(open(sys.argv[4]))]
        same = exp == msgs
        print("match expected:", same)
        if not same:
            print("expected", exp)
            print("got     ", msgs)
        ok = ok and same
    print("RESULT", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
