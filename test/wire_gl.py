#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run wire-judged hand-ins on the routed netlist with cell delays
(test_wire_gl.py): the RTL first, then each corner; print one table.

    python3 test/wire_gl.py --in IN --dir stranger/invented/example --seed dry-run xuart-tx xuart-rx
    python3 test/wire_gl.py --in IN --seed-file stranger/invented/beacon-seed.txt --prereg FILE <id>-inv-<vendor> ...
    python3 test/wire_gl.py --table OUT

IN holds netlist.v, sdf/*nom_<corner>_*.sdf, stdcell.v and udp.v, laid out as
gl-timed.yaml's plan job does, from gds run 48342849016 (the sign-off run).
The netlist must be that run's. An invented hand-in (-inv-) goes on the gates
only with --prereg naming the committed pre-registration. Exit 1 if any run
fails, gives no result, or prints an SDF error or warning.
"""
import argparse
import concurrent.futures as cf
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NETLIST = "3b48a100495b9ddb9ee9623daf3d728aac296d7be62f4822450e010e3ab6732b"
CORNERS = ("typ", "slow", "fast")


def table(out):
    print("| hand-in | level | verdict | decoders | model, every clock | pins and host reads = RTL "
          "| clocks | pin edges | output delay ns | wall s |\n|---|---|---|---|---|---|---:|---:|---|---:|")
    ok = True
    for p in sorted(glob.glob(os.path.join(out, "*.json"))):
        r = json.load(open(p))
        if "protocol" not in r:
            continue
        v = r["vs_rtl"]
        same = "-" if v is None else "yes" if v["pins_equal"] and v["host_reads_equal"] else f"**NO** {v}"
        d = r["delay_ns"]
        print(f"| {r['protocol']} | {r['level']} | {r['verdict']} | {r['decoders']} "
              f"| {'yes' if r['lockstep'] else '**NO** ' + str(r['first_mismatch'])} | {same} "
              f"| {r['clocks']:,} | {r['edges_compared']:,} | {'-' if d is None else f'{d[0]:.2f} to {d[1]:.2f}'} "
              f"| {r['wall_s']:,.0f} |")
        ok &= r["verdict"] == "PASS"
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--in", dest="inp")
    ap.add_argument("--dir", default=os.path.join(ROOT, "stranger"))
    ap.add_argument("--seed-file")
    ap.add_argument("--seed", default="dry-run")
    ap.add_argument("--corners", default=",".join(CORNERS))
    ap.add_argument("--clk-ns", default="20")
    ap.add_argument("-j", type=int, default=1, help="simulations at once")
    ap.add_argument("--out", default=os.path.join(HERE, "wire_gl_out"))
    ap.add_argument("--prereg")
    ap.add_argument("--table", metavar="OUT")
    a = ap.parse_args()
    if a.table:
        sys.exit(0 if table(a.table) else 1)
    if any("-inv-" in n for n in a.names) and not (a.prereg and os.path.isfile(a.prereg)):
        sys.exit("an invented hand-in runs on the gates only under its pre-registration (--prereg FILE)")
    inp, out, wdir = (os.path.abspath(p) for p in (a.inp, a.out, a.dir))
    if " " in HERE + inp + out + wdir:
        sys.exit("make and Icarus need paths without spaces")
    corners = [c for c in a.corners.split(",") if c]
    os.makedirs(out, exist_ok=True)
    seed = open(a.seed_file).read().split()[0] if a.seed_file else a.seed
    files = {"netlist": f"{inp}/netlist.v", "stdcell": f"{inp}/stdcell.v", "udp": f"{inp}/udp.v"}
    for c in corners:
        files[c] = glob.glob(f"{inp}/sdf/*nom_{c}_*.sdf")[0]
    sha = {k: [os.path.basename(p), hashlib.sha256(open(p, "rb").read()).hexdigest()] for k, p in files.items()}
    if sha["netlist"][1] != NETLIST:
        sys.exit("netlist.v is not the signed-off netlist")
    with open(os.path.join(out, "inputs.json"), "w") as f:
        json.dump(sha, f, indent=1)

    env0 = {k: v for k, v in os.environ.items() if k != "GATES"}
    env0.update(PWD=HERE, WIRE_DIR=wdir, WIRE_SEED=seed, WIRE_OUT=out)

    def make(level, name=None):
        """One simulation, or (name None) only the build."""
        build = os.path.join(out, "build", level)
        os.makedirs(build, exist_ok=True)
        cmd = ["make", "-s", f"SIM_BUILD={build}", "COCOTB_TEST_MODULES=test_wire_gl"]
        env = dict(env0, PEMU_CLK_NS=a.clk_ns)
        if level == "rtl":
            env["COMPILE_ARGS"] = "-DNO_DUMP"
        else:
            cmd += ["-f", "sdf.mk", f"CLK_NS={a.clk_ns}", f"NETLIST={files['netlist']}", f"SDF={files[level]}",
                    f"CELLS={files['stdcell']}", f"UDP={files['udp']}",
                    f"CELL_SDF={build}/cells.sdf", f"TIMED_CELLS={build}/stdcell_timed.v"]
            env.update(GATES="yes", WIRE_CORNER=level)
        if name is None:
            cmd.append(f"{build}/sim.vvp")
        log = os.path.join(out, f"{name or 'build'}.{level}.log")
        res = os.path.join(out, f"{name}.{level}.json")
        if name and os.path.exists(res):
            os.remove(res)      # a run without a result must not show an old one
        env.update(WIRE=name or "", COCOTB_RESULTS_FILE=log[:-4] + ".xml")
        with open(log, "w") as f:
            rc = subprocess.call(cmd, cwd=HERE, env=env, stdout=f, stderr=subprocess.STDOUT)
        bad = []
        if re.search(r"SDF (ERROR|WARNING)", open(log).read()):
            bad.append(f"{name} {level}: SDF not fully read")
        if name is None and rc:
            bad.append(f"build {level}: exit {rc}, see {log}")
        if name and not os.path.exists(res):
            bad.append(f"{name} {level}: no result, see {log}")
        print(f"{name or 'build'} {level}: exit {rc}", flush=True)
        return bad

    bad = []
    with cf.ThreadPoolExecutor(a.j) as ex:
        bad += sum(ex.map(make, ["rtl", *corners]), [])
        if bad:
            sys.exit("\n".join(bad))
        bad += sum(ex.map(lambda n: make("rtl", n), a.names), [])
        ready = [n for n in a.names if os.path.exists(f"{out}/{n}.rtl.json")]
        bad += sum(ex.map(lambda t: make(*t), [(c, n) for n in ready for c in corners]), [])
    ok = table(out)
    print("\n".join(bad))
    sys.exit(0 if ok and not bad else 1)


if __name__ == "__main__":
    main()
