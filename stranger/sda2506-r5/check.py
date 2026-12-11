"""Independent check of an sda2506 trace against TASK.md.

    python3 stranger/sda2506/check.py MSGS.json TRACE.txt

Decodes commands from CLK/DATA/CE (pins 8, 9, 10 of the trace value) and
checks every timing limit TASK.md lists; compares the decoded commands with
the messages.
"""
import json
import sys

CLK, DATA, CE = 8, 9, 10
US = 50


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        n, v = line.split()
        ch.append((int(n), int(v, 16)))
    end = ch[-1][0]
    errs = []
    # per-pin edges
    prev = None
    ev = []  # (clock, pin, new level)
    for n, v in ch:
        for p in (CLK, DATA, CE):
            b = v >> p & 1
            if prev is None or (prev >> p & 1) != b:
                ev.append((n, p, b))
        prev = v
    lvl = {CLK: 0, DATA: 0, CE: 0}
    last_data_change = -10**9
    last_rise = None
    last_fall = None
    last_ce_rise = None
    ce_fall = None
    bits = []
    cmds = []
    pending_rise_data = None   # (clock of rise, data) for hold check
    for n, p, b in ev:
        if n == 0:
            lvl[p] = b
            if p == DATA:
                last_data_change = 0
            continue
        if p == CLK and b == 1:
            if lvl[CE] == 0:
                errs.append(f"{n}: CLK rise with CE low")
            if n - last_data_change < US:
                errs.append(f"{n}: DATA setup {n - last_data_change} clocks")
            if last_fall is not None and last_fall > (last_ce_rise or -1) \
                    and n - last_fall < 4 * US:
                errs.append(f"{n}: CLK low {n - last_fall}")
            if last_ce_rise is not None and n - last_ce_rise < 4 * US:
                errs.append(f"{n}: CE rise to CLK rise {n - last_ce_rise}")
            bits.append(lvl[DATA])
            last_rise = n
            pending_rise_data = n
        elif p == CLK and b == 0:
            if last_rise is not None and n - last_rise < 4 * US:
                errs.append(f"{n}: CLK high {n - last_rise}")
            if lvl[CE] == 0:
                errs.append(f"{n}: CLK fall with CE low")
            last_fall = n
        elif p == DATA:
            if pending_rise_data is not None and n - pending_rise_data < US:
                errs.append(f"{n}: DATA hold {n - pending_rise_data}")
            if lvl[CE] == 0:
                errs.append(f"{n}: DATA changed with CE low")
            last_data_change = n
        elif p == CE and b == 0:
            if lvl[CLK]:
                errs.append(f"{n}: CE fell with CLK high")
            if last_fall is not None and n - last_fall < 4 * US:
                errs.append(f"{n}: last CLK fall to CE fall {n - last_fall}")
            if n - last_data_change < US:
                errs.append(f"{n}: mode select setup {n - last_data_change}")
            ce_fall = n
            mode = lvl[DATA]
        elif p == CE and b == 1:
            if ce_fall is not None:
                if n - ce_fall < 10_000 * US:
                    errs.append(f"{n}: CE low only {n - ce_fall}")
                cmds.append((bits, mode, ce_fall, n))
            bits = []
            last_ce_rise = n
            ce_fall = None
        lvl[p] = b
    if lvl[CE] == 0:
        errs.append("trace ends with CE low")
    if end > 20_000_000:
        errs.append(f"run is {end} clocks")
    # decode
    got = []
    for bits, mode, a, b in cmds:
        def val(bs):
            return sum(x << i for i, x in enumerate(bs))
        if len(bits) == 16 and bits[15] == 1 and mode == 0:
            got.append({"op": "write", "addr": val(bits[8:15]), "data": val(bits[0:8])})
        elif len(bits) == 8 and bits[7] == 1 and mode == 1:
            got.append({"op": "erase", "addr": val(bits[0:7])})
        else:
            got.append({"bad": bits, "mode": mode})
    for i, (a, b) in enumerate(zip(msgs, got)):
        if a != b:
            errs.append(f"msg {i}: sent {a} decoded {b}")
    if len(msgs) != len(got):
        errs.append(f"{len(msgs)} messages, {len(got)} decoded")
    # report a few measured values
    print(f"{len(got)} commands decoded, trace end {end} clocks ({end / 50e3:.1f} ms)")
    if cmds:
        print("CE low widths (us):", sorted({(b - a) / US for _, _, a, b in cmds}))
    for e in errs[:30]:
        print("ERROR", e)
    print("OK" if not errs else f"{len(errs)} errors")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
