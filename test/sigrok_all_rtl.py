#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""sigrok-all on the RTL (test_sigrok_all_rtl.py), and the combined table.

    python3 test/sigrok_all_rtl.py run [--shard K/N | decoder ...] [--sim verilator] \\
        [-j 2] [--out OUT] [--timeout 3600]
    python3 test/sigrok_all_rtl.py table --model M.json ... --rtl DIR --cli C.json ... [--run ID]

run: builds once, then one simulator run per decoder (make
COCOTB_TEST_MODULES=test_sigrok_all_rtl SIGROK_ALL=<decoder>); results in
OUT/<decoder>.rtl.json, the traces in OUT/sr/ with OUT/sr/manifest.json for
`python -m pemu.sigrok_all --cli-judge`. --shard K/N takes decoders K, K+N,
K+2N, ... of the 57 (spi, i2c, rest order).

table: one markdown row per decoder: model and RTL verdicts (the stand-in,
GO rule), and sigrok-cli's verdict by the same rule on the model and RTL
traces, with "judges disagree" where sigrok-cli's annotations differ from
the stand-in's.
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
sys.path.insert(0, os.path.join(ROOT, "sw"))


def run_one(pd, a, build, test_dir):
    env = dict(os.environ, PWD=test_dir, SIGROK_ALL=pd, SIGROK_ALL_OUT=os.path.abspath(a.out),
               COMPILE_ARGS="-DNO_DUMP",
               COCOTB_RESULTS_FILE=os.path.join(os.path.abspath(a.out), f"{pd}.rtl.xml"))
    cmd = ["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
           "COCOTB_TEST_MODULES=test_sigrok_all_rtl"]
    log = os.path.join(a.out, f"{pd}.rtl.log")
    with open(log, "w") as f:
        try:
            rc = subprocess.call(cmd, cwd=test_dir, env=env, stdout=f, stderr=subprocess.STDOUT,
                                 timeout=a.timeout)
        except subprocess.TimeoutExpired:
            rc = "timeout"
    return pd, rc


def cmd_run(a):
    from pemu import sigrok, sigrok_all as sa, sigrok_cli
    names = sa.all_decoders()
    if a.shard:
        k, n = (int(x) for x in a.shard.split("/"))
        pds = names[k::n]
    else:
        pds = a.decoders
    for pd in pds:
        sa.find(pd)
    test_dir = HERE
    if " " in HERE:   # cocotb's and Verilator's makefiles break on a space in the path
        link = os.path.join(tempfile.gettempdir(), "pemu-sigrok-all-root")
        if os.path.islink(link):
            os.remove(link)
        os.symlink(ROOT, link)
        test_dir = os.path.join(link, "test")
    os.makedirs(a.out, exist_ok=True)
    sigrok.decoders_dir()     # fetch the decoders once
    build = a.build or os.path.join(tempfile.gettempdir(), f"pemu-sigrok-all-build-{a.sim}")
    subprocess.call(["make", "-s", f"SIM={a.sim}", f"SIM_BUILD={build}",
                     "COCOTB_TEST_MODULES=test_sigrok_all_rtl", "COCOTB_TEST_FILTER=__nothing__",
                     "SIGROK_ALL=none"], cwd=test_dir,
                    env=dict(os.environ, PWD=test_dir, COMPILE_ARGS="-DNO_DUMP"))
    with cf.ThreadPoolExecutor(a.j) as ex:
        for pd, rc in ex.map(lambda p: run_one(p, a, build, test_dir), pds):
            f = os.path.join(a.out, f"{pd}.rtl.json")
            if os.path.exists(f):
                r = json.load(open(f))
                print(f"{pd}: {r['verdict']} ({r.get('clocks', 0):,} clocks, "
                      f"{r.get('wall_s', 0):.0f} s): {r['reason']}", flush=True)
            else:
                # no result: the simulation did not finish; recorded, the log says why
                print(f"{pd}: no result (make exit {rc})", flush=True)
                _, conv = sa.find(pd)
                r = sa.new_result(conv, level="rtl")
                r.update(verdict="HARNESS-FAULT", reason=f"no result from the simulation "
                         f"(make exit {rc}); see {pd}.rtl.log")
                json.dump(r, open(f, "w"), indent=1)
    srdir = os.path.join(a.out, "sr")
    os.makedirs(srdir, exist_ok=True)
    entries = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(srdir, "*.entry.json")))]
    with open(os.path.join(srdir, "manifest.json"), "w") as f:
        json.dump({"kind": "sigrok-all", "level": "rtl", **sigrok_cli.standin_version(),
                   "entries": entries}, f, indent=1)
    return 0


