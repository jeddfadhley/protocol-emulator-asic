"""Runs many generated signals through stranger/kit (ablation check + runner).
    python3 stranger/f13b/sweep.py [random cases] [first seed]
(100 cases take about a minute on 10 cores)    from the top directory"""
import concurrent.futures as cf
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
TMP = os.path.join(TOP, ".tmp")


def case(c):
    i, slow, args = c
    p = os.path.join(TMP, f"s{i}")
    subprocess.run([sys.executable, os.path.join(HERE, "gen_signal.py"), p, str(i), *args.split()], check=True)
    r = subprocess.run([sys.executable, "stranger/kit/ablation_check.py", "stranger/kit/run_receive.py", "f13b",
                        p + ".txt", p + ".json", "--slow", str(slow)], cwd=TOP, capture_output=True, text=True)
    ok = r.returncode == 0 and "ABLATION RULE: OK" in r.stdout and "rules: OK" in r.stdout
    m = re.search(r"host reads (\d+) \(limit (\d+)\)", r.stdout)
    if ok:
        os.remove(p + ".txt")
    return ok, int(m[1]) / int(m[2]) if m else 9, c, r.stdout[-600:] + r.stderr[-300:]


def cases(n, first):
    alls = "sizes=" + ",".join(map(str, range(1, 17)))
    fixed = []
    for slow in (0, 220):
        for f in ("flips=0", "flips=1"):
            for t in ("rate=0.97", "rate=1.03", "rate=1 jit=0", "rate=0.97 gap=300", "rate=1.03 gap=300",
                      "rate=0.86 jit=0 gap=326", "rate=1.14 jit=0 gap=300",         # spacing 43 and 57
                      "rate=0.86 jit=0 gap=326 dat=13", "rate=0.86 jit=0 gap=326 dat=37",   # DAT 11 from CLK
                      "rate=1 jit=0 dat=11", "rate=1 jit=0 dat=39"):
                fixed.append((slow, f"{alls} {t} {f}"))
            fixed.append((slow, "sizes=" + ",".join(["16"] * 16) + f" rate=0.86 jit=0 gap=326 {f}"))
            fixed.append((slow, "sizes=" + ",".join(["1"] * 16) + f" rate=0.86 jit=0 gap=326 {f}"))
            fixed.append((slow, "sizes=" + ",".join(["1", "16", "1", "1", "2", "16", "3", "1"] * 2)
                          + f" rate=0.86 jit=0 gap=326 {f}"))
            fixed.append((slow, "sizes=" + ",".join(["1"] * 8) + f" rate=1.03 gap=10000 {f}"))
    out = fixed + [((0, 220)[k & 1], "flips=" + ("0", "1", "0.3")[k % 3]) for k in range(n)]
    return [(i, s, a) for i, (s, a) in enumerate(out, first)][len(fixed) if first else 0:]


if __name__ == "__main__":
    a = [int(x) for x in sys.argv[1:]] + [40, 0][len(sys.argv) - 1:]
    todo = cases(*a)
    good, worst = 0, 0
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        for ok, used, c, text in ex.map(case, todo):
            good += ok
            worst = max(worst, used)
            if not ok:
                print("FAIL", c, text)
    print(f"{good} of {len(todo)} signals received exactly; most of the read limit used: {worst:.0%}")
