"""Independent I2S (Philips) checker for a run_handin.py trace, written from
TASK.md (not used by the hand-in).
usage: python3 check_i2s.py MSGS.json TRACE.txt"""
import bisect
import json
import sys

SCK, WS, SD = 8, 9, 10


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = []
    for line in open(trace_path):
        c, v = line.split()
        ch.append((int(c), int(v, 16)))
    end = ch[-1][0] + 1
    vals = []
    for i, (c, v) in enumerate(ch):
        nxt = ch[i + 1][0] if i + 1 < len(ch) else end
        vals += [v] * (nxt - c)

    def bit(t, p):
        return (vals[t] >> p) & 1

    errs = []
    rises = [t for t in range(1, len(vals)) if bit(t - 1, SCK) == 0 and bit(t, SCK) == 1]
    falls = [t for t in range(1, len(vals)) if bit(t - 1, SCK) == 1 and bit(t, SCK) == 0]
    nframes = sum(len(m) for m in msgs)
    if len(rises) != 1 + 64 * nframes:
        errs.append(f"{len(rises)} rising edges, expected {1 + 64 * nframes}")
    # a pause is allowed only after rise index 64*cum (the lead, or a message's last LSB)
    allowed, cum = {0}, 0
    for m in msgs:
        cum += len(m)
        allowed.add(64 * cum)
    paused_before = set()
    for i in range(1, len(rises)):
        p = rises[i] - rises[i - 1]
        if not 15 <= p <= 17:
            if (i - 1) in allowed and i - 1 > 0:
                paused_before.add(i)
            else:
                errs.append(f"period {p} between rises {i-1},{i} at clock {rises[i]}")
    edges = sorted([(t, 1) for t in rises] + [(t, 0) for t in falls])
    for (t0, _), (t1, _) in zip(edges, edges[1:]):
        if t1 - t0 < 6:
            errs.append(f"SCK phase {t1-t0} clocks at {t0}")
    if bit(len(vals) - 1, SCK) != 0:
        errs.append("SCK not low at end")
    for t in range(1, len(vals)):
        d = (vals[t] ^ vals[t - 1]) & ((1 << WS) | (1 << SD))
        if not d:
            continue
        if bit(t - 1, SCK) == 0 and bit(t, SCK) == 1:
            errs.append(f"WS/SD change on rising clock {t}")
        k = bisect.bisect_right(rises, t) - 1
        nxt = k + 1
        if k < 0:
            if rises and rises[0] - t < 3:
                errs.append(f"change at {t} too close to first rise")
            continue
        if nxt >= len(rises):
            errs.append(f"WS/SD change at {t} after the last rising edge")
        elif nxt in paused_before:
            if rises[nxt] - t < 3:
                errs.append(f"change at {t} only {rises[nxt]-t} clocks before rise after pause")
        elif t - rises[k] > 11:
            errs.append(f"change at {t} is {t - rises[k]} clocks after rise at {rises[k]}")
    ws = [bit(t, WS) for t in rises]
    sd = [bit(t, SD) for t in rises]
    if ws and ws[0] != 0:
        errs.append("lead period WS not low")
    got = []
    i = 1
    while i + 64 <= len(rises):
        pair = []
        for c in range(2):
            v = 0
            for b in range(32):
                idx = i + 32 * c + b
                v = v << 1 | sd[idx]
                exp_ws = c if b < 31 else 1 - c
                if ws[idx] != exp_ws:
                    errs.append(f"WS wrong at rise {idx} (frame {(i-1)//64}, ch {c}, bit {31-b})")
            pair.append(v - (1 << 32) if v >> 31 else v)
        got.append(pair)
        i += 64
    exp = [list(p) for m in msgs for p in m]
    if got != exp:
        bad = [k for k in range(max(len(got), len(exp)))
               if k >= len(got) or k >= len(exp) or got[k] != exp[k]]
        errs.append(f"data mismatch at frames {bad[:5]}")
    periods = sorted({rises[i] - rises[i - 1] for i in range(1, len(rises)) if i not in paused_before})
    highs = sorted({falls[bisect.bisect_left(falls, r)] - r for r in rises if bisect.bisect_left(falls, r) < len(falls)})
    print(f"frames {nframes}, rises {len(rises)}, periods {periods}, high times {highs}, "
          f"pauses before rise idx {sorted(paused_before)}")
    print("ERRORS:" if errs else "OK", *errs[:20], sep="\n  ")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
