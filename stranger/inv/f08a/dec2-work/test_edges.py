from test_sender import dec, masks_for


def build(evs, n):
    out = [0] * n
    lvl = 0
    pos = 0
    for i, b in sorted(evs):
        for j in range(pos, i):
            out[j] = lvl
        pos = i
        lvl ^= b
    for j in range(pos, n):
        out[j] = lvl
    return out


ms = masks_for([1234, 7])


def msg(t0, step=50, skew=None):
    evs = []
    for j, m in enumerate(ms):
        t = t0 + j * step
        for k in range(4):
            if m >> k & 1:
                evs.append((t + (skew(j, k) if skew else 0), 1 << k))
    return evs


for step in (41, 42, 58, 59):
    print('step', step, dec.decode(build(msg(1, step), 1 + 11 * step + 300)))
for tail in (249, 250):
    print('tail', tail, dec.decode(build(msg(1), 1 + 550 + tail)))
for sp in (12, 13):
    print('spread', sp, dec.decode(build(msg(1, skew=lambda j, k: sp if (j == 1 and k == 3) else 0), 900)))
for g in (249, 250):
    e = msg(1) + msg(551 + g)
    print('gap', g, dec.decode(build(e, 551 + g + 550 + 300)))
