"""Print the catalogue counts, or tabulate an uncapped rule 8 replay.

    python3 stranger/sweep_report.py
    python3 stranger/sweep_report.py --replay NEW_DIRECTORY [-j 6]
    python3 stranger/sweep_report.py --rtl OFFICIAL_OUT FOLLOWUP_OUT
"""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

from collect import VERDICT
from draw import names_in

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results-sweep"
FROZEN = "3c950a61f6f411794d5595b176011df2878b259e"
MEASUREMENTS = set("counter guess_bitrate jitter numbers_and_state pwm signature timing".split())
NAMES = names_in(HERE / "sweep.txt")
BEACON = (HERE / "beacon-sweep.txt").read_text().split()[0]
PINNED_JOBS = ("apt: Judge with the pinned decoders",
               "source: Judge with sigrok-cli built at the pinned commit")


def rtl_table(official, followup, output):
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("run", "decoder", "clocks", "compared", "reads", "match", "verdict",
                     "decoded", "expected", "warnings", "trace_sha256"))
    runs = [("sweep", name, official) for name in NAMES]
    runs.append(("follow-up", "ir_rc5", followup))
    for scope, name, folder in runs:
        path = folder / f"{name}.rtl.json"
        case, = ET.parse(path.with_suffix(".xml")).findall(".//testcase")
        failure = case.find("failure")
        if scope == "sweep" and name == "ir_rc5" and not path.exists():
            # A missing result counts here only for the recorded pre-simulation import error.
            if (failure is None or failure.get("error_type") != "FileNotFoundError"
                    or float(case.attrib["sim_time_ns"]) != 0
                    or not failure.get("error_msg", "").endswith("/decoder/ir_rc5/lists.py'")):
                raise ValueError("missing ir_rc5 result without its decoder helper load error")
            writer.writerow((scope, name, "-", "-", "-", "-", "load error", "-", "-", "-", "-"))
            continue
        r = json.loads(path.read_text())
        if (r["protocol"] != name or r["level"] != "rtl" or r["sim"] != "verilator"
                or r["capped"] or r["cap"] or r["crashed"] or r["seed"] != f"{name}:{BEACON}"):
            raise ValueError(f"{path}: wrong replay inputs or incomplete scenario")
        with gzip.open(path.with_suffix(".trace.gz"), "rb") as trace:
            digest = hashlib.sha256(trace.read()).hexdigest()
        ls = r["lockstep"]
        if ls["match"] and ls["clocks_compared"] != r["clocks"]:
            raise ValueError(f"{path}: incomplete clock comparison")
        if (failure is None) != (ls["match"] and r["verdict"] == "PASS"):
            raise ValueError(f"{path}: simulator status disagrees with the result")
        writer.writerow((scope, name, r["clocks"], ls["clocks_compared"], ls["reads_compared"],
                         "yes" if ls["match"] else "no", r["verdict"], r["decoded"],
                         r["expected"], r["warnings"], digest))


def replay(scratch, jobs):
    """Keep the build and raw simulator evidence in a fresh, detached checkout."""
    scratch = scratch.resolve()
    scratch.mkdir(parents=True)
    repo = scratch / "repo.git"
    chip = scratch / "frozen"
    subprocess.run(["git", "init", "--bare", "-q", repo], check=True)
    git = ["git", "-C", repo]
    subprocess.run([*git, "fetch", "-q", "--depth=1", HERE.parent, FROZEN], check=True)
    subprocess.run([*git, "worktree", "add", "--detach", chip, FROZEN], check=True)
    shutil.copyfile(HERE / "beacon-sweep.txt", chip / "stranger/beacon-sweep.txt")
    for name in NAMES:
        shutil.copytree(HERE / name, chip / "stranger" / name)
    env = dict(os.environ, PYTHONPATH=str(chip / "sw"), PEMU_MEMINIT="zero",
               VERILATOR_RAND="0", VERILATOR_SEED="1", STRANGER_SELFTEST="-1")
    # Resolve the pinned decoder checkout once, before launching parallel runs.
    decoders = subprocess.check_output(
        [sys.executable, "-c", "from pemu.sigrok import decoders_dir; print(decoders_dir())"],
        cwd=chip, env=env, text=True).strip()
    driver = [sys.executable, chip / "test/stranger_rtl.py", "--sim", "verilator",
              "--build", scratch / "build", "-j", str(jobs)]
    official = scratch / "rtl"
    followup = scratch / "followup-rtl"
    rc = subprocess.run([*driver, "--out", official, *NAMES], cwd=chip, env=env).returncode
    if rc not in (0, 1):
        raise RuntimeError(f"sweep driver exited {rc}")
    # Only the separate follow-up gets the helper which existed in the sandbox.
    shutil.copytree(Path(decoders) / "ir_rc5", chip / "decoder/ir_rc5")
    subprocess.run([*driver, "--out", followup, "ir_rc5"], cwd=chip, env=env, check=True)
    result = scratch / "rtl-v5-final.tsv"
    with result.open("w") as f:
        rtl_table(official, followup, f)
    if result.read_bytes() != (RESULTS / result.name).read_bytes():
        raise SystemExit(f"replay differs from the published table: {result}")
    print(f"Replay matches the published table. Full logs and traces: {scratch}")


