import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import send, dec2
assert send.check([12, 200]) == 0xB9
assert send.bursts([12, 200]) == [(5,1),(1,0),(2,1),(1,1),(3,0),(3,0),(2,0),(4,1),(1,1),(5,0)]
rng = random.Random(5)
bad = 0
for it in range(400):
    msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 15))] for _ in range(rng.randint(1, 4))]
    rate = rng.uniform(0.97, 1.03)
    cap = send.capture(msgs, rate=rate, jitter=2, seed=it, gap=rng.choice([1000, 1300, 5000]),
                       lead=rng.choice([106, 300, 2000]), tail=rng.choice([4, 20, 1000]))
    m, p = dec2.decode(cap)
    if m != msgs or p:
        bad += 1
        print('VALID FAIL', it, rate, p[:3], m, msgs)
print('valid bad', bad)


def damaged(cap, rng):
    cap = list(cap)
    k = rng.randrange(6)
    if k == 0:  # drop a pulse
        ups = [i for i in range(1, len(cap)) if cap[i] & 1 and not cap[i-1] & 1]
        i = rng.choice(ups); j = i
        while cap[j] & 1:
            cap[j] &= ~1; j += 1
    elif k == 1:  # add a pulse somewhere
        i = rng.randrange(len(cap) - 60)
        for j in range(i, i + 50):
            cap[j] |= 1
    elif k == 2:  # cut short
        cap = cap[:rng.randrange(1, len(cap) - 1)]
    elif k == 3:  # rate scale
        r = rng.choice([0.9, 1.1, 0.8, 1.25])
        cap = [cap[min(len(cap)-1, int(i / r))] for i in range(int(len(cap) * r))]
    elif k == 4:  # swap wires
        cap = [((v & 1) << 1) | ((v >> 1) & 1) for v in cap]
    else:  # stretch a run
        i = rng.randrange(1, len(cap))
        cap = cap[:i] + [cap[i]] * rng.randint(5, 300) + cap[i:]
    return k, cap


caught = {}
for it in range(600):
    msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 15))] for _ in range(rng.randint(1, 3))]
    cap = send.capture(msgs, rate=rng.uniform(0.97, 1.03), seed=it)
    k, d = damaged(cap, rng)
    m, p = dec2.decode(d)
    caught.setdefault(k, [0, 0]); caught[k][0] += 1; caught[k][1] += bool(p)
    if not p and m != msgs[:len(m)]:
        print('ACCEPTED WRONG', k, m, msgs)
print('damage (kind: total, rejected)', sorted(caught.items()))
