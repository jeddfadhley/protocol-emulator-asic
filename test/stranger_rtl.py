#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stranger test, rule 8: run passing attempts on the RTL (test_stranger_rtl.py)
and print one table.

    python3 test/stranger_rtl.py [--sim verilator|icarus] [--gates] [-j 6] \\
        [--dir stranger] [--out test/stranger_out] [--cap N] test1 test2 | <proto> ...
    python3 test/stranger_rtl.py --table test/stranger_out     # just the table
    python3 test/stranger_rtl.py --check UP stranger/rule8-verdicts.txt

--check (CI): UP/<group>/*.json against the published verdicts, one
"<group> <proto> <rtl|gl> <PASS|FAIL>" per line. Fails on any difference
from the model (RTL) or from the RTL (gate level), any verdict that differs
from the file, and any published attempt with no result.

`test1` is test 1's ten protocols (stranger/drawn1.txt), `test2` test 2's ten
(stranger/draw2.txt). Each attempt is one simulator run (make
COCOTB_TEST_MODULES=test_stranger_rtl STRANGER=<proto>); results go to
OUT/<proto>.<rtl|gl>.json. Exit status 1 if any attempt fails.

The make runs need a build directory without spaces (Verilator refuses
one): --build (default: $TMPDIR/pemu-stranger-build-<sim>[-gl]).

Round 4's attempts (names ending -r4) are judged by round 4's own judge:
stranger/judge.py and the seed and list files beside it, as they were at
R4_REF (git show, so the checkout needs that commit's history); the judge on
HEAD has changed since. --judge-ref REF uses REF for every attempt instead.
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
R4_REF = "0c807580"     # origin/stranger-round4: round 4's attempts and its judge.py


def judge_at(ref, dest):
    """stranger/judge.py and the stranger/*.txt files it reads, as they were
    at `ref`, into dest/stranger/; returns the judge's path. Raises if the
    commit is not in this checkout."""
    names = subprocess.run(["git", "-C", ROOT, "ls-tree", "--name-only", ref, "stranger/"],
                           capture_output=True, text=True, check=True).stdout.split()
    d = os.path.join(dest, "stranger")
    os.makedirs(d, exist_ok=True)
    for n in names:
        if n == "stranger/judge.py" or n.endswith(".txt"):
            data = subprocess.run(["git", "-C", ROOT, "show", f"{ref}:{n}"],
                                  capture_output=True, check=True).stdout
            with open(os.path.join(d, os.path.basename(n)), "wb") as f:
                f.write(data)
    path = os.path.join(d, "judge.py")
    if not os.path.exists(path):
        raise SystemExit(f"no stranger/judge.py at {ref}")
    return path


def judge_ref(proto, a):
    if a.judge_ref:
        return a.judge_ref
    return R4_REF if proto.endswith("-r4") else None


def drawn(name):
    if name == "test1":
        return [ln.strip() for ln in open(os.path.join(ROOT, "stranger", "drawn1.txt"))
                if ln.strip() and not ln.startswith("#")]
    if name == "test2":
        return [ln.split(". ", 1)[1].strip() for ln in open(os.path.join(ROOT, "stranger", "draw2.txt"))
                if ". " in ln and ln.split(".")[0].strip().isdigit()]
    return [name]


def run_one(proto, a, build):
    env = dict(os.environ, PWD=a.test_dir, STRANGER=proto, STRANGER_DIR=os.path.abspath(a.dir),
               STRANGER_OUT=os.path.abspath(a.out), STRANGER_CAP=str(a.cap or 0),
               STRANGER_JUDGE=a.judges.get(judge_ref(proto, a), ""),
               COMPILE_ARGS="-DNO_DUMP",   # no waveform (appended to by test/Makefile)
               COCOTB_RESULTS_FILE=os.path.join(os.path.abspath(a.out), f"{proto}.{a.level}.xml"))
    cmd = ["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
           "COCOTB_TEST_MODULES=test_stranger_rtl"] + (["GATES=yes"] if a.gates else [])
    log = os.path.join(a.out, f"{proto}.{a.level}.log")
    with open(log, "w") as f:
        rc = subprocess.call(cmd, cwd=a.test_dir, env=env, stdout=f, stderr=subprocess.STDOUT)
    return proto, rc


def row(r):
    ls = r.get("lockstep") or {}
    vs = r.get("vs_rtl") or {}
    if r["level"] == "rtl":
        same = ("yes, " + f"{ls['clocks_compared']:,} clocks, {ls['reads_compared']:,} reads"
                if ls.get("match") else f"**NO**: clock {ls['first_mismatch']['clock']}: "
                                         f"{ls['first_mismatch']['what']}")
    else:
        same = ("no RTL trace to compare" if not vs else
                f"yes, {vs['clocks_compared']:,} clocks" if vs["match"] else
                f"**NO**: first difference at clock {vs['first_difference']} "
                f"(RTL {vs['rtl_clocks']:,} clocks)")
    cap = f" (capped at {r['cap']:,})" if r.get("capped") else ""
    verdict = (f"{r['verdict']}, {r['decoded']}/{r['expected']} texts, {r['warnings']} warnings"
               if not r.get("capped") else
               f"prefix only: {r['decoded']} of {r['expected']} texts fit in the cap, "
               f"{'all right' if r['verdict'] == 'PASS' else 'NOT all right'}, {r['warnings']} warnings")
    return (f"| `{r['protocol']}` | {r['level']} ({r['sim']}) | {same} | {verdict}"
            + (f", crashed: {r['crashed']}" if r.get("crashed") else "")
            + f" | {r['clocks']:,}{cap} | {r['wall_s']:,.0f} |")


def table(out, order=None):
    rs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(out, "*.json")))]
    if order:
        rs.sort(key=lambda r: (order.index(r["protocol"]) if r["protocol"] in order else 99,
                               r["level"] != "rtl"))
    lines = ["| attempt | level (simulator) | same pins as the reference model, every clock "
             "(gate level: as the RTL) | stand-in decoder on this trace | clocks | wall s |",
             "|---|---|---|---|---|---|"] + [row(r) for r in rs]
    ok = all(r["verdict"] == "PASS" and (r["level"] != "rtl" or r["lockstep"]["match"])
             and (r["level"] != "gl" or (r["vs_rtl"] or {}).get("match", True)) for r in rs)
    return "\n".join(lines), ok, rs


def check(up, expected):
    want = {}
    for ln in open(expected):
        if ln.strip() and not ln.startswith("#"):
            g, p, lvl, v = ln.split()[:4]
            want[(g, p, lvl)] = v
    bad = []
    for (g, p, lvl), v in sorted(want.items()):
        f = os.path.join(up, g, f"{p}.{lvl}.json")
        if not os.path.exists(f):
            bad.append(f"{g} {p} {lvl}: no result")
            continue
        r = json.load(open(f))
        if lvl == "rtl" and not r["lockstep"]["match"]:
            bad.append(f"{g} {p} rtl: differs from the model: {r['lockstep']['first_mismatch']}")
        if lvl == "gl" and not (r["vs_rtl"] or {}).get("match"):
            bad.append(f"{g} {p} gl: differs from the RTL (or no RTL trace): {r['vs_rtl']}")
        if r["verdict"] != v:
            bad.append(f"{g} {p} {lvl}: verdict {r['verdict']}, published {v}")
    print("\n".join(["Check against " + expected + ": " + ("all as published" if not bad else
                     f"{len(bad)} difference(s)")] + ["- " + b for b in bad]))
    return not bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="*")
    ap.add_argument("--sim", default="verilator")
    ap.add_argument("--gates", action="store_true")
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--dir", default=os.path.join(ROOT, "stranger"))
    ap.add_argument("--out", default=os.path.join(HERE, "stranger_out"))
    ap.add_argument("--cap", type=int, default=0)
    ap.add_argument("--build", default="")
    ap.add_argument("--judge-ref", default="", help="judge every attempt with stranger/judge.py at this "
                    "commit (default: HEAD's, and R4_REF's for round 4)")
    ap.add_argument("--table", metavar="OUT")
    ap.add_argument("--check", nargs=2, metavar=("UP", "VERDICTS"))
    a = ap.parse_args()
    if a.check:
        sys.exit(0 if check(*a.check) else 1)
    if a.table:
        t, ok, _ = table(a.table)
        print(t)
        sys.exit(0 if ok else 1)
    a.level = "gl" if a.gates else "rtl"
    a.test_dir = HERE
    if " " in HERE:
        # cocotb's and Verilator's makefiles break on a space in the path
        # : run through a symlink without one
        link = os.path.join(tempfile.gettempdir(), "pemu-stranger-root")
        if os.path.islink(link):
            os.remove(link)
        os.symlink(ROOT, link)
        a.test_dir = os.path.join(link, "test")
    os.makedirs(a.out, exist_ok=True)
    build = a.build or os.path.join(tempfile.gettempdir(),
                                    f"pemu-stranger-build-{a.sim}" + ("-gl" if a.gates else ""))
    protos = [p for w in a.what for p in drawn(w)]
    a.judges = {}
    for ref in sorted({judge_ref(p, a) for p in protos} - {None}):
        a.judges[ref] = judge_at(ref, tempfile.mkdtemp(prefix=f"pemu-judge-{ref}-"))
        print(f"judge for {ref}: {a.judges[ref]}", flush=True)
    # build once (an empty test filter), then run in parallel on that build
    subprocess.call(["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
                     "COCOTB_TEST_MODULES=test_stranger_rtl", "COCOTB_TEST_FILTER=__nothing__",
                     "STRANGER=none"] + (["GATES=yes"] if a.gates else []),
                    cwd=a.test_dir, env=dict(os.environ, PWD=a.test_dir, COMPILE_ARGS="-DNO_DUMP"), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    missing = []
    with cf.ThreadPoolExecutor(a.j) as ex:
        for proto, rc in ex.map(lambda p: run_one(p, a, build), protos):
            print(f"{proto}: make exit {rc}", flush=True)
            if not os.path.exists(os.path.join(a.out, f"{proto}.{a.level}.json")):
                missing.append(proto)
    t, ok, _ = table(a.out, protos)
    print(t)
    if missing:
        print("no result (the simulation did not finish; see the .log):", ", ".join(missing))
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
