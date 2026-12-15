# SPDX-License-Identifier: Apache-2.0
"""Shared machinery for mutation testing (test/mutate.py, test/mutate_auto.py).

A mutant is a scratch copy of src/, test/ and sw/ with one change to the RTL.
The repository's own src/ is never touched. Each check below runs on such a
copy and answers one of:

    killed    a test or proof failed
    survived  everything passed
    hang      the run did not finish in its time limit (CI would fail too,
              but it is reported separately)
    n/a       the check does not apply (e.g. no formal properties cover the
              file that was changed)

Build problems are kept apart from all of these. A mutant that does not
compile, or that the hardening flow's structural check rejects, has not been
"caught by a test": it is reported as a build error and does not count.
"""

import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = ["project.v", "pe_spi.v", "pe_core.v", "pe_engine.v", "pe_fifo.v", "pe_dma.v", "pe_mac.v", "pe_line.v", "pe_sram.v",
           "RM_IHPSG13_1P_512x16_c2_bm_bist.v", "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"]
TOP = "tt_um_jeddfadhley_protocol_emu"

# Which formal checks (formal/run.sh) read which source file.
FORMAL_CHECKS = [
    # (top, defines, files)
    ("pe_fifo", "-DFORMAL_FIFO_TOP", ["pe_fifo.v"]),
    ("pe_engine", "", ["pe_fifo.v", "pe_engine.v"]),
    ("pe_dma", "", ["pe_dma.v"]),
]


_IGNORE = shutil.ignore_patterns("sim_build*", "*.fst", "results.xml", "__pycache__", "*.vcd", "build")
_snapshot = None


def snapshot():
    """One copy of src/, test/ and sw/ taken when the run starts. Every mutant
    is made from it, so edits to the repository during a long run cannot
    change the tests half way through."""
    global _snapshot
    if _snapshot is None:
        _snapshot = tempfile.mkdtemp(prefix="pemu_snap_")
        for d in ("src", "test", "sw"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(_snapshot, d), ignore=_IGNORE)
        import atexit
        atexit.register(shutil.rmtree, _snapshot, True)
    return _snapshot


def workdir():
    """A scratch copy of the parts of the repository the tests need."""
    work = tempfile.mkdtemp(prefix="pemu_mut_")
    for d in ("src", "test", "sw"):
        shutil.copytree(os.path.join(snapshot(), d), os.path.join(work, d), ignore=_IGNORE)
    return work


def run(cmd, cwd, env=None, timeout=None):
    """Run a command; return (returncode or None on timeout, output, seconds)."""
    t0 = time.time()
    # Its own process group, so a timeout kills the whole tree (make's vvp
    # too), not just make: left running, a hung simulator takes a CPU until
    # the campaign ends and slows every later test towards its time limit.
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out + err, time.time() - t0
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = p.communicate()
        return None, (out or "") + (err or ""), time.time() - t0


# --------------------------------------------------------------------------
# Build: does the mutant compile, and would the hardening flow accept it?

def build(work):
    """Return 'ok', 'compile-error' or 'lint-error' and the log."""
    src = [os.path.join("src", f) for f in SOURCES]
    for tb, top in (("test/tb.v", "tb"), ("test/tb_core.v", "tb_core")):
        rc, out, _ = run(["iverilog", "-g2012", "-Isrc", "-s", top, "-o", os.devnull] + src + [tb],
                         work, timeout=300)
        if rc != 0:
            return "compile-error", out
    # The structural check formal/run.sh and the hardening flow apply
    for v in ("", "-DPEMU_LUTRAM"):
        rc, out, _ = run(["yosys", "-q", "-p",
                          f"read_verilog {v} {' '.join(src)}; hierarchy -top {TOP}; proc; check -assert"],
                         work, timeout=300)
        if rc != 0:
            return "lint-error", out
    return "ok", ""


# --------------------------------------------------------------------------
# Simulation checks (cocotb)

