#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run wire-judged hand-ins on the routed netlist with cell delays
(test_wire_gl.py): for each hand-in the RTL, then each corner.

    python3 test/wire_gl.py --in IN --dir stranger/invented/example --out OUT xuart-tx xuart-rx
    python3 test/wire_gl.py --in IN --prereg stranger/INVENTED-GATELEVEL-PREREG.md --out OUT -j 3 --all
    python3 test/wire_gl.py --table OUT

IN holds netlist.v, sdf/*nom_<corner>_*.sdf, stdcell.v and udp.v of gds run
48342849016; every hash is checked. An invented hand-in (-inv-) runs only with
--prereg, from a clean tree. --all is all 60, in a fixed shuffled order.

OUT/results.jsonl is the record: one line when a run starts and one when it
ends (pass, fail or fault), appended and synced. Start the same command again
to resume: a run that has a pass or fail line never runs again; a run that only
has a start line was interrupted and runs again in a new folder. Each attempt
has its own folder, OUT/runs/<hand-in>/<level>-<n>/, so a stray process cannot
write into another attempt. A fault (time limit, killed process, full disk,
SDF message, RTL step unlike the published one) is tried up to 3 times in all.
No pass without: exit 0, a passing cocotb result, a complete log, a complete
record with every check true, and non-zero output delays. New runs wait while
the disk has less than --min-free-gb. Exit 0 only if every run passed.
"""
import argparse
import concurrent.futures as cf
import fcntl
import glob
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CORNERS = ("typ", "slow", "fast")
TRIES = 3
SHA = {"netlist": "3b48a100495b9ddb9ee9623daf3d728aac296d7be62f4822450e010e3ab6732b",
       "stdcell": "485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735",
       "udp": "5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055",
       "typ": "01972e23b81b0129a7b9e4a700174f5052e6e467bd9920d90d8e2d9ce42a3201",
       "slow": "8d5cdb40cf439dd9d647924ace22d453ff3a3944386e59007131595ba20581e4",
       "fast": "766f044f59e173a8db533e76016d068b557cc980b06dc6f9ebd0aa10a37b4937"}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def git(*a):
    return subprocess.check_output(["git", "-C", ROOT, *a], text=True).strip()


def ledger(out):
    """The complete lines of results.jsonl (a line cut off by a crash is not one)."""
    rows = []
    try:
        with open(os.path.join(out, "results.jsonl")) as f:
            for ln in f:
                try:
                    rows.append(json.loads(ln))
                except ValueError:
                    pass
    except FileNotFoundError:
        pass
    return rows


def published():
    """The RTL record of the round: hand-in -> (clocks, reads)."""
    text = open(os.path.join(ROOT, "stranger", "results-invented", "rtl-verdicts.txt")).read()
    return {f"{p}-inv-{v}": (int(c), int(r)) for p, v, c, r in
            re.findall(r"^(\w+)-(\w+): PASS, lockstep match, (\d+) clocks, (\d+) reads", text, re.M)}


def classify(folder, name, level, rc, timed_out):
    """(event, why, record) of an ended simulation."""
    base = os.path.join(folder, f"{name}.{level}")
    try:
        log = open(base + ".log", errors="replace").read()
    except OSError:
        log = ""
    try:
        rec = json.load(open(base + ".json"))
    except (OSError, ValueError):
        rec = None
    try:
        cases = list(ET.parse(base + ".xml").getroot().iter("testcase"))
        xml_pass = len(cases) == 1 and not any(c.find(t) is not None for c in cases
                                               for t in ("failure", "error", "skipped"))
    except (OSError, ET.ParseError):
        cases, xml_pass = [], False
    if timed_out:
        return "fault", "time limit", rec
    m = re.search(r"No space left on device|MemoryError|SDF (ERROR|WARNING).*", log)
    if m:
        return "fault", m.group(0)[:200], rec
    if len(cases) != 1 or "TESTS=1 " not in log:
        return "fault", f"stopped before its end (exit {rc})", rec
    if rec is None:         # the test ended by itself, for example on an X on a pin
        err = [ln.strip() for ln in log.splitlines() if re.search(r"Error|Exception", ln)]
        ev, why = "fail", "the test ended without a record: " + (err[-1][:300] if err else "see log")
    elif rec["verdict"] != "PASS":
        ev, why = "fail", str(rec["why"] or rec["first_mismatch"] or rec["vs_rtl"])[:500]
    elif rc or not xml_pass or (rec["protocol"], rec["level"]) != (name, level):
        ev, why = "fault", f"the record says PASS but exit {rc}, cocotb pass {xml_pass}"
    elif level != "rtl" and not (rec["delay_ns"] and rec["delay_ns"][0] > 0):
        ev, why = "fault", "no output delay seen"
    else:
        ev, why = "pass", None
    if level == "rtl":      # the RTL step is a harness check, never a result
        want = published().get(name)
        if ev == "pass" and want and want != (rec["clocks"], rec["reads_compared"]):
            ev, why = "fault", f"RTL step {rec['clocks']}, {rec['reads_compared']}; published {want}"
        elif ev == "fail":
            ev, why = "fault", f"RTL step: {why}"
    return ev, why, rec


def table(out):
    rows = ledger(out)
    plan = next((r for r in rows if r["event"] == "plan"), None)
    if plan is None:
        print("no run recorded")
        return False
    end = {(r["name"], r["level"]): r for r in rows if r["event"] in ("pass", "fail")}
    faults = [r for r in rows if r["event"] == "fault"]
    nf = {}
    for r in faults:
        nf[r["name"], r["level"]] = nf.get((r["name"], r["level"]), 0) + 1
    print("| hand-in | " + " | ".join(plan["corners"]) + " |\n|---|" + "---|" * len(plan["corners"]))
    full = 0
    for n in plan["names"]:
        ev = [end[n, c]["event"] if (n, c) in end else
              "NO RESULT" if max(nf.get((n, c), 0), nf.get((n, "rtl"), 0)) >= TRIES else "not finished"
              for c in plan["corners"]]
        full += ev == ["pass"] * len(ev)
        if any((n, x) in end or (n, x) in nf for x in ("rtl", *plan["corners"])):
            print(f"| {n} | " + " | ".join(ev) + " |")
    gl = [r for (n, c), r in end.items() if c != "rtl"]
    good = sum(r["event"] == "pass" for r in gl)
    total = len(plan["names"]) * len(plan["corners"])
    print(f"\ngate runs finished: {len(gl)} of {total}; pass {good}, fail {len(gl) - good}; "
          f"clocks compared {sum(r.get('clocks_compared') or 0 for r in gl):,}")
    print(f"hand-ins that pass at every corner: {full} of {len(plan['names'])}")
    for r in [r for r in gl if r["event"] == "fail"] + faults:
        print(f"- {r['event']}: {r['name']} {r['level']} attempt {r['attempt']}: {r['why']}")
    return good == total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true", help="the 60 hand-ins of the invented round")
    ap.add_argument("--in", dest="inp")
    ap.add_argument("--dir", default=os.path.join(ROOT, "stranger"))
    ap.add_argument("--seed", default="dry-run", help="the round's own seed is used with --prereg")
    ap.add_argument("--corners", default=",".join(CORNERS))
    ap.add_argument("-j", type=int, default=1, help="simulations at once")
    ap.add_argument("--out")
    ap.add_argument("--build", help="build folder (default OUT/build)")
    ap.add_argument("--prereg")
    ap.add_argument("--limit-s", type=float, default=10800, help="time limit of one simulation")
    ap.add_argument("--min-free-gb", type=float, default=8)
    ap.add_argument("--table", metavar="OUT")
    a = ap.parse_args()
    if a.table:
        sys.exit(0 if table(a.table) else 1)
    if a.all:
        a.names = sorted(published(), key=lambda n: hashlib.sha256(f"inv-gatelevel:{n}".encode()).hexdigest())
    inp, out, wdir = (os.path.abspath(p) for p in (a.inp, a.out, a.dir))
    builds = os.path.abspath(a.build or os.path.join(out, "build"))
    if " " in HERE + inp + out + wdir + builds:
        sys.exit("make and Icarus need paths without spaces (a symlink will do)")
    seed, corners = a.seed, [c for c in a.corners.split(",") if c]
    if any("-inv-" in n for n in a.names):
        if not (a.prereg and os.path.isfile(a.prereg)):
            sys.exit("an invented hand-in runs on the gates only under its pre-registration (--prereg FILE)")
        if git("status", "--porcelain", "--untracked-files=no") or not git("ls-files", os.path.abspath(a.prereg)):
            sys.exit("the pre-registration and the tree must be committed")
        if {"GLP_SELFTEST", "PEMU_MEMINIT"} & set(os.environ):
            sys.exit("unset GLP_SELFTEST and PEMU_MEMINIT for a counted run")
        seed = open(os.path.join(ROOT, "stranger", "invented", "beacon-seed.txt")).read().split()[0]
    os.makedirs(out, exist_ok=True)
    lock = open(os.path.join(out, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another driver is running on this folder")

    files = {k: f"{inp}/{k}.v" for k in ("netlist", "stdcell", "udp")}
    files.update({c: glob.glob(f"{inp}/sdf/*nom_{c}_*.sdf")[0] for c in corners})
    for k, p in files.items():
        if sha(p) != SHA[k]:
            sys.exit(f"{p} is not the signed-off run's file")
    plan = {"event": "plan", "commit": git("rev-parse", "HEAD"), "names": a.names, "corners": corners,
            "seed": seed, "clk_ns": 20, "sha256": {k: SHA[k] for k in files}}
    mutex, stop, procs = threading.Lock(), threading.Event(), set()

    def append(row):
        row = dict(row, t=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        with mutex, open(os.path.join(out, "results.jsonl"), "a+b") as f:
            if f.tell():
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":      # a line cut off by a crash or a full disk
                    f.write(b"\n")
            f.write(json.dumps(row).encode() + b"\n")
            f.flush()
            os.fsync(f.fileno())

    old = next((r for r in ledger(out) if r["event"] == "plan"), None)
    if old is None:
        append(plan)
    elif {k: v for k, v in old.items() if k != "t"} != plan:
        sys.exit("this folder belongs to another plan or commit")

    def on_signal(sig, _):
        stop.set()
        for p in list(procs):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, on_signal)

    env0 = {k: v for k, v in os.environ.items() if k != "GATES"}
    env0.update(PWD=HERE, WIRE_DIR=wdir, WIRE_SEED=seed, PEMU_CLK_NS="20")

    def call(cmd, env, log, limit):
        """(exit code, timed out); the whole process group is killed at the limit."""
        with open(log, "w") as f:
            p = subprocess.Popen(cmd, cwd=HERE, env=env, stdin=subprocess.DEVNULL, stdout=f,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        procs.add(p)
        try:
            return p.wait(limit), False
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            return p.wait(), True
        finally:
            procs.discard(p)

    def command(level):
        build = os.path.join(builds, level)
        cmd = ["make", "-s", f"SIM_BUILD={build}", "COCOTB_TEST_MODULES=test_wire_gl"]
        env = dict(env0)
        if level == "rtl":
            env["COMPILE_ARGS"] = "-DNO_DUMP"
        else:
            cmd += ["-f", "sdf.mk", "CLK_NS=20", f"NETLIST={files['netlist']}", f"SDF={files[level]}",
                    f"CELLS={files['stdcell']}", f"UDP={files['udp']}",
                    f"CELL_SDF={build}/cells.sdf", f"TIMED_CELLS={build}/stdcell_timed.v"]
            env.update(GATES="yes", WIRE_CORNER=level)
        return build, cmd, env

    def do_build(level):
        build, cmd, env = command(level)
        vvp, mark = f"{build}/sim.vvp", f"{build}/ok"
        want = os.path.exists(mark) and open(mark).read()
        if want and os.path.exists(vvp) and want == f"{plan['commit']} {sha(vvp)}":
            return
        shutil.rmtree(build, ignore_errors=True)
        os.makedirs(build)
        rc, late = call([*cmd, vvp], env, f"{build}.log", a.limit_s)
        if rc or late or not os.path.exists(vvp):
            raise SystemExit(f"build {level} failed, see {build}.log")
        with open(mark, "w") as f:
            f.write(f"{plan['commit']} {sha(vvp)}")

    def run(name, level, rtl=None):
        """One run to its end; returns (event, folder)."""
        while not stop.is_set():
            mine = [r for r in ledger(out) if r.get("name") == name and r.get("level") == level]
            done = next((r for r in mine if r["event"] in ("pass", "fail")), None)
            if done:
                return done["event"], os.path.join(out, done["folder"])
            if sum(r["event"] == "fault" for r in mine) >= TRIES:
                return "fault", None
            said = False
            while shutil.disk_usage(out).free < a.min_free_gb * 1e9 and not stop.is_set():
                if not said:
                    print(f"waiting: under {a.min_free_gb} GB free", flush=True)
                said = True
                stop.wait(60)
            if stop.is_set():
                break
            n = 1
            while os.path.exists(os.path.join(out, "runs", name, f"{level}-{n}")):
                n += 1
            rel = f"runs/{name}/{level}-{n}"
            folder = os.path.join(out, rel)
            os.makedirs(folder)
            append({"event": "start", "name": name, "level": level, "attempt": n, "folder": rel})
            _, cmd, env = command(level)
            base = os.path.join(folder, f"{name}.{level}")
            env.update(WIRE=name, WIRE_OUT=folder, COCOTB_RESULTS_FILE=base + ".xml")
            if rtl:
                env["WIRE_RTL"] = rtl
            t0 = time.time()
            rc, late = call(cmd, env, base + ".log", a.limit_s)
            if stop.is_set():
                break               # killed with the driver: interrupted, no line
            ev, why, rec = classify(folder, name, level, rc, late)
            keys = ("clocks", "clocks_compared", "edges_compared", "reads_compared", "vs_rtl", "delay_ns")
            append({"event": ev, "name": name, "level": level, "attempt": n, "folder": rel, "why": why,
                    "exit": rc, "secs": round(time.time() - t0), **{k: (rec or {}).get(k) for k in keys},
                    "sha256": {os.path.basename(p): sha(p) for p in sorted(glob.glob(folder + "/*"))}})
            print(f"{time.strftime('%H:%M:%S')} {name} {level} attempt {n}: {ev} {why or ''}", flush=True)
        return "stopped", None

    def handin(name):
        ev, rtl = run(name, "rtl")
        if ev == "pass":
            for c in corners:
                run(name, c, rtl)

    with cf.ThreadPoolExecutor(a.j) as ex:
        list(ex.map(do_build, ["rtl", *corners]))
        for f in [ex.submit(handin, n) for n in a.names]:
            f.result()
    ok = table(out)
    sys.exit(3 if stop.is_set() else 0 if ok else 1)


if __name__ == "__main__":
    main()