def cmd_table(a):
    from pemu import sigrok_all as sa
    model = {r["decoder"]: r for p in a.model for r in json.load(open(p))}
    rtl = {}
    for p in glob.glob(os.path.join(a.rtl, "**", "*.rtl.json"), recursive=True):
        r = json.load(open(p))
        rtl[r["decoder"]] = r
    cli = {}
    for p in a.cli:
        for r in json.load(open(p)):
            cli[(r["decoder"], r["level"])] = r

    def cli_cell(pd, level):
        c = cli.get((pd, level))
        if c is None:
            return "no trace"    # the conversation did not finish, so nothing was exported
        cell = c["cli_verdict"]
        if not c["identical"]:
            cell += " (**judges disagree**)"
        return cell

    rows = ["| decoder | batch | base | model | RTL | sigrok-cli (model trace) | "
            "sigrok-cli (RTL trace) | RTL reason (if not PASS) |", "|" + "---|" * 8]
    counts = {"model": {}, "rtl": {}, "cli-model": {}, "cli-rtl": {}}
    disagree = []
    for pd in sa.all_decoders():
        batch, conv = sa.find(pd)
        m = model.get(pd, {}).get("verdict", "not run")
        r = rtl.get(pd, {}).get("verdict", "not run")
        cm, cr = cli_cell(pd, "model"), cli_cell(pd, "rtl")
        for key, v in (("model", m), ("rtl", r), ("cli-model", cm.split(" (")[0]),
                       ("cli-rtl", cr.split(" (")[0])):
            counts[key][v] = counts[key].get(v, 0) + 1
        for lvl in ("model", "rtl"):
            c = cli.get((pd, lvl))
            if c and not c["identical"]:
                disagree.append(f"- {pd} ({lvl} trace): {c['diff']}")
        why = "" if r == "PASS" else rtl.get(pd, {}).get("reason", "")[:160].replace("|", "/")
        rows.append(f"| {pd}{'*' if conv.starred else ''} | {batch} | {conv.base} | {m} | {r} | "
                    f"{cm} | {cr} | {why} |")
    out = []
    if a.run:
        out.append(f"Run {a.run}.\n")
    out += rows
    out.append("")
    for key, c in counts.items():
        out.append(f"- {key}: " + ", ".join(f"{v} {k}" for k, v in sorted(c.items())))
    if disagree:
        out.append("\nJudges disagree (sigrok-cli's annotations differ from the stand-in's):")
        out += disagree
    else:
        out.append("\nsigrok-cli's annotations equal the stand-in's on every trace judged.")
    print("\n".join(out))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("decoders", nargs="*")
    r.add_argument("--shard", default="")
    r.add_argument("--sim", default="verilator")
    r.add_argument("-j", type=int, default=2)
    r.add_argument("--out", default=os.path.join(HERE, "sigrok_all_out"))
    r.add_argument("--build", default="")
    r.add_argument("--timeout", type=int, default=3600)
    t = sub.add_parser("table")
    t.add_argument("--model", nargs="+", default=[])
    t.add_argument("--rtl", default="")
    t.add_argument("--cli", nargs="*", default=[])
    t.add_argument("--run", default="")
    a = ap.parse_args()
    return cmd_run(a) if a.cmd == "run" else cmd_table(a)


if __name__ == "__main__":
    sys.exit(main())
