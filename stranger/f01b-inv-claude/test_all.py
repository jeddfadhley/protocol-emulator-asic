"""Runs the hand-in through stranger/kit/run_receive.py on many signals and
compares with the spec decoder in gen_signal.py.

    python3 stranger/f01b/test_all.py [random|bounds|all] [--slow N]
"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import gen_signal as g  # noqa: E402

TMP = os.path.join(TOP, ".tmp", "f01b")


def run(sig_dir, slow=0):
    cmd = [sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "f01b",
           os.path.join(sig_dir, "SIGNAL.txt"), os.path.join(sig_dir, "MSGS.json")]
    if slow:
        cmd += ["--slow", str(slow)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = p.stdout
    got = None
    for ln in out.splitlines():
        if ln.startswith("returned:"):
            got = json.loads(ln[len("returned:"):])
    rules = [ln for ln in out.splitlines() if ln.startswith("rules") or ln.startswith("host")]
    return got, rules, out + p.stderr


def check(name, sig_dir, slow=0):
    want = g.decode(g.read_samples(os.path.join(sig_dir, "SIGNAL.txt")))
    got, rules, out = run(sig_dir, slow)
    if isinstance(want, str):
        ok = isinstance(got, list) and len(got) == 1 and isinstance(got[0], str) and got[0].startswith("error")
    else:
        ok = got == want
    ok = ok and any("rules: OK" in r for r in rules)
    print(f"{'PASS' if ok else 'FAIL'} {name}: want {str(want)[:60]} got {str(got)[:60]} {rules}")
    if not ok:
        print(out)
    return ok


def random_tests(slow):
    res = []
    cases = [(s, r) for s in range(1, 7) for r in (0.97, 1.03, None)]
    for seed, rate in cases:
        d = os.path.join(TMP, f"r{seed}_{rate}")
        args = [sys.executable, os.path.join(HERE, "gen_signal.py"), d, "--seed", str(seed),
                "--gapmax", "12" if seed % 2 else "40"]
        if rate:
            args += ["--rate", str(rate)]
        subprocess.run(args, check=True, capture_output=True)
        res.append(check(f"random seed {seed} rate {rate}", d, slow))
    # 16 messages of 8 words (largest W), fastest and slowest rate
    for rate in (0.97, 1.03):
        d = os.path.join(TMP, f"big_{rate}")
        subprocess.run([sys.executable, os.path.join(HERE, "gen_signal.py"), d, "--n", "16",
                        "--words", "8", "--rate", str(rate), "--gapmax", "10.01"], check=True,
                       capture_output=True)
        res.append(check(f"16 x 8 words rate {rate}", d, slow))
    return res


def bounds_tests(slow):
    """One frame ([0x1234, 0xBEEF]) in samples; replace one run's length."""
    msg = [0x1234, 0xBEEF]
    base = [u * 20 for u in g.frame_runs(msg, 12)]
    second = [u * 20 for u in g.frame_runs([7], 12)]
    res = []
    # positions: 0 START r1 (L), 2 START r3 (S), 4 first data r1, 5 r2, 6 r3, 7 r4,
    # len-4.. END runs, len-1 the gap
    nb = len(base)
    s_pos = [i for i, u in enumerate(base[:nb - 4]) if u == 40]
    l_pos = [i for i, u in enumerate(base[:nb - 4]) if u == 60]
    rng = random.Random(5)
    plan = []
    for pos in rng.sample(s_pos, 6) + [nb - 4, nb - 3]:
        plan += [(pos, v) for v in (32, 33, 47, 48)]
    for pos in rng.sample(l_pos, 6) + [nb - 2, 0, 1]:
        plan += [(pos, v) for v in (52, 53, 67, 68)]
    plan += [(nb - 1, v) for v in (158, 159, 160, 161)]
    for pos, v in plan:
        runs = list(base)
        runs[pos] = v
        runs += second              # a second frame after the gap
        d = os.path.join(TMP, f"b{pos}_{v}")
        os.makedirs(d, exist_ok=True)
        idx, t = [], 300
        for r in runs:
            idx.append(t)
            t += r
        g.write_signal(os.path.join(d, "SIGNAL.txt"), idx, t + 400)
        json.dump([{"msg": msg, "bits": 32}, {"msg": [7], "bits": 16}],
                  open(os.path.join(d, "MSGS.json"), "w"))
        res.append(check(f"run {pos} = {v}", d, slow))
    return res


def error_tests(slow):
    res = []

    def put(name, idx, end, first=1):
        d = os.path.join(TMP, "e_" + name)
        os.makedirs(d, exist_ok=True)
        g.write_signal(os.path.join(d, "SIGNAL.txt"), idx, end) if first else None
        if not first:       # run 0 low: write by hand
            lines = ["0 0", "100 10000"] + [f"{i} {(k % 2) << 16:x}" for k, i in enumerate(idx)] \
                + [f"{end} 10000"]
            open(os.path.join(d, "SIGNAL.txt"), "w").write("\n".join(lines) + "\n")
        json.dump([{"msg": [1], "bits": 16}], open(os.path.join(d, "MSGS.json"), "w"))
        res.append(check(name, d, slow))

    def build(runs, t=300):
        idx = []
        for r in runs:
            idx.append(t)
            t += r
        return idx, t

    good = [u * 20 for u in g.frame_runs([0x1234], 12)]
    bad = list(good)
    bad[4:8] = [60, 40, 60, 40] if bad[4:8] != [60, 40, 60, 40] else [60, 40, 40, 60]
    put("crc", *build(bad + good))
    put("nine_words", *build([u * 20 for u in g.frame_runs(list(range(9)), 12)]))
    nostart = list(good)
    nostart[0:4] = [60, 40, 40, 60]
    put("no_start", *build(nostart))
    idx, t = build(good + good[:50])
    put("cut_off2", idx, t)
    put("empty", [], 5000)
    idx, t = build(good)
    put("run0_low", idx, t, first=0)
    return res


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    slow = int(sys.argv[sys.argv.index("--slow") + 1]) if "--slow" in sys.argv else 0
    res = []
    if what in ("random", "all"):
        res += random_tests(slow)
    if what in ("errors", "all"):
        res += error_tests(slow)
    if what in ("bounds", "all"):
        res += bounds_tests(slow)
    print(f"{sum(res)} of {len(res)} passed")
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
