"""Decode an SPI mode-0 trace from run_handin.py --trace and check TASK.md's limits.

    python3 check_spi.py MSGS.json TRACE.txt

Written from TASK.md only. Expands the change list to one sample per clock
(20 ns), then: CS# high at clock 0 and between messages, one CS# low window
per message, exactly 8N rising SCK edges per window, MOSI sampled at each rise
(MSB first) equals the message, and the timing limits.
"""
import json
import sys

SCK, MOSI, CS = 8, 9, 10


def expand(path):
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(path) if l.strip()]
    end = ch[-1][0] + 1
    out = []
    for k, (n, v) in enumerate(ch):
        nxt = ch[k + 1][0] if k + 1 < len(ch) else end
        out.extend([v] * (nxt - n))
    return out


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    s = expand(trace_path)
    sck = [(v >> SCK) & 1 for v in s]
    mosi = [(v >> MOSI) & 1 for v in s]
    cs = [(v >> CS) & 1 for v in s]
    errs = []
    if cs[0] != 1:
        errs.append("CS# low at clock 0")
    # CS# windows [fall, rise)
    wins, i = [], 0
    while i < len(cs):
        if cs[i] == 0:
            j = i
            while j < len(cs) and cs[j] == 0:
                j += 1
            wins.append((i, j))
            i = j
        else:
            i += 1
    if len(wins) != len(msgs):
        errs.append(f"{len(wins)} CS# windows for {len(msgs)} messages")
    stats = {"high": [], "low": [], "lead": [], "trail": [], "idle": [], "setup": []}
    for k, (a, b) in enumerate(wins):
        if b >= len(cs):
            errs.append(f"window {k}: CS# never rises")
        if sck[a] or (b < len(cs) and sck[b]) or sck[a - 1] or sck[b - 1]:
            errs.append(f"window {k}: SCK high at a CS# edge")
        if k:
            stats["idle"].append(a - wins[k - 1][1])
        edges = [t for t in range(a + 1, b) if sck[t] != sck[t - 1]]
        rises = [t for t in edges if sck[t]]
        bits = []
        for t in rises:
            bits.append(mosi[t])
            # setup: MOSI unchanged in the 13 clocks before the rise (samples t-13..t)
            last_change = max([u for u in range(a, t + 1) if mosi[u] != mosi[u - 1]] or [a - 10**9])
            stats["setup"].append(t - last_change)
        # hold: no MOSI change while SCK high (a change on the falling clock is fine)
        for t in range(a + 1, b):
            if sck[t] and sck[t - 1] and mosi[t] != mosi[t - 1]:
                errs.append(f"window {k}: MOSI changed while SCK high at {t}")
        if edges:
            stats["lead"].append(edges[0] - a)
            stats["trail"].append(b - edges[-1])
            if sck[edges[-1]]:
                errs.append(f"window {k}: last SCK edge is a rise")
        # pulse widths inside the window
        for x, y in zip(edges, edges[1:]):
            stats["high" if sck[x] else "low"].append(y - x)
        want = msgs[k] if k < len(msgs) else []
        got = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - len(bits) % 8, 8)]
        if len(rises) != 8 * len(want):
            errs.append(f"window {k}: {len(rises)} rising edges, want {8 * len(want)}")
        if got != want:
            errs.append(f"window {k}: decoded {got[:8]}... != {want[:8]}...")
    lim = {"high": 25, "low": 25, "lead": 25, "trail": 25, "idle": 25, "setup": 13}
    for key, v in stats.items():
        if v:
            m = min(v)
            print(f"{key:6s} min {m:4d} clocks  max {max(v):6d}  (limit >= {lim[key]})")
            if m < lim[key]:
                errs.append(f"{key} {m} clocks < {lim[key]}")
    rate = stats["high"] and stats["low"] and 1e3 / (20 * (min(stats["high"]) + min(stats["low"])))
    print(f"SCK max {rate:.4f} MHz; {len(wins)} transfers; {len(s)} clocks")
    for e in errs[:20]:
        print("ERROR", e)
    print("OK" if not errs else f"FAIL ({len(errs)} errors)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
