"""Test sender for f06a (TALLY), written from SPEC.md."""
import random


def check(bs):
    c = 0x5A
    for b in bs:
        c = (((c << 1) | (c >> 7)) & 0xFF) ^ b
    return c


def symbols(msg):
    bs = list(msg) + [check(msg)]
    K = len(bs)
    S = -(-8 * K // 3)
    val = 0
    for b in bs:
        val = (val << 8) | b
    val <<= 3 * S - 8 * K
    return [(val >> (3 * (S - 1 - i))) & 7 for i in range(S)]


def bursts(msg):
    out = [(5, 1)]
    for v in symbols(msg):
        out.append(((v >> 1) + 1, v & 1))
    out.append((5, 0))
    return out


def events(msgs, gap=1000, lead=300, tail=1000, burst_list=None):
    """Nominal edge events: list of (time, wire, level)."""
    ev = []
    t = lead
    for mi, msg in enumerate(msgs):
        bl = burst_list[mi] if burst_list else bursts(msg)
        for bi, (n, d) in enumerate(bl):
            ev.append((t - 100, 1, d))      # DAT set 100 before burst
            for p in range(n):
                ev.append((t, 0, 1))
                ev.append((t + 50, 0, 0))
                t += 100
            t += 200 - 50   # last fall at t-50; next rise 200 after it
        t += -200 + gap
    end = t - gap + tail
    return ev, end


def render(ev, end, rate=1.0, jitter=2, rng=None, dat_initial=0):
    rng = rng or random.Random()
    pts = []
    for (tt, w, lvl) in ev:
        x = int(round(tt * rate)) + (rng.randint(-jitter, jitter) if jitter else 0)
        pts.append((x, w, lvl))
    pts.sort()
    n = int(end * rate) + 1
    out = [0] * n
    level = [0, dat_initial]
    cur = level[0] | (level[1] << 1)
    pos = 0
    for (x, w, lvl) in pts:
        x = max(0, min(n, x))
        for i in range(pos, x):
            out[i] = cur
        pos = max(pos, x)
        level[w] = lvl
        cur = level[0] | (level[1] << 1)
    for i in range(pos, n):
        out[i] = cur
    return out


def capture(msgs, rate=1.0, jitter=2, seed=None, **kw):
    rng = random.Random(seed)
    ev, end = events(msgs, **kw)
    return render(ev, end, rate, jitter, rng)
