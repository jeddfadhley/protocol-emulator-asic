"""Sender for f03a (RUNTRIT) written from SPEC.md, plus tests of dec2.py.
    python3 stranger/f03/f03a/test_send.py
"""
import importlib.util
import os
import random

_s = importlib.util.spec_from_file_location("dec2", os.path.join(os.path.dirname(__file__), "dec2.py"))
dec = importlib.util.module_from_spec(_s)
_s.loader.exec_module(dec)

W = {0: 50, 1: 80, 2: 110}


def crc8(data):
    c = 0
    for d in data:
        c ^= d
        for _ in range(8):
            c = ((c << 1) ^ 7) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def trits_of(msg, crc_xor=0):
    data = list(msg) + [crc8(msg) ^ crc_xor]
    bits = [(b >> (7 - i)) & 1 for b in data for i in range(8)]
    while len(bits) % 3:
        bits.append(0)
    t = []
    for i in range(0, len(bits), 3):
        v = 4 * bits[i] + 2 * bits[i + 1] + bits[i + 2]
        t += [v // 3, v % 3]
    return t


def runs_of(msgs, rng=None, gap=1000, lead=300, tail=1000, trit_lists=None):
    """Return nominal runs [(level, len)] starting with idle low."""
    runs = [(0, lead)]
    tl = trit_lists or [trits_of(m) for m in msgs]
    for k, t in enumerate(tl):
        runs.append((1, 200))
        lvl = 0
        for x in t:
            runs.append((lvl, W[x]))
            lvl ^= 1
        g = gap if rng is None else rng.randint(500, 1500)
        runs.append((0, g if k < len(tl) - 1 else tail))
    return runs


def render(runs, rng=None, rate=1.0, jitter=0):
    """Edges at cumulative nominal times x rate, each moved by +-jitter."""
    out = []
    t = 0.0
    prev = 0
    for k, (lvl, n) in enumerate(runs):
        t += n * rate
        e = round(t)
        if rng and jitter and k < len(runs) - 1:
            e += rng.randint(-jitter, jitter)
        e = max(e, prev + 1)
        out += [lvl] * (e - prev)
        prev = e
    return out


def rand_msg(rng):
    return [rng.randrange(256) for _ in range(rng.randint(1, 15))]


def main():
    fails = 0

    def check(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    assert crc8([0xA5]) == 0x72 and crc8([0x12, 0xAB]) == 0x25
    check("example trits", trits_of([165]) == [1, 2, 0, 1, 0, 2, 2, 1, 0, 1, 0, 0])
    s = render(runs_of([[165]]))
    check("example", dec.decode(s) == ([[165]], []))
    check("empty", dec.decode([]) == ([], []))
    check("idle", dec.decode([0] * 1000) == ([], []))
    check("first high", dec.decode([1] * 10 + [0] * 10)[1] != [])

    rng = random.Random(7)
    # valid captures, timing anywhere inside tolerance
    for it in range(3000):
        msgs = [rand_msg(rng) for _ in range(rng.randint(1, 4))]
        rate = rng.uniform(0.97, 1.03)
        s = render(runs_of(msgs, rng, lead=rng.randint(1, 500), tail=rng.randint(450, 900)), rng, rate, 2)
        m, p = dec.decode(s)
        if (m, p) != (msgs, []):
            check(f"valid {it} {msgs} {p}", False)
            break
    # extra bits on other wires ignored? (only wire 0 exists; we mask)
    # boundary: windows
    for n, ok in ((41, 0), (42, 1), (58, 1), (59, 0), (69, 0), (70, 1), (90, 1), (91, 0),
                  (97, 0), (98, 1), (122, 1), (123, 0)):
        t = trits_of([0])  # starts with trit 0 low run
        runs = runs_of(None, trit_lists=[t])
        # replace a trit-0 run (index 2 = first trit low run) with length n
        runs[2] = (runs[2][0], n)
        m, p = dec.decode(render(runs))
        # changing class breaks CRC/pair unless it's still trit 0 class
        expect_ok = ok and 42 <= n <= 58
        check(f"window {n}", (p == []) == expect_ok)
        if not ok:
            check(f"window {n} timing msg", p and "timing" in p[0])
    for n, ok in ((179, 0), (180, 1), (220, 1), (221, 0)):
        runs = runs_of([[1, 2]])
        runs[1] = (1, n)
        check(f"start {n}", (dec.decode(render(runs))[1] == []) == bool(ok))
    # gap: 399 low in frame -> error; 400 ok
    for g, ok in ((399, 0), (400, 1)):
        runs = runs_of([[1], [2]])
        idx = [k for k, r in enumerate(runs) if r == (0, 1000)][0]
        runs[idx] = (0, g)
        check(f"gap {g}", (dec.decode(render(runs))[1] == []) == bool(ok))
    # final low < 400: cut off
    runs = runs_of([[1]], tail=399)
    check("tail 399", dec.decode(render(runs))[1] != [])
    check("tail 400", dec.decode(render(runs_of([[1]], tail=400)))[1] == [])
    # capture cut short anywhere -> error (unless cut inside final idle >= 400)
    base = render(runs_of([[1, 2, 3]]))
    end_frame = len(base) - 1000
    for cut in range(1, len(base)):
        p = dec.decode(base[:cut])[1]
        if cut <= 300:
            exp = True
        else:
            exp = cut >= end_frame + 400
        if (p == []) != exp:
            check(f"cut {cut} {p}", False)
            break
    # bad CRC
    check("crc", dec.decode(render(runs_of(None, trit_lists=[trits_of([5], 1)])))[1] != [])
    # pair (2,2)
    t = trits_of([5])
    t[0:2] = [2, 2]
    check("pair22", "(2,2)" in str(dec.decode(render(runs_of(None, trit_lists=[t])))[1]))
    # length: 16 bytes message (17 with crc) -> error; 0 bytes -> error
    check("16 bytes", dec.decode(render(runs_of(None, trit_lists=[trits_of([1] * 16)])))[1] != [])
    check("0 bytes", dec.decode(render(runs_of(None, trit_lists=[trits_of([])])))[1] != [])
    check("15 bytes", dec.decode(render(runs_of([[9] * 15])))[0] == [[9] * 15])
    check("no trits", dec.decode(render(runs_of(None, trit_lists=[[]])))[1] != [])
    # extra trit pair (padding grows to 3+ bits / nonzero)
    check("extra pair", dec.decode(render(runs_of(None, trit_lists=[trits_of([7]) + [0, 0]])))[1] != [])
    # random damage: drop/add pulse, stretch run -- must never raise
    for it in range(2000):
        msgs = [rand_msg(rng) for _ in range(rng.randint(1, 3))]
        runs = runs_of(msgs, rng)
        k = rng.randrange(1, len(runs) - 1)
        op = rng.randrange(4)
        if op == 0:
            runs[k:k + 2] = [(runs[k + 1][0], runs[k][1] + runs[k + 1][1])]
        elif op == 1:
            runs[k:k + 1] = [(runs[k][0], 20), (runs[k][0] ^ 1, 10), (runs[k][0], max(1, runs[k][1] - 30))]
        elif op == 2:
            runs[k] = (runs[k][0], int(runs[k][1] * 1.4))
        s = render(runs)
        if op == 3:
            s = [x ^ 1 for x in s]
        m, p = dec.decode(s)
        if p == [] and m == msgs and op != 2:
            check(f"damage {it} op {op} undetected", False)
    # rate scaled out of tolerance
    s = render(runs_of([[0, 0, 0]]), rate=1.25)
    check("rate 1.25", dec.decode(s)[1] != [])
    # other wire bits ignored
    s = [x | 2 for x in render(runs_of([[3]]))]
    check("bit1 ignored", dec.decode(s) == ([[3]], []))
    print("f03a tests:", "ALL OK" if not fails else f"{fails} FAILED")


if __name__ == "__main__":
    main()
