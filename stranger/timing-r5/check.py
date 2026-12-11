"""Independent checker: make random messages, run the hand-in with the kit's
runner, decode pin 8 from the trace, compare every run length exactly."""
import json, os, random, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")


def gen(rng):
    msgs, total = [], 0
    while True:
        n = rng.choice([1, 3, rng.randrange(1, 82, 2), 81])
        mode = rng.random()

        def val():
            if mode < 0.2:
                return rng.choice([50, 51, 52, 53, 54, 65535, 65534])
            if mode < 0.7:
                return rng.randint(50, 600)
            if mode < 0.9:
                return rng.randint(50, 3000)
            return rng.randint(50, 65535)
        if total and rng.random() < 0.1:
            break
        d = [val() for _ in range(n)]
        g = val()
        t = sum(d) + g
        if total + t > 300_000:
            break
        msgs.append({"durations": d, "gap": g})
        total += t
    return msgs or [{"durations": [9000, 2250, 562], "gap": 9500}]


def check(msgs, tag):
    path = os.path.join(TOP, ".tmp", f"m_{tag}.json")
    tr = os.path.join(TOP, ".tmp", f"t_{tag}.txt")
    if REUSE:
        msgs = [it["msg"] for it in json.load(open(path))]
        clocks = None
    else:
        json.dump([{"msg": m, "bits": 16 * (len(m["durations"]) + 1)} for m in msgs], open(path, "w"))
        out = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_handin.py"), "timing",
                              path, "--trace", tr], capture_output=True, text=True)
        print(out.stdout.strip().splitlines()[-1])
        if "host rule: OK" not in out.stdout:
            print(out.stdout, out.stderr)
            return False
        clocks = int([l for l in out.stdout.splitlines() if " clocks," in l][0].split()[0])
    ch = [(int(a), int(b, 16) >> 8 & 1) for a, b in (l.split() for l in open(tr))]
    edges, lvl = [], 0
    for t, v in ch:
        if v != lvl:
            edges.append((t, v))
            lvl = v
    exp = []
    for m in msgs:
        exp += m["durations"] + [m["gap"]]
    exp = exp[:-1]                         # the last gap is not timed
    runs = [(edges[i + 1][0] - edges[i][0], edges[i][1]) for i in range(len(edges) - 1)]
    ok = len(edges) == len(exp) + 1 and edges[0][1] == 1 and lvl == 0 and ch[0][1] == 0
    ok = ok and all(r == (e * 50, 1 - i % 2) for i, (r, e) in enumerate(zip(runs, exp)))
    print(tag, len(msgs), "msgs", len(exp), "runs", len(edges), "edges", clocks, "clocks",
          "last edge", edges[-1][0] if edges else None, "OK" if ok else "FAIL")
    if not ok:
        for i, (r, e) in enumerate(zip(runs, exp)):
            if r != (e * 50, 1 - i % 2):
                print(" first mismatch", i, r, e)
                break
    return ok


REUSE = "--reuse" in sys.argv   # decode the saved .tmp traces again, no rerun
if REUSE:
    sys.argv.remove("--reuse")

if __name__ == "__main__":
    allok = check([{"durations": [9000, 2250, 562], "gap": 9500}], "nec")
    for s in range(int(sys.argv[1]) if len(sys.argv) > 1 else 4):
        allok &= check(gen(random.Random(s)), f"r{s}")
    print("ALL OK" if allok else "SOME FAILED")
