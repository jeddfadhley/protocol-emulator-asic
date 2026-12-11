"""Independent check of an MDIO trace (written from TASK.md, not from the firmware).

    python3 stranger/mdio/check.py MSGS.json TRACE.txt

TRACE is run_handin.py's --trace output: "<clock> <hex>" at each change,
bit 0 = MDIO (uio[0]), bit 8 = MDC (uo_out[0]). Decodes Clause 22 frames from
the MDIO level at each rising MDC edge and checks the timing limits.
"""
import json
import sys

CLK_NS = 20


def load(path):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    return ch


def expand(ch, end):
    s = []
    for i, (n, v) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else end
        s.extend([v] * (nxt - n))
    return s


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = load(sys.argv[2])
    end = ch[-1][0] + 2000
    s = expand(ch, end)
    mdc = [(v >> 8) & 1 for v in s]
    mdio = [v & 1 for v in s]
    errs = []
    rises = [k for k in range(1, len(s)) if mdc[k] and not mdc[k - 1]]
    falls = [k for k in range(1, len(s)) if not mdc[k] and mdc[k - 1]]
    # MDC timing
    for a, b in zip(rises, rises[1:]):
        if (b - a) * CLK_NS < 400:
            errs.append(f"period {(b - a) * CLK_NS} ns at {a}")
    for r in rises:
        f = next((f for f in falls if f > r), None)
        if f is not None and (f - r) * CLK_NS < 160:
            errs.append(f"high {(f - r) * CLK_NS} ns at {r}")
    for f in falls:
        r = next((r for r in rises if r > f), None)
        if r is not None and (r - f) * CLK_NS < 160:
            errs.append(f"low {(r - f) * CLK_NS} ns at {f}")
    # MDIO must not change on the clock MDC rises, nor within 10 ns: with 20 ns
    # samples that means no change at clock r (compared with r-1).
    mdio_changes = {k for k in range(1, len(s)) if mdio[k] != mdio[k - 1]}
    for r in rises:
        if r in mdio_changes:
            errs.append(f"MDIO changes with MDC rising at {r}")
    bits = [mdio[r] for r in rises]
    # decode frames
    frames, i, ones = [], 0, 0
    while i < len(bits):
        if bits[i] == 1:
            ones += 1
            i += 1
            continue
        # a 0 after a run of ones: ST must be 01
        if ones < 32:
            errs.append(f"frame at bit {i} with only {ones} preamble ones")
        if i + 1 >= len(bits) or bits[i + 1] != 1:
            errs.append(f"bad ST at bit {i}")
        f = bits[i:i + 32]
        if len(f) < 32:
            errs.append(f"truncated frame at bit {i}")
            break
        op = f[2] << 1 | f[3]
        phy = int("".join(map(str, f[4:9])), 2)
        reg = int("".join(map(str, f[9:14])), 2)
        ta = f[14:16]
        data = int("".join(map(str, f[16:32])), 2)
        r = rises[i]
        frames.append(dict(op=op, phy=phy, reg=reg, ta=ta, data=data, at=r, start=i))
        i += 32
        ones = 0
    if len(frames) != len(msgs):
        errs.append(f"{len(frames)} frames for {len(msgs)} messages")
    for k, (m, f) in enumerate(zip(msgs, frames)):
        if m["op"] == "write":
            ok = f["op"] == 1 and f["ta"] == [1, 0] and f["data"] == m["data"]
        else:
            ok = f["op"] == 2 and f["ta"][0] == 1
        ok = ok and f["phy"] == m["phy"] and f["reg"] == m["reg"]
        if not ok:
            errs.append(f"frame {k}: got {f}, want {m}")
    print(f"{len(rises)} MDC rises, {len(frames)} frames, last clock {ch[-1][0]}")
    periods = sorted({b - a for a, b in zip(rises, rises[1:])})
    print("distinct periods (clocks):", periods[:6], "...", periods[-3:])
    for e in errs[:20]:
        print("ERROR", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
