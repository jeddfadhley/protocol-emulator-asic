"""Error-agreement test: mutate valid signals and compare the receiver's
verdict (error / the messages) with the reference decoder in mksig.py.
python3 errtest.py OUTDIR N"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mksig  # noqa: E402

out, N = sys.argv[1], int(sys.argv[2])
TOP = os.path.join(HERE, "..", "..")


def mutate(pulses, rng):
    kind = rng.choice(["shift", "width", "symbol", "gap", "cut", "drop", "extra", "start"])
    p = [list(x) for x in pulses]
    i = rng.randrange(1, len(p))
    if kind == "shift":
        d = rng.choice([-1, 1]) * rng.randint(5, 80)
        p[i][0] += d
        p[i][1] += d
    elif kind == "width":
        p[i][1] = p[i][0] + rng.choice([30, 31, 32, 33, 47, 48, 49, 55])
    elif kind == "symbol":       # move one non-LEAD pulse by exactly 100 (another position)
        d = rng.choice([-100, 100])
        p[i][0] += d
        p[i][1] += d
    elif kind == "gap":          # pull a whole later message closer
        j = i
        d = -rng.randint(1, 2500)
        for q in p[j:]:
            q[0] += d
            q[1] += d
    elif kind == "cut":
        return p[:i], kind
    elif kind == "drop":
        del p[i]
    elif kind == "extra":
        r = p[i][0] + rng.randint(-300, 300)
        p.append([r, r + 40])
        p.sort()
    elif kind == "start":
        p.insert(0, [0, 40])
    # keep pulses non-overlapping and inside the capture
    q = []
    for r, f in p:
        if r < 0 or (q and r <= q[-1][1]):
            continue
        q.append([r, f])
    return q, kind


rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1234)
agree = disagree = 0
for t in range(N):
    msgs = [[rng.randint(0, 31) for _ in range(rng.randint(1, 4))] for _ in range(rng.randint(2, 4))]
    pulses, total, s = mksig.build(msgs, rng)
    pulses, kind = mutate(pulses, rng)
    total = max(total, pulses[-1][1] + 1) if kind != "cut" else pulses[-1][0] + 10
    x = mksig.samples_of(pulses, total)
    if kind == "start":
        x[0] = 1
    try:
        ref = mksig.decode(x)
    except ValueError as e:
        ref = "ERR " + str(e)
    tag = f"e{t}"
    sig = os.path.join(out, f"sig_{tag}.txt")
    with open(sig, "w") as f:
        prev = None
        for c, v in enumerate(x):
            if v != prev:
                f.write(f"{c} {v << 16:x}\n")
                prev = v
        f.write(f"{len(x)} 0\n")
    mj = os.path.join(out, f"msgs_{tag}.json")
    json.dump([{"msg": m, "bits": 5 * len(m)} for m in (ref if isinstance(ref, list) else msgs)],
              open(mj, "w"))
    r = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "f02a", sig, mj],
                       capture_output=True, text=True)
    got = json.loads(r.stdout.split("returned: ", 1)[1].split("\n", 1)[0])
    gerr = bool(got) and isinstance(got[0], dict)
    ok = (gerr if isinstance(ref, str) else got == ref)
    agree += ok
    disagree += not ok
    if not ok or "-v" in sys.argv:
        print(f"{tag} {kind}: ref={ref if isinstance(ref, str) else 'ok'} got={got if gerr else 'msgs'}"
              + ("" if ok else "   <-- DISAGREE"))
print(f"agree {agree} disagree {disagree}")
