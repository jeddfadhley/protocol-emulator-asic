"""Rebuild deterministic tests. Run in this directory."""
import json
import random

from peer import check, digits, request


def entry(tag, data, plan):
    # Choose damage cases where extending the last run by one class
    # changes C without repeating the preceding class.
    for i in range(256):
        msg = dict(tag=tag, data=[*data[:-1], (data[-1] + i) % 256])
        for a, mode in enumerate(plan):
            if mode.get("noise"):
                runs = request(msg, a)
                if runs[-1] == 340 or runs[-1] + 60 == runs[-2]:
                    break
        else:
            return dict(msg=msg, bits=8*len(data)+4, plan=plan)
    raise ValueError(plan)


def save(path, entries):
    with open(path, "w") as f:
        f.write('{"msgs":[\n' + ',\n'.join(map(json.dumps, entries)) + '\n]}\n')


early = dict(gap=1000, rate=0.975, jitter=5)
late = dict(gap=5000, rate=1.025, jitter=-5)
no1 = dict(early, noise=60)
no2 = dict(late, noise=80)
quiet = dict(silent=True)
nom = dict(gap=2500)
cases = [
    entry(9, [200, 7], [nom]),
    entry(9, [200, 7], [quiet, early]),
    entry(0, [0], [late]),
    entry(15, [255]*7, [quiet, quiet, late]),
    entry(2, [1, 2, 3], [no2, no1, no2]),
    entry(3, [0]*4, [no1, late]),
    entry(5, [25]*5, [quiet, no2, quiet]),
    entry(8, [99]*6, [no1, quiet, early]),
    entry(4, [0], [quiet]*3),
    entry(6, [0]*7, [quiet]*3),
    entry(10, [19, 75], [quiet, quiet, no1]),
    entry(11, [13], [dict(gap=5000, offsets=[35]+[20,-20]*5)]),
    entry(12, [99], [dict(gap=1000, offsets=[-35]+[-20,20]*5)]),
    entry(7, [66], [dict(gap=1000, noise=40, offsets=[35,20,-20,20,-20]),
                     dict(gap=5000, noise=80, offsets=[-35,-20,20,-20,20]), nom]),
    entry(13, [1, 2, 4, 8, 16, 32, 64], [dict(gap=1777, rate=1.025, jitter=5)]),
    entry(14, [4, 3, 2, 1], [dict(gap=4999, rate=0.975, jitter=-5)]),
]
save("test.json", cases)

# Additional receiver probes outside the judge's wire limits.
invalid = [
    [dict(gap=969), dict(gap=5201), dict(gap=970)],
    [dict(gap=5200)],
    [dict(nom, wrong=1), dict(nom, corrupt=1), dict(nom, short=True)],
    [dict(nom, extra=True), dict(nom, offsets=[66]+[0]*10), early],
    [dict(nom, offsets=[-65]+[30,-30]*5)],
    [dict(nom, offsets=[65]+[-30,30]*5)],
    [dict(nom, offsets=[0]*10+[31]), dict(nom, offsets=[0]*10+[-31]), late],
    [no2, quiet, dict(gap=5200, noise=80)],
    [quiet, no1, dict(gap=969, noise=80)],
    [quiet, quiet, dict(gap=5201, noise=80)],
    [no1, no1, dict(nom, noise=60, offsets=[0,0,0,0,31])],
]
save("probes.json", [entry(i, [13, 37, 92], p) for i, p in enumerate(invalid)])

# Exercise rare check values and non-extreme reply timing.
rng = random.Random(127)
targets = {("C", 0), ("C", 1), ("C", 1019), ("C", 1020),
           ("R", 0), ("R", 1), ("R", 249), ("R", 250)}
special = []
while targets:
    data = [rng.randrange(256) for _ in range(rng.randint(1, 7))]
    tag = rng.randrange(16)
    c = check([0]+digits(tag, 2)+[d for b in data for d in digits(b, 4)])
    r = check(digits(sum(data), 6), c, 251)
    hits = {("C", c), ("R", r)} & targets
    if hits:
        targets -= hits
        special.append(entry(tag, data, [dict(gap=rng.randint(1000, 5000),
                                              rate=rng.uniform(0.975, 1.025),
                                              jitter=rng.randint(-5, 5))]))
save("checks.json", special)
