"""Checks a run_handin.py trace against TASK.md for em4100.

python3 stranger/em4100/check_em4100.py MSGS.json TRACE.txt

Builds the expected 64-bit frames from the messages (written from TASK.md,
independently of the firmware), then walks the transitions of pin 8:
first a rise, idle >= 1 bit before the first cell, each frame's edges at
their ideal grid places (+-200 clocks, grid from the frame's first edge),
gaps high, exactly one final fall and nothing after it.
"""
import json
import sys

BIT, HALFB, TOL = 25600, 12800, 200
PIN = 8


def frame_bits(c, d):
    v = (c << 32) | d
    bits = [1] * 9
    rows = []
    for g in range(10):
        nib = (v >> (36 - 4 * g)) & 0xF
        row = [(nib >> (3 - i)) & 1 for i in range(4)]
        rows.append(row)
        bits += row + [sum(row) & 1]
    bits += [sum(r[i] for r in rows) & 1 for i in range(4)]
    bits += [0]
    assert len(bits) == 64
    return bits


def edges_of(bits):
    """Ideal transitions of one frame, relative to its first transition (the
    middle of header bit 1), as (time, new level); the line is high before."""
    lvl, t_ev = 1, []
    for k, b in enumerate(bits):
        first, second = b, 1 - b
        t0 = k * BIT - HALFB
        if first != lvl:
            t_ev.append((t0, first))
        t_ev.append((t0 + HALFB, second))
        lvl = second
    assert t_ev[0] == (0, 0) and lvl == 1
    return t_ev


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    ch = []
    prev = None
    for line in open(sys.argv[2]):
        n, v = line.split()
        lv = (int(v, 16) >> PIN) & 1
        if lv != prev:
            ch.append((int(n), lv))
            prev = lv
    errs = []
    # ch[0] is clock 0's level
    if ch[0][1] != 0:
        errs.append("line not low at clock 0")
    tr = ch[1:]
    if not tr or tr[0][1] != 1:
        errs.append("first transition is not a rise")
    rise = tr[0][0]
    i = 1
    last_end = None
    worst = 0
    for m_i, m in enumerate(msgs):
        ev = edges_of(frame_bits(m["customer"], m["id"]))
        if i >= len(tr):
            errs.append(f"msg {m_i}: no frame")
            break
        t0 = tr[i][0]
        cell0 = t0 - HALFB
        if m_i == 0 and cell0 - rise < BIT - TOL:
            errs.append(f"idle before first frame only {cell0 - rise} clocks")
        if last_end is not None and cell0 < last_end - TOL:
            errs.append(f"msg {m_i}: overlaps previous frame ({cell0 - last_end})")
        for k, (t, lv) in enumerate(ev):
            if i + k >= len(tr):
                errs.append(f"msg {m_i}: frame cut at edge {k}")
                break
            at, alv = tr[i + k]
            err = at - t0 - t
            worst = max(worst, abs(err))
            if alv != lv or abs(err) > TOL:
                errs.append(f"msg {m_i} edge {k}: got ({at - t0},{alv}) want ({t},{lv})")
                break
        i += len(ev)
        last_end = t0 + 64 * BIT - HALFB
        print(f"msg {m_i}: frame first edge at {t0}, gap before cell "
              f"{(cell0 - (last_prev if m_i else rise))}")
        last_prev = last_end
    rest = tr[i:]
    if len(rest) != 1 or rest[0][1] != 0:
        errs.append(f"after frames expected one fall, got {rest[:5]}")
    else:
        print(f"final fall {rest[0][0] - last_end} clocks after last stop bit")
    print(f"worst edge error {worst} clocks")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs[:20]))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
