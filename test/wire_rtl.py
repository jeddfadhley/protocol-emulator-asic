#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run wire-judged attempts on the RTL (test_wire_rtl.py) and print one table.

    python3 test/wire_rtl.py --dir stranger --seed-file stranger/invented/beacon-seed.txt \\
        [--sim verilator] [-j 2] [--out test/wire_out] <name> ...
    python3 test/wire_rtl.py --table test/wire_out

Each attempt <name> (DIR/<name>/attempt.py) runs with random.Random("<key>:<seed>")
(key: the attempt's SEED_KEY, else <name>),
the seed being the first word of --seed-file (or --seed). One simulator
run per attempt (make COCOTB_TEST_MODULES=test_wire_rtl); results in
OUT/<name>.rtl.json. Exit 1 if any attempt fails or differs from the model.
Verilator refuses a build directory with a space in its path: --build
(default $TMPDIR/pemu-wire-build-<sim>), and the tree is reached through a
symlink without spaces when needed.
"""
import argparse
import concurrent.futures as cf
import glob
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def table(out):
    rs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(out, "*.rtl.json")))]
    lines = ["| attempt | verdict | same as the model, every clock | clocks | wall s |",
             "|---|---|---|---|---|"]
    for r in rs:
        ls = r["lockstep"]
        same = (f"yes, {ls['clocks_compared']:,} clocks, {ls['reads_compared']:,} reads" if ls["match"]
                else f"**NO** at clock {ls['first_mismatch']['clock']}: {ls['first_mismatch']['what']}")
        lines.append(f"| `{r['protocol']}` | {r['verdict']}{' (' + r['why'][:120] + ')' if r.get('why') else ''} "
                     f"| {same} | {r['clocks']:,} | {r['wall_s']:,.0f} |")
    ok = all(r["verdict"] == "PASS" and r["lockstep"]["match"] for r in rs)
    return "\n".join(lines), ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--dir", default=os.path.join(ROOT, "stranger"))
    ap.add_argument("--seed-file")
    ap.add_argument("--seed", default="dry-run")
    ap.add_argument("--sim", default="verilator")
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(HERE, "wire_out"))
    ap.add_argument("--build", default="")
    ap.add_argument("--table", metavar="OUT")
    a = ap.parse_args()
    if a.table:
        t, ok = table(a.table)
        print(t)
        sys.exit(0 if ok else 1)
    seed = a.seed
    if a.seed_file and os.path.exists(a.seed_file):
        seed = open(a.seed_file).read().split()[0]
    test_dir, root = HERE, ROOT
    if " " in HERE:
        link = os.path.join(tempfile.gettempdir(), "pemu-wire-root")
        if os.path.islink(link):
            os.remove(link)
        os.symlink(ROOT, link)
        test_dir, root = os.path.join(link, "test"), link
    wdir = os.path.abspath(a.dir)
    if wdir.startswith(ROOT):
        wdir = root + wdir[len(ROOT):]
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    if out.startswith(ROOT):                 # cocotb's results file may not have a space either
        out = root + out[len(ROOT):]
    build = a.build or os.path.join(tempfile.gettempdir(), f"pemu-wire-build-{a.sim}")
    env0 = dict(os.environ, PWD=test_dir, COMPILE_ARGS="-DNO_DUMP")
    subprocess.call(["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
                     "COCOTB_TEST_MODULES=test_wire_rtl", "COCOTB_TEST_FILTER=__nothing__"],
                    cwd=test_dir, env=env0, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    def one(name):
        env = dict(env0, WIRE=name, WIRE_DIR=wdir, WIRE_SEED=seed, WIRE_OUT=out,
                   COCOTB_RESULTS_FILE=os.path.join(out, f"{name}.rtl.xml"))
        with open(os.path.join(out, f"{name}.rtl.log"), "w") as f:
            rc = subprocess.call(["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
                                  "COCOTB_TEST_MODULES=test_wire_rtl"], cwd=test_dir, env=env,
                                 stdout=f, stderr=subprocess.STDOUT)
        return name, rc
    missing = []
    with cf.ThreadPoolExecutor(a.j) as ex:
        for name, rc in ex.map(one, a.names):
            print(f"{name}: make exit {rc}", flush=True)
            if not os.path.exists(os.path.join(out, f"{name}.rtl.json")):
                missing.append(name)
    t, ok = table(out)
    print(t)
    if missing:
        print("no result:", ", ".join(missing))
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
