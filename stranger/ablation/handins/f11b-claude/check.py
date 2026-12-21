"""Strict decoder of a run_tx.py trace, written from TASK.md.
    check.py MSGS.json TRACE.txt SETUP_END [--exact]
--exact also demands every interval to be exactly k * 100 clocks."""
import json
import sys


def crc(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x31) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


assert crc(b"123456789") == 0xF7 and crc([1, 0xA7]) == 0x1E


def edges_of(changes, start):
    """changes: [(clock, value)] -> level at `start`, [(t - start, wire, level)]."""
    init = lv = None
    out = []
    for t, v in changes:
        v &= 3
        if t <= start:
            lv = init = v
            continue
        for w in (0, 1):
            if (v ^ lv) >> w & 1:
                out.append((t - start, w, v >> w & 1))
        lv = v
    return init, out


def decode(init, E, exact=None):
    assert init == 3, "not idle at sample 0"
    msgs, i, last = [], 0, None
    while i < len(E):
        ann = E[i:i + 4]
        assert [e[1:] for e in ann] == [(0, 0), (1, 0), (0, 1), (1, 1)], ("announce", ann)
        t = [e[0] for e in ann]
        assert last is None or t[0] - last >= 1000, ("gap", t[0] - last)
        S = t[3] - t[0]
        assert 570 <= S <= 1870

        def units(d):
            k = [k for k in range(1, 9) if abs(48 * d - 4 * k * S) <= S]
            assert len(k) == 1, ("units", d)
            assert not exact or d == k[0] * exact, ("not exact", d)
            return k[0]
        assert all(units(t[j + 1] - t[j]) == 4 for j in range(3))
        i += 4
        prev, bits, cells, K = t[3], [], 0, None
        while K is None or cells < K:
            assert i + 2 <= len(E), "cut off"
            a, b = E[i:i + 2]
            i += 2
            assert units(a[0] - prev) == 6 and a[1] != b[1], ("cell", a, b)
            L = units(b[0] - a[0])
            assert 1 <= L <= 4
            v = 4 * a[1] + L - 1
            bits += [v >> 2 & 1, v >> 1 & 1, v & 1]
            prev, last = a[0], b[0]
            cells += 1
            if cells == 2:
                N = int("".join(map(str, bits[:4])), 2)
                K = (12 + 8 * N + 2) // 3
                K += K & 1
        s = "".join(map(str, bits))
        by = [int(s[4 + 8 * k:12 + 8 * k], 2) for k in range(N + 1)]
        assert by[N] == crc([N] + by[:N]), "crc"
        assert "1" not in s[12 + 8 * N:], "padding"
        msgs.append({"data": by[:N]})
    return msgs


if __name__ == "__main__":
    want = [m["msg"] for m in json.load(open(sys.argv[1]))]
    ch = [(int(a), int(b, 16)) for a, b in (ln.split() for ln in open(sys.argv[2]))]
    init, E = edges_of(ch, int(sys.argv[3]))
    if want and want[0] == {"data": [167]}:     # TASK.md's example, edge by edge
        ex = ("0A 400B 800A 1200B 1800A 1900B 2400B 2700A 3000B 3100A 3600B 4000A "
              "4200A 4300B 4800B 5200A 5400B 5500A 6000A 6100B").split()
        got = [f"{t - E[0][0]}{'AB'[w]}" for t, w, _ in E[:20]]
        assert got == ex, got
        print("first message equals TASK.md's example edge for edge")
    got = decode(init, E, 100 if "--exact" in sys.argv else None)
    assert got == want, (got, want)
    print(f"OK: {len(got)} messages, {len(E)} edges, no error")
