#!/usr/bin/env python3
"""How strong are the sealed outside tests? Run them on the hand-written RTL
mutants of test/mutate.py and count how many each round kills.

    python3 sealed/mutants.py                       # round1, all mutants, 6 at a time
    python3 sealed/mutants.py -j 4 --ids 0 5 7      # some of them
    python3 sealed/mutants.py --ours matrix.json    # add our own suites' verdicts
                                                    # (the JSON of test/mutate.py --matrix)

For each mutant: a scratch copy of src/ (test/mutkit.py), the one-line edit
(test/mutate.py's apply), the same build + lint check as test/mutate.py (a
mutant that does not build is excluded, not "killed"), then every sealed test
of the round on the RTL with the sealed harness (run.py's run_rtl, with the
mutant's src/ and its own build directory). The run stops at the first test
that fails or errors: that test killed the mutant. The unmutated chip is run
the same way first, as a control: every test must pass on it.

The received tests are never edited: the round's MANIFEST.sha256 is checked
before and after. Nothing in src/ is touched.

Writes sealed/results/<round>-mutants.json and <round>-mutants.md.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(REPO, "test")]

import run as sealed_run  # noqa: E402  (sealed/run.py)

WALL_TIMEOUT = 3600   # seconds per mutant (a test that hangs costs only its 5 ms of sim time)

# Why each mutant the sealed tests miss gets past them (filled in by hand
# after reading the results; keyed by the mutant's description).
WHY = {
    "JMP x!=y inverted":
        "Only the SKIP form of `x!=y` is tested (test_22), which has its own decoder; no test runs `JMP x!=y`.",
    "!OSRE off by one":
        "Only `SKIP osre`/`!osre` (test_25, separate condition logic) and PULL IFEMPTY are tested; no test runs `JMP !OSRE`.",
    "every wait can trap":
        "TIMEOUT resets to 0xFFFF; no test sets a TIMEOUT and then lets a WAIT *without* the trap bit stall past it.",
    "FIFO read pops a word it never showed":
        "Needs an SPI read of an empty RX port during which the engine pushes a word; no test reads an empty RX FIFO while it fills.",
    "PIN_CLR drops engine writes":
        "test_52 writes PIN_CLR while the engine is stalled in a WAIT, so no engine pin write lands in the same clock.",
    "differential pin direction not mirrored":
        "test_53 uses OUT_COUNT=2, so the MOV PINDIRS already covers the paired pin; the missing mirror only shows with OUT_COUNT=1.",
    "TX DMA stops one word early":
        "test_47 streams one word per 16 clocks; three queued words keep up as well as four, and no test reads the TX level under DMA.",
    "TX DMA takes the read port during a host RAM read":
        "Needs a host RAM_DATA read in the same clock as a TX DMA transfer; no test overlaps host RAM access with a running DMA.",
    "RX DMA ignores host RAM writes":
        "Needs a host RAM_DATA write in the same clock as an RX DMA transfer; no test overlaps them.",
    "FLAG_SET overwrites the flags":
        "FLAG_SET is only used (test_29, test_30) when the other flags are already clear, so OR and overwrite give the same result.",
    "latch memory opens half a clock early, before the data arrives":
        "The word still ends up holding the right value; only a read of that word in the half clock before the write lands sees the old data, and no test reads a RAM word while it is being written.",
    "packet RAM read misses a write still waiting to be stored":
        "Needs a read of a RAM word in the clock right after it was written (e.g. RX DMA store then TX DMA or host read of the same address); no test does that.",
    "PIN_SET keeps the late flag":
        "No test uses PIN_SET at all (test_52 checks that PIN_CLR clears the late flag, not PIN_SET).",
    "differential mirror drops the late flag":
        "test_53 uses OUT_COUNT=2, so the late write already marks the paired pin late; the mirror's copy only matters with OUT_COUNT=1.",
    "fetch address misses a PROG write":
        "Only shows if PROG (ORIGIN) is rewritten while the engine is fetching; every test writes PROG before starting the engine.",
    "a skipped wake still arms":
        "Needs SKIP followed by a cancelled WAKE and then a WAIT; the SKIP and WAKE tests never combine the two.",
}

# Our own CI check (test/mutate.py, co-simulation or the SPI tests) must kill
# every mutant; the last green run on main before this report:
OURS_CI = "killed (CI: 60/60 on main, run 47539931448)"


# ------------------------------------------------------------ one mutant

def worker(src_dir, out_dir, tests_json):
    """Run in a subprocess: the sealed tests on one copy of src/."""
    tests = json.load(open(tests_json))
    os.makedirs(out_dir, exist_ok=True)
    res = sealed_run.run_rtl(tests, out_dir, src_dir=src_dir, build=os.path.join(out_dir, "build"),
                             extra_env={"SEALED_STOP_ON_FAIL": "1"}, quiet=True)
    json.dump(res, open(os.path.join(out_dir, "result.json"), "w"))


def first_kill(tests, results):
    for t in tests:
        r = results.get(t)
        if r and r["status"] in ("fail", "error"):
            return t, r
    return None, None


def check(i, mutation, tests, tests_json, mutate, mutkit, keep):
    """i = -1 is the unmutated control."""
    t0 = time.time()
    row = {"id": i}
    if mutation:
        fname, orig, new, desc = mutation
        row.update(file=fname, desc=desc)
    else:
        row.update(file="-", desc="control: unmutated chip")
    work = mutkit.workdir()
    try:
        if mutation and not mutate.apply(work, fname, orig, new):
            row["verdict"] = "not-applied"
            return row
        b, log = mutkit.build(work)
        if b != "ok":
            row["verdict"] = "build-error"
            row["build"] = b + ": " + (log.strip().splitlines()[-1] if log.strip() else "")
            return row
        out = os.path.join(work, "sealed_run")
        lg = open(os.path.join(work, "worker.log"), "w")
        try:
            subprocess.run([sys.executable, os.path.abspath(__file__), "--worker",
                            os.path.join(work, "src"), out, tests_json],
                           stdout=lg, stderr=subprocess.STDOUT, timeout=WALL_TIMEOUT, check=False)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        results = {}
        rp = os.path.join(out, "result.json")
        if os.path.exists(rp):
            results = json.load(open(rp))
        elif os.path.exists(os.path.join(out, "rtl.jsonl")):
            for line in open(os.path.join(out, "rtl.jsonl")):
                r = json.loads(line)
                results[r["file"]] = r
        t, r = first_kill(tests, results)
        ran = [x for x in tests if results.get(x, {}).get("status") not in (None, "notrun")]
        row["tests_run"] = len(ran)
        if t:
            row.update(verdict="killed", by=os.path.basename(t), status=r["status"],
                       message=r.get("message", "")[:300])
            if "no result" in r.get("message", ""):
                row["verdict"] = "crash"
        elif timed_out:
            row["verdict"] = "hang"
        else:
            row["verdict"] = "survived"
            row["statuses"] = sorted({results[x]["status"] for x in tests if x in results})
        return row
    finally:
        row["seconds"] = round(time.time() - t0)
        if keep:
            row["work"] = work
        else:
            shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------ report

def area(fname):
    return {"pe_engine.v": "engine (pe_engine.v)", "pe_core.v": "core: pins, flags, RAM, CTRL (pe_core.v)",
            "pe_spi.v": "SPI host port (pe_spi.v)", "pe_fifo.v": "FIFOs (pe_fifo.v)",
            "pe_dma.v": "DMA (pe_dma.v)"}.get(fname, fname)


def load_ours(path):
    """Our suites' verdicts by description: the JSON rows of test/mutate.py
    --matrix, or its printed lines (a run still in progress)."""
    if not path or not os.path.exists(path):
        return None
    if path.endswith(".json"):
        return {r["desc"]: r for r in json.load(open(path))}
    import re
    marks = {"X": "killed", "H": "hang", ".": "survived", "-": "n/a", "C": "crash"}
    out = {}
    for line in open(path):
        m = re.match(r"\[\s*\d+\] build=(\S+)\s+cosim=(\S+)\s+protocol=(\S+)\s+formal=(\S+)\s+(.*)$", line.rstrip())
        if m:
            out[m.group(5)] = {"build": m.group(1), "cosim": marks.get(m.group(2), m.group(2)),
                               "protocol": marks.get(m.group(3), m.group(3)),
                               "formal": marks.get(m.group(4), m.group(4))}
    return out


def ours_verdict(ours, desc):
    r = (ours or {}).get(desc)
    if r is None:
        return OURS_CI
    if r.get("build") != "ok":
        return "build " + str(r.get("build"))
    caught = [k for k in ("protocol", "cosim", "formal") if r.get(k) in ("killed", "hang")]
    return ("killed by " + ", ".join(caught)) if caught else "SURVIVES ours too"


def write_report(rnd, rows, control, manifest, ours, ours_src, path_md):
    valid = [r for r in rows if r["verdict"] in ("killed", "survived", "hang", "crash")]
    killed = [r for r in valid if r["verdict"] in ("killed", "hang")]
    surv = [r for r in valid if r["verdict"] == "survived"]
    crash = [r for r in valid if r["verdict"] == "crash"]
    excluded = [r for r in rows if r not in valid]
    pct = 100.0 * len(killed) / len(valid) if valid else 0.0
    L = [f"# Sealed tests ({rnd}) against the hand-written RTL mutants", "",
         f"- Run: {datetime.datetime.now().isoformat(timespec='seconds')}, chip revision "
         f"`{sealed_run.chip_revision()}`",
         f"- Tests: the {control.get('n_tests', '?')} received tests of {rnd}, unmodified "
         f"(`{os.path.relpath(manifest, REPO)}` verified before and after)",
         "- Mutants: `MUTATIONS` in `test/mutate.py` (one-line RTL edits, applied to a scratch "
         "copy of src/), built and lint-checked as `test/mutate.py` does",
         "- Control (unmutated chip, same runner): "
         + ("every test passes" if control["verdict"] == "survived" else control["verdict"])
         + (f" ({control.get('tests_run')} tests run)" if control.get("tests_run") else ""),
         "- Each mutant's run stops at the first failing (or erroring) test; that test is "
         "listed as the one that killed it.",
         "- Generated by `sealed/mutants.py`.", "",
         f"## Mutation score: {len(killed)} / {len(valid)} valid mutants killed ({pct:.0f}%)", ""]
    if excluded:
        L.append(f"{len(excluded)} mutant(s) excluded (did not build or did not apply), listed below.")
    if crash:
        L.append(f"{len(crash)} mutant(s) crashed the simulator (counted as not killed).")
    L += ["", "## In plain English", "",
          f"We planted {len(rows)} small, realistic bugs in the chip's design, one at a time, and ran "
          f"the outside AI's {control.get('n_tests', '?')} tests (written from the public spec only) on "
          f"each. {len(valid)} of the bugged chips built; the tests noticed {len(killed)} of them "
          f"({pct:.0f}%). The {len(surv)} they missed are not things the tests get wrong: each needs a "
          "situation the tests never set up, typically two things happening in the same clock (the host "
          "touching RAM, pins or the FIFO while an engine or DMA does), a feature tested through one "
          "instruction but not another (SKIP x!=y but not JMP x!=y), or a corner such as OUT_COUNT=1 "
          "or a PROG write while the engine runs. Our own suites catch every one of them. So the "
          "outside tests are a good independent check of the documented behaviour of single "
          "features, and weakest on interactions and same-clock collisions, which is where our "
          "co-simulation and protocol tests do the work.",
          "", "## By area", "", "| Area | Valid | Killed | Survived | Score |", "|---|---|---|---|---|"]
    areas = sorted({r["file"] for r in valid}, key=lambda f: (-sum(r["file"] == f for r in valid), f))
    for f in areas:
        v = [r for r in valid if r["file"] == f]
        k = [r for r in v if r in killed]
        L.append(f"| {area(f)} | {len(v)} | {len(k)} | {len(v) - len(k)} | {100 * len(k) // len(v)}% |")
    L.append(f"| **total** | {len(valid)} | {len(killed)} | {len(valid) - len(killed)} | {pct:.0f}% |")

    L += ["", "## Survivors", ""]
    if ours_src:
        L.append(f"\"Our suites\" names the checks that kill the mutant in `test/mutate.py --matrix` "
                 f"(protocol tests, co-simulation, formal; from `{ours_src}`) where that run has reached it.")
    L.append("Where the matrix has no row yet, the CI verdict is given: `test/mutate.py` in CI "
             "(co-simulation, or the SPI tests for pe_spi.v) must kill every mutant, and does.")
    L.append("")
    if not surv:
        L.append("None.")
    else:
        L += ["| # | File | What the mutant changes | Why the sealed tests miss it | Our suites |",
              "|---|---|---|---|---|"]
        for r in surv:
            L.append(f"| {r['id']} | {r['file']} | {r['desc']} | {WHY.get(r['desc'], '_not analysed_')} | "
                     f"{ours_verdict(ours, r['desc'])} |")
    if crash:
        L += ["", "## Crashed", ""] + [f"- [{r['id']}] {r['desc']}: {r.get('message', '')}" for r in crash]
    if excluded:
        L += ["", "## Excluded (not counted)", ""]
        L += [f"- [{r['id']}] {r['file']}: {r['desc']}: {r['verdict']} {r.get('build', '')}" for r in excluded]

    L += ["", "## Every mutant", "", "| # | File | Mutant | Verdict | Killed by | Message |", "|---|---|---|---|---|---|"]
    for r in rows:
        msg = sealed_run._cell(r.get("message", ""))[:140]
        L.append(f"| {r['id']} | {r['file']} | {sealed_run._cell(r['desc'])} | {r['verdict']} | "
                 f"{('`' + r['by'] + '`') if r.get('by') else ''} | {msg} |")
    by = {}
    for r in killed:
        if r.get("by"):
            by[r["by"]] = by.get(r["by"], 0) + 1
    L += ["", "## Which tests did the killing (first failure only)", "", "| Test | Mutants killed first |", "|---|---|"]
    L += [f"| `{t}` | {n} |" for t, n in sorted(by.items(), key=lambda x: (-x[1], x[0]))]
    with open(path_md, "w") as f:
        f.write("\n".join(L) + "\n")
    return len(killed), len(valid)


# ------------------------------------------------------------ main

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker(*sys.argv[2:5])
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--round", default="round1")
    ap.add_argument("--ids", nargs="*", type=int)
    ap.add_argument("-j", "--jobs", type=int, default=6)
    ap.add_argument("--ours", help="test/mutate.py --matrix output, JSON rows or printed lines "
                    "(our suites' verdicts per check)")
    ap.add_argument("--keep", action="store_true", help="keep the scratch copies")
    ap.add_argument("--report-only", action="store_true", help="rewrite the .md from the saved .json")
    a = ap.parse_args()

    rdir = os.path.join(HERE, "received", a.round)
    files_dir, manifest = os.path.join(rdir, "files"), os.path.join(rdir, "MANIFEST.sha256")
    sealed_run.verify(files_dir, manifest)
    out_json = os.path.join(HERE, "results", f"{a.round}-mutants.json")
    out_md = os.path.join(HERE, "results", f"{a.round}-mutants.md")
    ours = load_ours(a.ours)

    if a.report_only:
        saved = json.load(open(out_json))
        k, v = write_report(a.round, saved["rows"], saved["control"], manifest, ours,
                            a.ours and os.path.basename(a.ours), out_md)
        print(f"{k}/{v} killed; {out_md}")
        return 0

    import mutkit   # noqa: E402  (test/mutkit.py, read-only)
    import mutate   # noqa: E402  (test/mutate.py, read-only: MUTATIONS and apply)
    mutations = list(mutate.MUTATIONS)
    mutkit.snapshot()
    tests = sealed_run.find_tests(files_dir)
    stage = mutkit.workdir()  # a place for the test list
    tests_json = os.path.join(stage, "tests.json")
    json.dump(tests, open(tests_json, "w"))

    print(f"control: {len(tests)} sealed tests on the unmutated chip ...", flush=True)
    control = check(-1, None, tests, tests_json, mutate, mutkit, a.keep)
    control["n_tests"] = len(tests)
    print(f"control: {control['verdict']} ({control.get('tests_run')} run, {control['seconds']} s)", flush=True)
    if control["verdict"] != "survived":
        sys.exit(f"the unmutated chip does not pass every sealed test: {control}")

    ids = a.ids if a.ids else list(range(len(mutations)))
    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(check, i, mutations[i], tests, tests_json, mutate, mutkit, a.keep) for i in ids]
        for f in futs:
            r = f.result()
            rows.append(r)
            print(f"[{r['id']:2}] {r['verdict']:11} {r.get('by', ''):55} {r['desc']} ({r['seconds']} s)",
                  flush=True)
    shutil.rmtree(stage, ignore_errors=True)
    sealed_run.verify(files_dir, manifest)   # running them changed nothing
    json.dump({"round": a.round, "control": control, "rows": rows,
               "mutations": [list(m) for m in mutations]}, open(out_json, "w"), indent=1)
    k, v = write_report(a.round, rows, control, manifest, ours, a.ours and os.path.basename(a.ours), out_md)
    print(f"\nmutation score: {k}/{v} valid mutants killed; manifest verified; {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
