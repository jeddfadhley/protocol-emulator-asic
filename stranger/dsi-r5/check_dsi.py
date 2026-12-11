"""Independent DSI checker written from TASK.md (not part of the hand-in).

    python3 check_dsi.py TRACE.txt MSGS.json

TRACE is run_handin.py's --trace output; the bus is pin 8 (bit 8). Decodes
every frame (start 0 + 8 bits MSB first, bi-phase, bit = level in the 2nd
half) and checks the TASK.md limits: half-bit runs 37,500-45,833 clocks,
double runs 75,000-91,667 (only between two mid-cell edges), idle high
>= 150,000 clocks from a frame's end (and from the start of the trace's
last low level before the first frame) to the next start-bit cell, and
high after the last frame to the end of the trace.
"""
import json
import sys

TE = 41666.67
H_LO, H_HI = 37500, 45833
F_LO, F_HI = 75000, 91667
IDLE = 150000


def runs_of(path, pin=8):
    ch = []
    last = None
    end = 0
    for line in open(path):
        n, v = line.split()
        n, lv = int(n), (int(v, 16) >> pin) & 1
        end = n
        if lv != last:
            ch.append((n, lv))
            last = lv
    return ch, end


def check(trace, msgs, tail_end=None):
    ch, last_change = runs_of(trace)
    errs = []
    # edges: list of (clock, new level)
    edges = ch[1:]
    level0 = ch[0][1]
    frames = []
    i = 0
    idle_start = 0 if level0 == 1 else None   # when the bus last went high outside a frame
    if level0 == 0:
        # power-up low: first edge must be rising
        if not edges or edges[0][1] != 1:
            errs.append("bus never goes high")
            return frames, errs
        idle_start = edges[0][0]
        i = 1
    stats = {"half": [], "full": [], "idle": []}
    while i < len(edges):
        t, lv = edges[i]
        if lv != 0:
            errs.append(f"unexpected rising edge at {t} outside a frame")
            i += 1
            continue
        # falling edge = middle of start bit; start cell began ~TE earlier
        cell_start = t - TE
        gap = cell_start - idle_start
        stats["idle"].append(gap)
        if gap < IDLE:
            errs.append(f"frame {len(frames)}: idle before start cell {gap:.0f} < {IDLE}")
        # first half of start bit is high: run from idle_start covers it; fine
        bits = []
        prev_mid = t
        cur = 0          # level after start bit mid edge
        j = i + 1
        ok = True
        cell_end = None
        for k in range(8):
            if j >= len(edges):
                errs.append(f"frame {len(frames)}: truncated at bit {k}")
                ok = False
                break
            t1, l1 = edges[j]
            d = t1 - prev_mid
            if F_LO <= d <= F_HI:
                # next mid edge, bit flips
                stats["full"].append(d)
                cur = l1
                prev_mid = t1
                j += 1
            elif H_LO <= d <= H_HI:
                stats["half"].append(d)
                # boundary edge; next must be the mid edge in half a bit
                if j + 1 >= len(edges):
                    errs.append(f"frame {len(frames)}: truncated after boundary bit {k}")
                    ok = False
                    break
                t2, l2 = edges[j + 1]
                d2 = t2 - t1
                if not (H_LO <= d2 <= H_HI):
                    errs.append(f"frame {len(frames)} bit {k}: half run {d2} out of limits")
                    ok = False
                    break
                stats["half"].append(d2)
                cur = l2
                prev_mid = t2
                j += 2
            else:
                errs.append(f"frame {len(frames)} bit {k}: run {d} at {t1} out of limits")
                ok = False
                break
            bits.append(cur)
        if not ok:
            break
        # end of last cell
        if cur == 0:
            t3, l3 = edges[j] if j < len(edges) else (None, None)
            if t3 is None:
                errs.append(f"frame {len(frames)}: stays low after last bit")
                break
            d3 = t3 - prev_mid
            if not (H_LO <= d3 <= H_HI):
                errs.append(f"frame {len(frames)}: last half run {d3} out of limits")
            stats["half"].append(d3)
            cell_end = t3
            j += 1
        else:
            cell_end = prev_mid + TE
            nxt = edges[j][0] if j < len(edges) else None
            if nxt is not None and nxt - prev_mid < H_LO:
                errs.append(f"frame {len(frames)}: last bit's high half too short")
        val = 0
        for b in bits:
            val = val << 1 | b
        frames.append(val)
        idle_start = cell_end
        i = j
    if tail_end is not None:
        stats["idle"].append(tail_end - idle_start)
        if tail_end - idle_start < IDLE:
            errs.append(f"idle after last frame {tail_end - idle_start:.0f} < {IDLE}")
    if frames != list(msgs):
        errs.append(f"decoded {frames} != sent {list(msgs)}")
    return frames, errs, stats


if __name__ == "__main__":
    trace, mj = sys.argv[1], sys.argv[2]
    end = int(sys.argv[3]) if len(sys.argv) > 3 else None
    msgs = [it["msg"] for it in json.load(open(mj))]
    frames, errs, st = check(trace, msgs, end)
    print("frames:", frames)
    for k, v in st.items():
        if v:
            print(f"{k}: n={len(v)} min={min(v):.0f} max={max(v):.0f}")
    print("OK" if not errs else "ERRORS:\n  " + "\n  ".join(errs))
    sys.exit(1 if errs else 0)
