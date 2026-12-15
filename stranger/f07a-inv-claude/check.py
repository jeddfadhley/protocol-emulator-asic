"""My own strict TRITOGGLE receiver, written from TASK.md, plus sender-side
timing checks. Usage: python3 check.py MSGS.json TRACE.txt SETUP_END
(SETUP_END: the clock at which setup() returned; the capture starts there)."""
import json
import sys


def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x31) if c & 0x80 else (c << 1)
            c &= 0xFF
    return c


def edges_from_trace(path, start):
    ch = []
    for line in open(path):
        n, v = line.split()
        ch.append((int(n), int(v, 16) & 3))
    # level at capture start
    lvl = 0
    for n, v in ch:
        if n <= start:
            lvl = v
    first = lvl
    edges = []
    for n, v in ch:
        if n <= start:
            continue
        t = n - start
        for w in (0, 1):
            if (v ^ lvl) >> w & 1:
                edges.append((t, w))
        lvl = v
    return first, lvl, sorted(edges)


def decode(first, last, edges, errs, warns):
    if first != 0 or last != 0:
        errs.append(f"error 1: first {first} last {last}")
    ev = []
    i = 0
    while i < len(edges):
        t, w = edges[i]
        if i + 1 < len(edges) and edges[i + 1][1] != w and edges[i + 1][0] - t <= 20:
            ev.append((t, 2, edges[i + 1][0] - t))
            i += 2
        else:
            ev.append((t, w, 0))
            i += 1
    for t, k, sk in ev:
        if sk:
            warns.append(f"B skew {sk} at {t}")
    frames, cur = [], []
    for j, e in enumerate(ev):
        if j:
            d = e[0] - ev[j - 1][0]
            if d < 40:
                errs.append(f"error 2: d={d} at {e[0]}")
            if 200 < d < 500:
                errs.append(f"error 3: gap {d} at {e[0]}")
            if d > 200:
                frames.append(cur)
                cur = []
                if not 1000 <= d <= 2000:
                    warns.append(f"sender: silence {d} not in 1000..2000 at {e[0]}")
            elif not 60 <= d <= 150:
                warns.append(f"sender: spacing {d} not in 60..150 at {e[0]}")
        cur.append(e)
    if cur:
        frames.append(cur)
    out = []
    lv = [0, 0]
    for fr in frames:
        trits = [k for _, k, _ in fr]
        end = None
        for p in range(0, len(trits) - 1, 2):
            if trits[p] == 2 and trits[p + 1] == 2:
                end = p
                break
        if end is None:
            errs.append("error 4: no end mark")
            for k in trits:
                if k in (0, 2): lv[0] ^= 1
                if k in (1, 2): lv[1] ^= 1
            continue
        for k in trits[:end + 2]:
            if k in (0, 2): lv[0] ^= 1
            if k in (1, 2): lv[1] ^= 1
        rest = trits[end + 2:]
        want = {(0, 0): None, (1, 0): 0, (0, 1): 1, (1, 1): 2}[tuple(lv)]
        if want is None:
            if rest:
                errs.append("error 5: events after end mark at L=(0,0)")
        elif rest != [want]:
            errs.append(f"error 5: homing {rest} want {want}")
        for k in rest:
            if k in (0, 2): lv[0] ^= 1
            if k in (1, 2): lv[1] ^= 1
        bits = []
        for p in range(0, end, 2):
            a, b = trits[p], trits[p + 1]
            v = 3 * a + b
            if v > 7:
                errs.append("bad pair")
            bits += [v >> 2 & 1, v >> 1 & 1, v & 1]
        m, r = len(bits) // 8, len(bits) % 8
        if r > 2 or m < 2 or m > 17:
            errs.append(f"error 6: m={m} r={r}")
            continue
        if any(bits[8 * m:]):
            errs.append("error 7")
            continue
        by = [int("".join(map(str, bits[8 * i:8 * i + 8])), 2) for i in range(m)]
        if crc8(by[:-1]) != by[-1]:
            errs.append(f"error 8: {by}")
            continue
        out.append(by[:-1])
    return out, ev


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    first, last, edges = edges_from_trace(sys.argv[2], int(sys.argv[3]))
    errs, warns = [], []
    got, ev = decode(first, last, edges, errs, warns)
    print(f"{len(edges)} edges, {len(ev)} events, {len(got)} frames decoded")
    for e in errs[:20]:
        print("ERR", e)
    for w in warns[:20]:
        print("WARN", w)
    ok = got == msgs and not errs
    print("MATCH" if ok else f"MISMATCH\n got {got}\nwant {msgs}")
    return 0 if ok and not warns else 1


if __name__ == "__main__":
    sys.exit(main())
