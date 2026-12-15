"""Independent UART 8N1 checker for run_handin.py traces (written from TASK.md).
usage: python3 check.py TRACE MSGS.json
Checks: idle mark before the first start, a common Tb in [429.7, 445.2] with
every change inside the character within 2 clocks of k*Tb, data LSB first,
stop mark from 9*Tb for >= 429.7 - 2 clocks, recording ends at mark, and the
decoded bytes equal the messages' bytes in order."""
import json
import sys

TB_MIN, TB_MAX, SLACK = 429.7, 445.2, 2.0


def main(trace, msgsf):
    ch = [(int(a), int(b, 16) >> 8 & 1) for a, b in (l.split() for l in open(trace))]
    end = ch[-1][0] + 1          # runner's last line is not the end; refined below
    edges, last = [], None
    for t, v in ch:
        if v != last:
            edges.append((t, v))
            last = v
    exp = [b for m in json.load(open(msgsf)) for b in m["msg"]]
    errs, got, tbs = [], [], []

    def level(t):
        lv = edges[0][1]
        for e in edges:
            if e[0] <= t:
                lv = e[1]
            else:
                break
        return lv

    i = 0
    if edges[0][1] == 0:         # low out of reset, then raised
        i = 1
    mark_since = edges[i][0]
    i += 1
    while i < len(edges):
        t0, v = edges[i]
        assert v == 0
        if t0 - mark_since < TB_MIN - SLACK:
            errs.append(f"start at {t0}: only {t0 - mark_since} clocks of mark before")
        found = None
        k = 0
        while TB_MIN + k * 0.05 <= TB_MAX:
            tb = TB_MIN + k * 0.05
            k += 1
            # every change up to the start of the stop element (9 Tb, + slack)
            # must sit on a multiple of Tb, and the line must be mark there
            ins = [e for e in edges if t0 < e[0] <= t0 + 9 * tb + SLACK]
            if all(abs((e[0] - t0) - round((e[0] - t0) / tb) * tb) <= SLACK for e in ins) \
                    and level(t0 + 9 * tb + SLACK) == 1:
                found = tb
                break
        if found is None:
            errs.append(f"char at {t0}: no Tb fits")
            break
        tb = found
        tbs.append(tb)
        if level(t0 + tb / 2) != 0:
            errs.append(f"char at {t0}: start element too short")
        bits = [level(t0 + (n + 1.5) * tb) for n in range(8)]
        got.append(sum(b << n for n, b in enumerate(bits)))
        stop0 = t0 + 9 * tb
        j = i + 1
        while j < len(edges) and edges[j][0] < stop0 - SLACK:
            j += 1
        # from stop0 - SLACK, the line must be mark until the next falling edge
        if j < len(edges) and edges[j][1] == 1:
            if edges[j][0] > stop0 + SLACK:
                errs.append(f"char at {t0}: line not mark at 9 Tb")
            j += 1
        elif level(stop0) != 1:
            errs.append(f"char at {t0}: no stop element")
        nxt = edges[j][0] if j < len(edges) else None
        if nxt is not None and nxt - stop0 < TB_MIN - SLACK:
            errs.append(f"char at {t0}: stop element only {nxt - stop0:.1f} clocks")
        mark_since = stop0 - (TB_MIN - SLACK) - 1  # next start may follow at once
        i = j
    if edges[-1][1] != 1:
        errs.append("recording ends at space")
    print(f"{len(got)} chars decoded, {len(exp)} expected; Tb fitted "
          f"{min(tbs) if tbs else '-'}..{max(tbs) if tbs else '-'}; last change at {end - 1}")
    gaps = [b[0] - a[0] for a, b in zip(edges, edges[1:])]
    print("shortest run after setup", min(gaps[1:]), "clocks;",
          "runs not a multiple of 434:", [g for g in gaps[1:] if g % 434][:10])
    if got != exp:
        errs.append(f"data mismatch:\n got  {got}\n want {exp}")
    print("OK" if not errs else "\n".join(errs))
    return 1 if errs else 0


sys.exit(main(*sys.argv[1:]))
