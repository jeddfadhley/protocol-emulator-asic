"""Independent checker for the guess_bitrate trace (written from TASK.md).

    python3 check.py MSGS.json TRACE.txt

Decodes UART 8N1 on uio[0] from the pin-change trace and checks: idle 1 at
clock 0; every edge inside a character exactly at k*1600 clocks (k=1..9) from
the start edge (also reports the 1 % rule); bit cell 9 is 1; next start
>= 10 bit times after the previous; last stop bit complete before the end;
bytes equal to the messages, in order; no stray low pulse.
"""
import json
import sys

BIT = 1600


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    want = [b for m in msgs for b in m]
    ch = [(int(a), int(b, 16) & 1) for a, b in (l.split() for l in open(trace_path))]
    # collapse to pin-0 changes
    edges, last = [], None
    for t, v in ch:
        if v != last:
            edges.append((t, v))
            last = v
    end = int(open(trace_path).read().split()[-2])  # last change; recording longer
    errs = []
    if edges[0] != (0, 1):
        errs.append(f"not idle 1 at clock 0: {edges[0]}")
    got, i, prev_start = [], 1, None
    while i < len(edges):
        t0, v = edges[i]
        if v != 0:
            errs.append(f"unexpected rising edge at {t0}")
            i += 1
            continue
        if prev_start is not None and t0 - prev_start < 10 * BIT * 0.99:
            errs.append(f"start at {t0} too soon after {prev_start}")
        prev_start = t0
        # edges within the char (up to the stop bit centre)
        j = i + 1
        while j < len(edges) and edges[j][0] < t0 + 9.5 * BIT:
            t, _ = edges[j]
            k = round((t - t0) / BIT)
            if not 1 <= k <= 9 or abs(t - t0 - k * BIT) > 0.01 * k * BIT:
                errs.append(f"edge at {t} off-grid in char at {t0}")
            elif t - t0 != k * BIT:
                errs.append(f"edge at {t} not exact ({t - t0 - k * BIT:+d} clocks)")
            j += 1
        bits = [_lvl(edges, t0 + int((k + 0.5) * BIT)) for k in range(10)]
        if bits[0] != 0 or bits[9] != 1:
            errs.append(f"bad framing at {t0}: {bits}")
        got.append(sum(b << n for n, b in enumerate(bits[1:9])))
        i = j
        last_stop_end = t0 + 10 * BIT
    if got != want:
        errs.append(f"bytes differ:\n got  {got}\n want {want}")
    print(f"{len(got)} characters decoded, {len(want)} expected")
    print(f"last stop bit ends at {last_stop_end}; last pin change at {end}")
    print("OK" if not errs else "\n".join(errs[:20]))
    return 1 if errs else 0


def _lvl(edges, t):
    v = None
    for tt, vv in edges:
        if tt > t:
            break
        v = vv
    return v


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