def _results(test_dir):
    """(number of tests, names of failed tests) from results.xml, or None."""
    path = os.path.join(test_dir, "results.xml")
    if not os.path.exists(path):
        return None
    tree = ET.parse(path)
    cases = tree.getroot().iter("testcase")
    n, failed = 0, []
    for c in cases:
        if c.find("skipped") is not None:
            continue
        n += 1
        if c.find("failure") is not None or c.find("error") is not None:
            failed.append(c.get("name"))
    return n, failed


def cocotb_run(work, core=False, test_filter=None, env_extra=None, timeout=3600):
    """Run the cocotb suite in a mutant copy. Returns (verdict, failed tests, seconds)."""
    test_dir = os.path.join(work, "test")
    res = os.path.join(test_dir, "results.xml")
    if os.path.exists(res):
        os.remove(res)
    env = dict(os.environ, PWD=test_dir)
    env.pop("VGA_FRAME", None)
    env.update(env_extra or {})
    cmd = ["make", "-s"]
    if core:
        cmd.append("TB=core")
    if test_filter:
        cmd.append(f"COCOTB_TEST_FILTER={test_filter}")
    rc, out, secs = run(cmd, test_dir, env, timeout)
    if rc is None:
        return "hang", [], secs
    r = _results(test_dir)
    if r is None:
        # Built (build() said so) but produced no results: the simulator or
        # the test harness crashed. Show it rather than guess.
        return "crash", [out[-2000:]], secs
    n, failed = r
    if n == 0:
        return "crash", ["no tests ran"], secs
    return ("killed" if failed else "survived"), failed, secs


def cosim(work, seeds=12, cycles=1500, timeout=600):
    """Stop on the first failing core test. Each test has its own wall-clock limit."""
    env = {"COSIM_SEEDS": str(seeds), "COSIM_CYCLES": str(cycles)}
    first = "test_cosim.test_lockstep_random"

    def run_test(name):
        # The makefile expands the filter into a shell command.
        pattern = shlex.quote(rf"\A{re.escape(name)}\Z")
        verdict, failed, secs = cocotb_run(work, core=True, test_filter=pattern, env_extra=env, timeout=timeout)
        return verdict, [name] if verdict == "hang" else failed, secs

    verdict, failed, total = run_test(first)
    if verdict != "survived":
        return verdict, failed, total

    # Cocotb includes every discovered test in xUnit, even those skipped by
    # the filter. Read the list before the next run replaces results.xml.
    report = ET.parse(os.path.join(work, "test", "results.xml"))
    # Leave the long recogniser firmware replays until after the focused checks.
    for case in sorted(report.iter("testcase"), key=lambda c: c.get("name").startswith("test_recogniser")):
        name = f"{case.get('classname')}.{case.get('name')}"
        if name == first:
            continue
        verdict, failed, secs = run_test(name)
        total += secs
        if verdict != "survived":
            return verdict, failed, total
    return "survived", [], total


def protocol_tests():
    """Names of every chip test in test.py, in file order."""
    import sys
    sys.path.insert(0, os.path.join(snapshot(), "sw"))
    from pemu.scenarios import SCENARIOS
    fixed = ["test_reset_state", "test_reset_strap", "test_spi_registers", "test_fifo_port_burst",
             # added after the automated campaign's survivors (MUTATION_AUTO_RESULTS.md)
             "test_spi_uneven_sck", "test_spi_read_snapshot", "test_spi_engine1_bursts",
             "test_pin_register_isolation", "test_engine_corners",
             # added after the lock commit's campaign (survivors 18, 172, 250)
             "test_engine_corners_2", "test_pin_input_isolation"]
    return fixed + [f"test_{s.__name__}" for s in SCENARIOS]


