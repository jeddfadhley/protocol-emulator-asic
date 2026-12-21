"""Strict SQUISH decoder from TASK.md "Receiver (normative)", run on a
run_tx.py --trace file. Usage: python3 check.py MSGS.json TRACE.txt SETUP_END
Exits 0 only if the decode equals the messages with no error. Also reports
the spacing histogram and minimum gap between messages."""
import collections
import json
import sys


def decode(samples_changes, start, end, wire=0):
    # rebuild flips of the wire from the change list, within [start, end)
    flips, level = [], None
    for clk, v in samples_changes:
        b = (v >> wire) & 1
        if clk <= start:
            level = b
            continue
        if clk >= end:
            break
        if b != level:
            flips.append(clk - start)
            level = b
    n_samples = end - start
    msgs, errors, spacings, gaps = [], [], collections.Counter(), []
    groups = []
    for i, f in enumerate(flips):
        if i == 0 or f - flips[i - 1] >= 250:
            if i:
                gaps.append(f - flips[i - 1])
            groups.append([f])
        else:
            d = f - flips[i - 1]
            if d > 81:
                errors.append(f"spacing {d} at {f}")
            groups[-1].append(f)
    if flips and n_samples - flips[-1] < 250:
        errors.append("last message cut off")
    for g in groups:
        if len(g) < 2:
            errors.append(f"lone flip at {g[0]}")
            continue
        lens = []
        for a, b in zip(g, g[1:]):
            d = b - a
            spacings[d] += 1
            n = int(d / 5 + 0.5)
            if not (8 <= n <= 16 and abs(d - 5 * n) <= 1):
                errors.append(f"timing error d={d} at {a}")
            lens.append(n)
        if lens[0] != 12:
            errors.append(f"first symbol {lens[0]} at {g[0]}")
        bits = []
        for k in range(1, len(lens)):
            p, n = lens[k - 1], lens[k]
            if p in (8, 16):
                if n != 12:
                    errors.append(f"no snap after {p} at {g[k]}")
            elif n == p + 1:
                bits.append(1)
            elif n == p - 1:
                bits.append(0)
            else:
                errors.append(f"bad step {p}->{n} at {g[k]}")
        if lens[-1] in (8, 16):
            errors.append(f"ends on {lens[-1]} at {g[0]}")
        if len(bits) % 8 or not 8 <= len(bits) <= 128:
            errors.append(f"bit count {len(bits)} at {g[0]}")
        msgs.append([int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - len(bits) % 8, 8)])
    return msgs, errors, spacings, gaps


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    changes = []
    for line in open(sys.argv[2]):
        c, v = line.split()
        changes.append((int(c), int(v, 16)))
    start = int(sys.argv[3])
    end = int(sys.argv[4])
    # idle level at capture start must be what the wire then shows: check no
    # flip at the first sample is handled by decode (sample 0 is the reference)
    got, errors, spacings, gaps = decode(changes, start, end)
    print("spacings:", dict(sorted(spacings.items())))
    print("min gap between messages:", min(gaps) if gaps else None)
    print("errors:", errors[:10])
    ok = got == msgs and not errors
    if got != msgs:
        print("MISMATCH\n got", got, "\n exp", msgs)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
