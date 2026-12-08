#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rerun every check that needs no chip toolchain, and print the numbers
that the write-up (docs/writeup.md, section 5) quotes.

    ./reproduce.sh            # --quick: about 10-20 minutes on a laptop
    ./reproduce.sh --full     # the same scale as CI, plus the program proofs
    ./reproduce.sh --only chip,sigrok      # some stages only
    ./reproduce.sh --list                  # the stages

The commands are the ones .github/workflows/test.yaml and sigrok.yaml run,
so they are known to pass in CI. The differences: the chip tests and the
mutations are spread over all CPU cores (CI runs them one at a time), the
single-threaded stages (pytest, the program proofs) run alongside the
others, and --quick runs fewer co-simulation seeds (40, CI 150) and a
sample of 12 of the mutations.

Needs: Python with test/requirements.txt, Icarus Verilog; for the proofs
Yosys, yosys-smtbmc and Yices; optionally sigrok-cli and node. The dev
container in .devcontainer/ has all of them.

Output: a line per stage as it runs, then a table; logs and test results
are in build/reproduce/. Exit status 0 only if no stage failed.
"""

import argparse
import concurrent.futures as cf
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

REAL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TTY = sys.stdout.isatty()

# Seconds each slow chip test took in CI (run 47508646008), so the longest
# start first. Others count as 8 s. Only the order depends on this.
CHIP_WEIGHTS = {
    "test_bert_long_run": 155, "test_bert_frequency_offset": 91, "test_bert_jitter": 66,
    "test_xray_self_map": 56, "test_eth_rx_long": 41, "test_wiegand": 39,
    "test_i2s_stream": 36, "test_replay_slow": 35, "test_sbus_realspeed": 34,
    "test_eth_trigger": 34, "test_midi_synth": 33, "test_i2s": 31, "test_sbus": 30,
    "test_autodetect_wiegand": 27, "test_onewire": 25, "test_xray_ws2812_threshold": 22,
    "test_vga": 22, "test_eth_trigger_phase": 18, "test_eth_ping": 17, "test_swd": 17,
}
QUICK_MUTATIONS = list(range(0, 60, 5))      # 12 spread over the list (v1 to v4 bugs)


def fmt_time(s):
    s = int(round(s))
    return f"{s // 60}m{s % 60:02d}s" if s >= 60 else f"{s}s"


class Ctx:
    """Paths, environment and options shared by the stages."""

    def __init__(self, args):
        self.args = args
        self.full = args.full
        self.jobs = args.jobs or os.cpu_count() or 2
        self.out = os.path.join(REAL_ROOT, "build", "reproduce")
        os.makedirs(self.out, exist_ok=True)
        # cocotb's Makefile splits paths on spaces: run from a space-free link
        self.root, self._tmp = REAL_ROOT, None
        if re.search(r"\s", REAL_ROOT):
            self._tmp = tempfile.mkdtemp(prefix="pemu_repro_")
            self.root = os.path.join(self._tmp, "repo")
            os.symlink(REAL_ROOT, self.root)
        self.python = sys.executable
        # sigrok's decoders, pinned (cloned once into build/libsigrokdecode):
        # fetch them now, before two stages can both try to
        subprocess.run([self.python, "-c", "from pemu import sigrok; sigrok.decoders_dir()"],
                       cwd=os.path.join(REAL_ROOT, "sw"), capture_output=True)

    def env(self, cwd, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith("COCOTB_")}
        e.update(PWD=cwd, **{k: str(v) for k, v in extra.items()})   # make reads $(PWD)
        return e

    def run(self, cmd, cwd, log, timeout=None, **extra):
        """Run a command, append its output to a log; return (rc, output)."""
        cwd = os.path.join(self.root, cwd)
        p = subprocess.run(cmd, cwd=cwd, env=self.env(cwd, **extra), text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           errors="replace", timeout=timeout)
        with open(os.path.join(self.out, log), "a") as f:
            f.write(f"$ (cd {cwd} && {' '.join(cmd)})\n{p.stdout}\n")
        return p.returncode, p.stdout

    def cleanup(self):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)


class Progress:
    """'done/total' on one line on a terminal, every 10% in a log."""

    def __init__(self, label, total):
        self.label, self.total, self.done, self.lock = label, total, 0, threading.Lock()
        self.next_pct = 10

    def tick(self, note=""):
        with self.lock:
            self.done += 1
            if TTY:
                sys.stdout.write(f"\r      {self.label}: {self.done}/{self.total} {note[:50]:50}")
                sys.stdout.flush()
                if self.done == self.total:
                    sys.stdout.write("\r" + " " * 80 + "\r")
            elif self.done * 100 >= self.next_pct * self.total or self.done == self.total:
                print(f"      {self.label}: {self.done}/{self.total}", flush=True)
                self.next_pct += 10


def need(*tools):
    missing = [t for t in tools if not shutil.which(t)]
    return f"needs {', '.join(missing)}" if missing else None


def junit(path):
    """(passed, failed, skipped, names of failures) from a cocotb results file."""
    ok = bad = skip = 0
    fails = []
    for tc in ET.parse(path).getroot().iter("testcase"):
        if tc.find("skipped") is not None:
            skip += 1
        elif tc.find("failure") is not None or tc.find("error") is not None:
            bad += 1
            fails.append(tc.get("name"))
        else:
            ok += 1
    return ok, bad, skip, fails


# ---------------------------------------------------------------- stages
# Each returns (status, reproduced, write-up says, claim-matched?) where
# status is PASS, FAIL or SKIP.

def stage_python(c):
    rc, out = c.run([c.python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
                    "sw", "python.log")
    m = re.search(r"(\d+) passed(?:, (\d+) skipped)?", out)
    failed = re.search(r"(\d+) failed", out)
    got = f"{m.group(1)} passed" if m else "no summary"
    if m and m.group(2):
        got += f", {m.group(2)} skipped"
    if failed:
        got += f", {failed.group(1)} FAILED"
    return ("PASS" if rc == 0 else "FAIL"), got, "", None


def stage_formal(c):
    why = need("yosys", "yosys-smtbmc", "yices-smt2")
    if why:
        return "SKIP", why, "cycle exactness, FIFO, traps, DMA proven", None
    rc, out = c.run(["sh", "formal/run.sh"], ".", "formal.log", DEPTH=16)
    proved = len(re.findall(r"k-induction depth", out))
    ok = rc == 0 and "All formal checks passed." in out
    return ("PASS" if ok else "FAIL"), f"{proved} modules proved (BMC + k-induction, depth 16)", \
        "cycle exactness, FIFO, traps, DMA proven", ok


def stage_ni(c):
    why = need("yosys", "yosys-smtbmc", "yices-smt2")
    if why:
        return "SKIP", why, "proven; every assumption needed", None
    rc1, out1 = c.run(["sh", "formal/ni_run.sh"], ".", "noninterference.log")
    rc2, out2 = (c.run(["sh", "formal/ni_sanity.sh"], ".", "noninterference.log")
                 if rc1 == 0 else (1, ""))
    thm = "both theorems proved" in out1
    ok_lines = len(re.findall(r"^ok ", out2, re.M))
    bad_lines = len(re.findall(r"^!! ", out2, re.M))
    ok = rc1 == 0 and rc2 == 0 and thm and bad_lines == 0
    got = (f"{'2 of 2 theorems proved' if thm else 'proof FAILED'} (unbounded); "
           f"{ok_lines}/{ok_lines + bad_lines} weakened versions refuted")
    return ("PASS" if ok else "FAIL"), got, "proven; every assumption needed", ok


def stage_cosim(c):
    why = need("iverilog", "cocotb-config")
    seeds = 150 if c.full else 40
    if why:
        return "SKIP", why, "RTL = model every clock", None
    res = os.path.join(c.out, "results_cosim.xml")
    if os.path.exists(res):
        os.remove(res)
    rc, out = c.run(["make", "-s", "TB=core", "SIM_BUILD=sim_build/reproduce_core"], "test",
                    "cosim.log", COSIM_SEEDS=seeds, COSIM_CYCLES=3000, COCOTB_RESULTS_FILE=res)
    if not os.path.exists(res):
        return "FAIL", "did not run (see build/reproduce/cosim.log)", "RTL = model every clock", False
    ok_n, bad, _, fails = junit(res)
    ok = bad == 0 and ok_n >= 3   # every test passed (v4 had 3, v5 has more)
    note = "" if c.full else " (CI: 150)"
    got = f"{ok_n}/{ok_n + bad} co-simulations equal, {seeds} random programs x 3,000 clocks{note}"
    if fails:
        got += "; failed: " + ", ".join(fails)
    return ("PASS" if ok else "FAIL"), got, "RTL = model every clock", ok


def chip_test_names(c):
    """The chip tests in test/test.py: the fixed ones and one per scenario."""
    src = open(os.path.join(REAL_ROOT, "test", "test.py")).read()
    fixed = re.findall(r"@cocotb\.test\((.*?)\)\s*\nasync def (test_\w+)", src)
    code = ("import sys; sys.path.insert(0, 'sw'); from pemu.scenarios import SCENARIOS;"
            "print('\\n'.join('test_' + s.__name__ for s in SCENARIOS))")
    names = subprocess.run([c.python, "-c", code], cwd=REAL_ROOT, capture_output=True,
                           text=True, check=True).stdout.split()
    optional = [n for args, n in fixed if "skip=" in args]       # test_vga_frame: VGA_FRAME only
    return [n for args, n in fixed if "skip=" not in args] + names, optional


def stage_chip(c):
    why = need("iverilog", "cocotb-config")
    claim = "all default chip tests through SPI"
    if why:
        return "SKIP", why, claim, None
    names, optional = chip_test_names(c)
    names.sort(key=lambda n: -CHIP_WEIGHTS.get(n, 8))
    resdir = os.path.join(c.out, "chip")
    shutil.rmtree(resdir, ignore_errors=True)
    os.makedirs(resdir)
    jobs = min(c.jobs, len(names))
    print(f"      {len(names)} tests on {jobs} parallel simulators "
          f"(CI runs them one after another in about 25 minutes)", flush=True)
    # One build directory per worker: compiled once, then reused for each test
    free = list(range(jobs))
    lock = threading.Lock()
    prog = Progress("chip tests", len(names))

    def one(name):
        with lock:
            w = free.pop()
        try:
            res = os.path.join(resdir, name + ".xml")
            # Make expands the filter in its simulator recipe. $$ passes a
            # literal end anchor to cocotb, so test_i2c excludes test_i2c_timeout.
            c.run(["make", "-s", f"SIM_BUILD=sim_build/reproduce_{w}"], "test",
                  f"chip/{name}.log", COCOTB_TEST_FILTER=f"^test[.]{name}$$",
                  COCOTB_RESULTS_FILE=res, COMPILE_ARGS="-DNO_DUMP")
            r = junit(res) if os.path.exists(res) else (0, 0, 0, [])
            if r[0] + r[1] != 1:
                r = (0, 1, 0, [name + " (expected exactly one test to run)"])
        finally:
            with lock:
                free.append(w)
        prog.tick(name)
        return r

    with cf.ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(one, names))
    ok = sum(r[0] for r in results)
    bad = sum(r[1] for r in results)
    fails = [f for r in results for f in r[3]]
    status = "PASS" if bad == 0 and ok == len(names) else "FAIL"
    got = f"{ok}/{len(names)} pass on the RTL, through the SPI pins"
    if optional:
        got += f" ({', '.join(optional)}, optional, not run)"
    if fails:
        got += "; failed: " + ", ".join(fails[:8])
    return status, got, claim, status == "PASS"


def stage_mutation(c):
    why = need("iverilog", "cocotb-config")
    claim = "60 of 60 planted bugs caught"
    if why:
        return "SKIP", why, claim, None
    sys.path.insert(0, os.path.join(REAL_ROOT, "test"))
    import mutate                                    # noqa: E402 - the list of mutations
    total = len(mutate.MUTATIONS)
    picks = list(range(total)) if c.full else [i for i in QUICK_MUTATIONS if i < total]
    jobs = min(c.jobs, len(picks))
    print(f"      {len(picks)} of {total} mutations on {jobs} workers"
          + ("" if c.full else " (--full runs all; CI: about 27 minutes for all)"), flush=True)
    prog = Progress("mutations", len(picks))

    def one(i):
        _, out = c.run([c.python, "test/mutate.py", str(i)], ".", f"mutation/{i:02}.log")
        if re.search(r"\]\s+KILLED", out):
            r = "KILLED"
        elif re.search(r"\]\s+SURVIVED", out):
            r = "SURVIVED"
        else:
            r = "ERROR"
        prog.tick(f"[{i}] {r}")
        return i, r, mutate.MUTATIONS[i][3]

    os.makedirs(os.path.join(c.out, "mutation"), exist_ok=True)
    with cf.ThreadPoolExecutor(jobs) as ex:
        res = list(ex.map(one, picks))
    killed = sum(r == "KILLED" for _, r, _ in res)
    bad = [f"[{i}] {d} {r}" for i, r, d in res if r != "KILLED"]
    got = f"{killed}/{len(picks)} caught" + ("" if c.full else f" (a sample of {total})")
    if bad:
        got += "; " + "; ".join(bad[:5])
    if total != 60:
        got += f" [test/mutate.py lists {total} mutations; the write-up says 60]"
    return ("PASS" if not bad else "FAIL"), got, claim, (killed == total) if c.full else None


def stage_sigrok(c):
    claim = "26 cross-checks, 21 protocols"
    rc, out = c.run([c.python, "-m", "pemu.independent"], "sw", "sigrok.log")
    passed = re.findall(r"^PASS\s+(\S+(?: \S+)*?)\s{2,}", out, re.M)
    # counted as the write-up does: both directions of a protocol are one
    # (UART TX and RX), and SD card commands travel over SPI
    protos = {re.sub(r" (TX|RX|host|device)$", "", p).replace("SD card cmds", "SPI")
              for p in passed}
    m = re.search(r"^(\d+)/(\d+) passed", out, re.M)
    got = (f"{m.group(1)}/{m.group(2)} checks pass, {len(protos)} protocols" if m
           else "no summary (see build/reproduce/sigrok.log)")
    ok = rc == 0 and m is not None and m.group(1) == m.group(2)
    return ("PASS" if ok else "FAIL"), got, claim, ok and m.group(2) == "26" and len(protos) == 21


def stage_sigrok_cli(c):
    claim = "real sigrok-cli agrees (CI: 28/28 runs)"
    cli = shutil.which("sigrok-cli")
    if not cli:
        return "SKIP", "sigrok-cli not installed (the dev container has it)", claim, None
    outdir = os.path.join(c.out, "sigrok-cli")
    shutil.rmtree(outdir, ignore_errors=True)
    rc, out = c.run([c.python, "-m", "pemu.sigrok_cli", "export-independent", outdir], "sw",
                    "sigrok-cli.log")
    if rc:
        return "FAIL", "export failed (see build/reproduce/sigrok-cli.log)", claim, False
    # as the 'apt-pinned' job of sigrok.yaml: the pinned decoders, whatever
    # sigrok-cli build is installed
    dec = os.path.join(REAL_ROOT, "build", "libsigrokdecode", "decoders")
    rc, out = c.run([c.python, "-m", "pemu.sigrok_cli", "compare", "--summary", "",
                     os.path.join(outdir, "manifest.json")], "sw", "sigrok-cli.log",
                    SIGROKDECODE_DIR=dec)
    m = re.search(r"(\d+)/(\d+) decoder runs identical", out)
    got = (f"{m.group(1)}/{m.group(2)} decoder runs identical to the stand-in" if m
           else "no summary (see build/reproduce/sigrok-cli.log)")
    if rc and sys.version_info[:2] != (3, 12):
        got += " (the stand-in must run on Python 3.12, as libsigrokdecode does)"
    ok = rc == 0 and m is not None and m.group(1) == m.group(2)
    return ("PASS" if ok else "FAIL"), got, claim, ok and m.group(2) == "28"


def stage_programs(c):
    claim = "uart_tx exact 8N1, eth_tx exact Manchester"
    if not c.full:
        return "SKIP", "--full only (about 25-60 minutes)", claim, None
    why = need("yosys", "yosys-smtbmc", "yices-smt2")
    if why:
        return "SKIP", why, claim, None
    # the two programs this stage claims; formal/prog/run.sh with no names
    # also proves six more (about 3 hours, docs/verification.md)
    rc, out = c.run(["sh", "formal/prog/run.sh", "yices", "uart_tx", "eth_tx"], ".", "program-proofs.log")
    n = len(re.findall(r"^== ", out, re.M))
    return ("PASS" if rc == 0 else "FAIL"), f"{n}/4 bounded proofs and covers pass", claim, rc == 0


STAGES = [
    # key, title, function, runs alongside the others (long, single-threaded)
    ("python", "Model, assembler and firmware tests (pytest)", stage_python, True),
    ("formal", "Formal proofs of the RTL (formal/run.sh)", stage_formal, False),
    ("ni", "Timing non-interference + sanity (formal/ni_*.sh)", stage_ni, False),
    ("cosim", "Lockstep co-simulation, RTL vs model", stage_cosim, False),
    ("chip", "Chip tests through the SPI pins (RTL)", stage_chip, False),
    ("mutation", "Mutation testing (test/mutate.py)", stage_mutation, False),
    ("sigrok", "sigrok decoders, stand-in (pemu.independent)", stage_sigrok, False),
    ("sigrok-cli", "sigrok decoders, real sigrok-cli", stage_sigrok_cli, False),
    ("programs", "Shipped programs vs their specs (formal/prog)", stage_programs, True),
]

NOT_HERE = [
    ("Sign-off: DRC, LVS, antenna, precheck; zero-delay gate-level tests",
     "needs the IHP PDK and LibreLane: gds run 46779093346"),
    ("Timed gate-level: 126/126 at three corners",
     "needs the PDK cell models and the layout's netlist and SDF: docs/verification.md, test/sdf.mk"),
    ("FPGA lockstep, 18,000 ticks", "needs a Basys 3 board: docs/fpga.md section 10"),
    ("Superoptimiser results", "needs z3; tools/superopt/RESULTS.txt"),
]


def main():
    ap = argparse.ArgumentParser(description="Rerun PEMU's checks and print the write-up's numbers.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--quick", action="store_true", help="the default: fewer seeds, 12 mutations")
    g.add_argument("--full", action="store_true", help="CI scale, every mutation, program proofs")
    ap.add_argument("--only", help="comma-separated stages (see --list)")
    ap.add_argument("--jobs", type=int, help="parallel simulators (default: all CPU cores)")
    ap.add_argument("--list", action="store_true", help="list the stages and exit")
    args = ap.parse_args()
    if args.list:
        for key, title, _, _ in STAGES:
            print(f"{key:11} {title}")
        return 0
    keys = [k for k, *_ in STAGES]
    only = args.only.split(",") if args.only else keys
    unknown = [k for k in only if k not in keys]
    if unknown:
        ap.error(f"unknown stage(s) {', '.join(unknown)}; choose from {', '.join(keys)}")
    c = Ctx(args)
    for name in os.listdir(c.out):            # fresh logs for this run
        p = os.path.join(c.out, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for sub in ("chip", "mutation"):
        os.makedirs(os.path.join(c.out, sub), exist_ok=True)

    mode = "full" if args.full else "quick"
    print(f"PEMU reproduce ({mode}): {len(only)} stages, {c.jobs} CPU cores, "
          f"Python {sys.version.split()[0]}, logs in build/reproduce/", flush=True)
    t_all = time.time()
    results = {}
    background = {}
    pool = cf.ThreadPoolExecutor(2)

    def timed(fn):
        t = time.time()
        try:
            r = fn(c)
        except Exception as exc:                      # noqa: BLE001 - report, carry on
            r = ("FAIL", f"{type(exc).__name__}: {exc}", "", False)
        return r + (time.time() - t,)

    # long single-threaded stages start first and run alongside the rest
    for key, title, fn, bg in STAGES:
        if key in only and bg:
            print(f"[bg] {title}: started, runs alongside the other stages", flush=True)
            background[key] = pool.submit(timed, fn)
    n = 0
    for key, title, fn, bg in STAGES:
        if key not in only or key in background:
            continue
        n += 1
        print(f"[{n}] {title} ...", flush=True)
        results[key] = timed(fn)
        st, got, _, _, dt = results[key]
        print(f"    {st}  {got}  ({fmt_time(dt)})", flush=True)
    for key, fut in background.items():
        title = next(t for k, t, _, _ in STAGES if k == key)
        print(f"[bg] {title}: waiting ...", flush=True)
        results[key] = fut.result()
        st, got, _, _, dt = results[key]
        print(f"    {st}  {got}  ({fmt_time(dt)})", flush=True)
    pool.shutdown()
    c.cleanup()

    # ---- summary
    rows = [(title, *results[key]) for key, title, _, _ in STAGES if key in results]
    w = max(len(r[0]) for r in rows)
    lines = ["", f"{'Check':{w}}  Result  Time    Reproduced here",
             f"{'-' * w}  ------  ------  {'-' * 40}"]
    for title, st, got, _, _, dt in rows:
        lines.append(f"{title:{w}}  {st:6}  {fmt_time(dt):6}  {got}")
    lines += ["", "Write-up claims (docs/writeup.md section 5, README):"]
    for title, st, got, claim, match, _ in rows:
        if not claim:
            continue
        verdict = {True: "REPRODUCED", False: "NOT reproduced", None: "not checked here"}[match]
        if match is None and st == "PASS" and claim.startswith("60") and not args.full:
            verdict = "sample only (--full: all)"
        lines.append(f"  {verdict:31} {claim}")
    lines += ["", "Not reproducible without the chip toolchain or hardware (see the CI runs):"]
    for what, where in NOT_HERE:
        lines.append(f"  {what}: {where}")
    failed = [r[0] for r in rows if r[1] == "FAIL"]
    lines += ["", f"Total time {fmt_time(time.time() - t_all)}. "
              + (f"FAILED: {', '.join(failed)}." if failed else "No stage failed.")]
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(c.out, "summary.txt"), "w") as f:
        f.write(f"PEMU reproduce ({mode})\n{text}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
