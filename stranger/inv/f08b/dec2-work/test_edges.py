from test_sender import dec, nibbles


def build(pulses, dedges, n):
    """pulses: list of (r, f); dedges: list of (idx, newD) setting D bits (3 bits)."""
    ev = []
    for r, f in pulses:
        ev.append((r, 0, 1))
        ev.append((f, 0, 0))
    for i, d in dedges:
        ev.append((i, 1, d))
    ev.sort()
    out = [0] * n
    lvl = 0
    pos = 0
    for i, kind, v in ev:
        for j in range(pos, i):
            out[j] = lvl
        pos = i
        if kind == 0:
            lvl = (lvl & ~1) | v
        else:
            lvl = (lvl & 1) | (v << 1)
    for j in range(pos, n):
        out[j] = lvl
    return out


def msg(r0, short=40, long=80, low=60, setup=30, hold=30, nibs=None):
    nibs = nibs or nibbles([60, 167])
    pulses, de = [], []
    r = r0
    for j, nb in enumerate(nibs):
        de.append((r - setup, nb & 7))
        f = r + (long if nb & 8 else short)
        pulses.append((r, f))
        r = f + low
    de.append((f + hold, 0))
    return pulses, de, f


def run(name, **kw):
    tail = kw.pop("tail", 300)
    p, d, f = msg(100, **kw)
    print(name, dec.decode(build(p, d, f + tail)))


for s in (32, 33, 47, 48):
    run("short %d" % s, short=s)
for l in (70, 71, 89, 90):
    run("long %d" % l, long=l)
for lo in (51, 52, 68, 69):
    run("low %d" % lo, low=lo)
for su in (12, 13):
    run("setup %d" % su, setup=su)
for h in (12, 13):
    run("hold %d" % h, hold=h)
for t in (249, 250):
    run("tail %d" % t, tail=t)
for g in (249, 250):
    p1, d1, f1 = msg(100)
    p2, d2, f2 = msg(f1 + g)
    print("gap", g, dec.decode(build(p1 + p2, d1 + d2, f2 + 300)))