def previous_passes(report):
    return {r["protocol"] for r in report["results"]
            if r["protocol"] in report["drawn"] and r["standin_pass"]
            and all(report["ci"][r["protocol"]][job]["verdict"] == "PASS" for job in PINNED_JOBS)}


def dcf77_timing(folder):
    # Keep the "dcf77" module name available for sigrok's upstream decoder.
    attempt = runpy.run_path(str(HERE / "dcf77/attempt.py"))
    from pemu import sigrok

    samples = []
    with gzip.open(folder / "dcf77.rtl.trace.gz", "rt") as trace:
        for line in trace:
            value, length = line.split()
            samples.extend([int(value, 16)] * int(length))
    want = json.loads((folder / "dcf77.rtl.json").read_text())["want"]
    rate = attempt["SAMPLERATE"]
    annotations = sigrok.decode(attempt["DECODER"], samples, attempt["CHANNELS"], rate)
    got = sigrok.texts(annotations, attempt["ANNOTATION"])
    first_high = next(i for i, value in enumerate(samples) if value & (1 << attempt["PIN"]))
    print(f"dcf77 first pulse at {first_high / rate:.4f} s, "
          f"{len(got)} decoded, {sum(a == b for a, b in zip(got, want))}/{len(want)} in place")


def counts():
    report = json.loads((RESULTS / "results.json").read_text())
    if report["drawn"] != NAMES or report["beacon"] != BEACON:
        raise ValueError("stand-in report has different attempts or beacon")
    if sorted(r["protocol"] for r in report["results"]) != sorted(NAMES):
        raise ValueError("incomplete or duplicate stand-in results")
    standin = {r["protocol"] for r in report["results"] if r["standin_pass"]}
    exported = {r["protocol"] for r in report["results"] if r["loaded"]}
    print(f"Stand-in: {len(standin)} pass, {len(NAMES) - len(standin)} fail")
    log = (RESULTS / "sigrok-cli/sigrok-cli-private.log").read_text()
    sections = re.split(r"^=== ([ABC]):[^\n]*\n", log, flags=re.M)
    if sections[1::2] != ["A", "B", "C"]:
        raise ValueError("expected three private sigrok-cli runs")
    judges = {}
    for label, body in zip(sections[1::2], sections[2::2]):
        rows = VERDICT.findall(body)
        if len(rows) != len(exported) or {n for n, _, _ in rows} != exported:
            raise ValueError(f"{label}: incomplete or duplicate private verdicts")
        judges[label] = {n for n, _, verdict in rows if verdict == "PASS"}
        print(f"{label}: {len(judges[label])} pass, {len(rows)-len(judges[label])} fail, "
              f"{len(NAMES)-len(rows)} unjudged")
    private = standin & judges["B"] & judges["C"]
    # Test 2's completed public CI report is in the frozen tree. The sweep
    # forked before those verdicts were recorded on main.
    test2 = json.loads(subprocess.check_output(
        ["git", "show", f"{FROZEN}:stranger/results2/results.json"], cwd=HERE))
    shipped_row = next(s for s in (HERE / "SWEEP.md").read_text().splitlines()
                       if s.startswith("| already shipped by PEMU,"))
    shipped = set(shipped_row.split("|")[-2].strip().split(", "))
    test1 = json.loads((HERE / "results/results.json").read_text())
    previous = shipped | previous_passes(test1) | previous_passes(test2)
    catalogue = shipped | set(test1["drawn"]) | set(test2["drawn"]) | set(NAMES) | {"z80", "ir_irmp"}
    print("Public replay pending")
    print("Counting rule | sweep | protocols | measurements | all protocols | catalogue")
    for label, withheld in [("Withhold all five", {"jitter", "pjdl", "st7735", "cjtag", "qi"}),
                            ("Withhold jitter", {"jitter"}), ("Private judges", set())]:
        passed = private - withheld
        protocols = passed - MEASUREMENTS
        print(f"{label} | {len(passed)}/{len(NAMES)} | {len(protocols)} | "
              f"{len(passed & MEASUREMENTS)} | {len(previous | protocols)} | "
              f"{len(previous | passed)}/{len(catalogue)}")

    with (RESULTS / "rtl-v5-final.tsv").open() as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r["run"] == "sweep"]
    if [r["decoder"] for r in rows] != NAMES:
        raise ValueError("frozen RTL table has different attempts")
    ran = [r for r in rows if r["verdict"] != "load error"]
    print(f"Frozen RTL: {sum(r['match'] == 'yes' for r in ran)}/{len(ran)} match, "
          f"{sum(int(r['compared']) for r in ran):,} clocks, "
          f"{sum(int(r['reads']) for r in ran):,} compared host reads, "
          f"{sum(r['verdict'] == 'PASS' for r in ran)}/{len(ran)} decoder passes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rtl", nargs=2, type=Path, metavar=("OFFICIAL", "FOLLOWUP"))
    mode.add_argument("--replay", type=Path, metavar="NEW_DIRECTORY")
    mode.add_argument("--dcf77", type=Path, metavar="RTL_DIRECTORY", help="decode the DCF77 pin trace")
    parser.add_argument("-j", type=int, default=6)
    args = parser.parse_args()
    if args.rtl:
        rtl_table(*args.rtl, sys.stdout)
    elif args.replay:
        replay(args.replay, args.j)
    elif args.dcf77:
        dcf77_timing(args.dcf77)
    else:
        counts()
