"""Hand-built malformed TESSERA-1 frames: each must give a problem and no message."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import send_test as st  # noqa: E402

d = st.d
CW = {cw: (h, g) for cw, h, g in st.TABLE}


def syms_of(bits, pad="0"):
    out, cur = [], ""
    for b in bits:
        cur += b
        if cur in CW:
            out.append(CW[cur])
            cur = ""
    while cur:
        cur += pad
        if cur in CW:
            out.append(CW[cur])
            cur = ""
    return out


def render_syms(syms, lead=1500, tail=1500):
    s = [0] * lead + [1] * 250 + [0] * 50
    for h, g in syms:
        s += [1] * (50 * h) + [0] * (50 * g)
    return s + [1] * 200 + [0] * tail


def bits_of(c, data, L=None):
    b = format(c, "04b") + format(len(data) if L is None else L, "04b")
    b += "".join(format(x, "08b") for x in data)
    return b + format(st.crc(b), "012b")


def bad(syms, why):
    r = d.decode(render_syms(syms))
    assert r[1] and not r[0], (why, r)
    print("ok", why, "->", r[1])


good = bits_of(3, [165])
assert d.decode(render_syms(syms_of(good))) == ([{"chan": 3, "data": [165]}], [])
bad(syms_of(bits_of(1, [0] * 15, L=15)), "L = 15")
bad(syms_of(good, pad="1"), "pad bit 1")
bad(syms_of(good) + [(1, 1)], "extra symbol")
bad(syms_of(good[:-1] + ("0" if good[-1] == "1" else "1")), "crc")
bad(syms_of(good)[:5], "fewer than R")
bad([], "fewer than 8 bits")
# a frame whose bits end exactly on a codeword boundary but sender adds a pad: check exact R
for n in range(15):
    b = bits_of(5, list(range(n)))
    assert d.decode(render_syms(syms_of(b)))[1] == [], n
# duration rule: all symbol runs at the high edge of their windows
s = [0] * 1500 + [1] * 268 + [0] * 60
for h, g in syms_of(good):
    s += [1] * (50 * h + 8 + 2 * h) + [0] * (50 * g + 8 + 2 * g)
s += [1] * 216 + [0] * 1500
print("all-max windows:", d.decode(s))
# low after END short then another frame
s = render_syms(syms_of(good), tail=999)[:-999] + [0] * 999 + render_syms(syms_of(good), lead=0)
print("short gap:", d.decode(s))