def protocol(work, tests=None, timeout=600, keep_going=False):
    """The chip tests through the SPI pins: all of them, or the named ones.

    Each test runs in its own simulator process with its own time limit, so
    a mutant that makes one test wait forever costs one time limit, not the
    whole suite. Unless keep_going, it stops at the first failing test.
    Returns (verdict, failed tests, seconds)."""
    tests = tests or protocol_tests()
    verdict, failed, total = "survived", [], 0.0
    for t in tests:
        v, f, secs = cocotb_run(work, test_filter="'" + rf"\b{t}\b" + "'", timeout=timeout)
        total += secs
        # cocotb's Makefile pastes the filter into a shell command unquoted,
        # hence the quotes. (Unquoted, "a|b" became a shell pipeline that ran
        # no tests at all: the bug that made the old SPI mutations "caught".)
        if v == "survived":
            continue
        if v == "crash" and f == ["no tests ran"]:
            raise RuntimeError(f"test filter matched nothing: {t}")
        failed.append(t)
        rank = ["survived", "crash", "hang", "killed"]
        verdict = max(verdict, v, key=rank.index)
        if not keep_going and v in ("killed", "hang"):
            break
    return verdict, failed, total


# --------------------------------------------------------------------------
# Formal proofs: the BMC + k-induction checks of formal/run.sh

def formal_cmds(smt2, depth, solver="yices"):
    return [["yosys-smtbmc", "-s", solver, "-t", str(depth), "--presat", smt2],
            ["yosys-smtbmc", "-s", solver, "-i", "-t", str(depth), "--presat", smt2]]


def smt_proofs(work, smt2, depth, timeout):
    """BMC then k-induction on one SMT2 model: 'killed', 'survived' or 'hang'."""
    for cmd in formal_cmds(smt2, depth):
        rc, out, _ = run(cmd, work, timeout=timeout)
        if rc is None:
            return "hang"
        if rc != 0:
            return "killed"
    return "survived"


def formal(work, changed_files, depth=16, timeout=1800):
    """Re-run formal/run.sh's proofs that read any of `changed_files`
    (same commands; depth 16 as in CI)."""
    verdicts = []
    for top, defs, files in FORMAL_CHECKS:
        if not set(files) & set(changed_files):
            continue
        smt2 = f"{top}.smt2"
        paths = " ".join(os.path.join("src", f) for f in files)
        rc, out, _ = run(["yosys", "-q", "-p",
                          f"read_verilog -formal -DFORMAL {defs} {paths}; prep -top {top}; "
                          f"async2sync; dffunmap; write_smt2 -wires {smt2}"], work, timeout=600)
        if rc != 0:
            return "build-error"
        verdicts.append(smt_proofs(work, smt2, depth, timeout))
    if not verdicts:
        return "n/a"
    for v in ("killed", "hang"):
        if v in verdicts:
            return v
    return "survived"


def caught(verdict):
    """Does this verdict count as the mutant being caught? A hang does (CI
    would time out) but is listed separately; a crash does not, because it
    means the bench broke, not that a test noticed the bug."""
    return verdict in ("killed", "hang")


def module_span(text, name):
    """(start, end) of `module name ... endmodule` in Verilog text."""
    m = re.search(r"^\s*(\(\*.*?\*\)\s*)*module\s+" + re.escape(name) + r"\b", text, re.M)
    if not m:
        return None
    e = text.find("endmodule", m.end())
    return m.start(), e + len("endmodule")


# --------------------------------------------------------------------------
# Sharding: one long campaign split over several machines (mutation.yaml)

def shard(ids, spec):
    """ids[i::n] for spec 'i/n' (0 <= i < n); all of ids for None."""
    if not spec:
        return ids
    i, n = (int(x) for x in spec.split("/"))
    if not 0 <= i < n:
        raise SystemExit(f"--shard {spec}: need 0 <= I < N")
    return ids[i::n]


def merge_rows(paths, expected=None):
    """The rows of several shard result files as one run's rows, sorted by id.
    A mutant reported twice is an error; missing ones are listed on stderr."""
    import json
    rows = {}
    for p in paths:
        for r in json.load(open(p)):
            if r["id"] in rows:
                raise SystemExit(f"mutant {r['id']} appears in more than one shard ({p})")
            rows[r["id"]] = r
    if expected is not None:
        missing = sorted(set(range(expected)) - set(rows))
        if missing:
            print(f"WARNING: {len(missing)} of {expected} mutants have no result "
                  f"(shard failed or was cut short): {missing}")
    return [rows[k] for k in sorted(rows)]
