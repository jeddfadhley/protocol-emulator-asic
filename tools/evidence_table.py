#!/usr/bin/env python3
"""Render one evidence-inputs artifact offline. Exit 1 for incomplete or failed checks.

    gh run download RUN_ID -n evidence-inputs -D inputs
    python3 tools/evidence_table.py inputs --sha SUBMITTED_FULL_SHA -o EVIDENCE.md

Use an empty directory for each download. The evidence workflow packages the
original result files from its own run, its immutable checkout receipt, and the
GitHub API responses for the run and the same-SHA physical verification jobs.
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


class Unavailable(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Unavailable(message)


def read_json(path):
    return json.loads(path.read_text())


def junit(path, predicate=None):
    cases = list(ET.parse(path).iter("testcase"))
    if predicate:
        cases = [case for case in cases if predicate(case)]
    require(cases, "no matching test cases")
    failed = sum(any(case.find(tag) is not None for tag in ("failure", "error")) for case in cases)
    skipped = sum(case.find("skipped") is not None for case in cases)
    passed = len(cases) - failed - skipped
    return f"{passed}/{len(cases)} passed, {failed} failed, {skipped} skipped", passed > 0 and failed == 0


def mutations(base, campaign):
    expected = read_json(base / "expected.json")[campaign]
    rows = read_json(base / f"{campaign}.json")
    ids = [row["id"] for row in rows]
    require(expected > 0 and sorted(ids) == list(range(expected)),
            f"incomplete campaign ({len(ids)}/{expected} rows) or duplicate IDs")
    built = [r for r in rows if r["build"] == "ok"]
    checks = ("cosim", "protocol", "formal") if campaign == "matrix" else ("cosim", "subset", "full", "formal")
    killed = sum(any(r.get(k) in ("killed", "hang") for k in checks) for r in built)
    return (f"{killed}/{len(built)} built mutants caught, {len(built)-killed} survived, "
            f"{expected-len(built)} build errors/skips"), bool(built)


def ci_mutations(root):
    killed = total = 0
    for i in range(10):
        log = (root / f"ci-mutations-{i}/ci-mutations.txt").read_text()
        summary = re.search(r"^(\d+)/(\d+) mutations killed\b", log, re.M)
        require(summary, f"shard {i} has no final count")
        k, n = map(int, summary.groups())
        require(0 <= k <= n, f"invalid count in shard {i}")
        total += n
        killed += k
    return f"{killed}/{total} killed", killed == total and total > 0


def lockstep(root, label, shards=20):
    seeds = random = clocks = passed = 0
    missing = []
    start = end = None
    for i in range(shards):
        base = root / f"lockstep-{label}-{i}"
        try:
            meta = dict(line.split("=", 1) for line in (base / f"shard_{i}.txt").read_text().splitlines())
            first, count, cycles = (int(meta[k]) for k in ("first", "seeds", "cycles"))
            require(count > 0 and cycles > 0 and (end is None or end == first), "invalid seed range")
            cases = [c for c in ET.parse(base / f"results_{i}.xml").iter("testcase")
                     if c.get("name") == "test_lockstep_random"]
            require(len(cases) == 1 and not any(cases[0].find(tag) is not None for tag in
                                                ("skipped", "error", "failure")), "random test did not pass")
            nclocks = int(float(cases[0].attrib["sim_time_ns"]) // 20)
            require(nclocks >= count * cycles, "short simulation")
        except (OSError, ValueError, KeyError, ET.ParseError):
            missing.append(str(i))
            end = None
            continue
        if start is None:
            start = first
        end = first + count
        passed += 1
        seeds += count
        random += count * cycles
        clocks += nclocks
    result = (f"{passed}/{shards} shards passed, {seeds:,} seeds, {random:,} random clocks, "
              f"{clocks:,} clocks including bring-up")
    if missing:
        return f"{result} on passing shards (missing/failed: {', '.join(missing)})", False
    return f"{result} (seeds {start}–{end-1})", True


def stranger(base, group):
    expected = {}
    for line in (base / "expected.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            g, proto, level, verdict = line.split()[:4]
            if g == group and level == "rtl":
                expected[proto] = verdict
    require(expected, "no published attempts in group")
    failures, problems = [], []
    passed = matched = 0
    for proto, expected_verdict in expected.items():
        path = base / group / f"{proto}.rtl.json"
        if not path.is_file():
            problems.append(f"{proto} missing")
            continue
        record = read_json(path)
        require(record["protocol"] == proto and record["level"] == "rtl", "attempt identity mismatch")
        verdict = record["verdict"]
        require(verdict in ("PASS", "FAIL"), "unknown verdict")
        if verdict == "PASS":
            passed += 1
        else:
            failures.append(proto)
        match = record["lockstep"]["match"] is True
        matched += match
        if verdict != expected_verdict or not match or record.get("capped") or record.get("crashed"):
            problems.append(f"{proto} differs from published verdict, full trace or model")
    result = f"{passed}/{len(expected)} decoder PASS, {matched}/{len(expected)} match the model"
    if failures:
        result += ", FAIL: " + ", ".join(failures)
    if problems:
        result += ", " + ", ".join(problems)
    return result, not problems


def sigrok(path, strangers, report_only=False):
    log = path.read_text()
    summary = re.search(r"^(\d+)/(\d+) decoder runs identical\b", log, re.M)
    require(summary, "judge summary missing")
    passed, total = map(int, summary.groups())
    ok = passed == total and total > 0
    result = f"{passed}/{total} decoder runs identical"
    if strangers:
        verdicts = re.search(r"^Stranger verdicts \(PASS needs both judges\): (.+)$", log, re.M)
        require(verdicts, "stranger verdicts missing")
        outcomes = re.findall(r": (PASS|FAIL)\b", verdicts[1])
        require(outcomes, "empty stranger verdicts")
        result += f", {outcomes.count('PASS')}/{len(outcomes)} passed both judges"
        ok = ok and "FAIL" not in outcomes
    return result, total > 0 and (report_only or ok)


def reproduce(path):
    summary = path.read_text()
    require(summary.startswith("PEMU reproduce (full)\n"), "full run summary missing")
    require("Write-up claims" in summary and re.search(r"^Total time ", summary, re.M), "truncated summary")
    results = re.findall(r"^(.+?) {2,}(PASS|FAIL|SKIP) +", summary.split("Write-up claims")[0], re.M)
    require(results, "no stage results")
    passed = sum(status == "PASS" for _, status in results)
    other = [f"{name.strip()} {status}" for name, status in results if status != "PASS"]
    discrepancies = len(re.findall(r"^  NOT reproduced +", summary, re.M))
    return ", ".join([f"{passed}/{len(results)} stages passed", *other,
                      f"{discrepancies} write-up claims differ"]), passed == len(results)


FORMAL = ("run.sh", "ni_run.sh", "ni_sanity.sh", "ni_pad.sh (P, UART, lemmas)", "ni_pad.sh (C)",
          "ni_pad_sanity.sh", "mac_run.sh", "manchester_spec.sh", "speed_equiv.sh", "prog/run.sh",
          "prog/sanity.sh", "superopt/run.sh")


def step_result(jobs, name):
    hits = [s["conclusion"] for j in jobs for s in j.get("steps", []) if s["name"] == name]
    require(len(hits) == 1, f"expected one step, found {len(hits)}")
    return hits[0], hits[0] == "success"


def cell(value):
    return str(value).replace("\n", " ").replace("|", "\\|")


class Report:
    def __init__(self, sha):
        self.sha = sha
        self.complete = True
        self.lines = [f"# Evidence for `{sha}`", "",
                      "| Claim | Number | Workflow run URL | Commit SHA | Date (UTC) |",
                      "|---|---|---|---|---|"]

    def row(self, claim, result, source):
        value, ok = result
        self.complete &= ok
        link, date = "—", "—"
        if source is not None:
            url = source["html_url"]
            if source.get("run_attempt"):
                url += f"/attempts/{source['run_attempt']}"
            link, date = f"[run {source['id']}]({url})", source["created_at"]
        self.lines.append(f"| {cell(claim)} | {cell(value)} | {link} | `{self.sha}` | {date} |")

    def check(self, source, label, fn, *args):
        try:
            value = fn(*args)
        except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as exc:
            reason = f"missing {Path(exc.filename).name}" if isinstance(exc, FileNotFoundError) else str(exc)
            value = f"UNAVAILABLE — {reason}", False
        self.row(label, value, source)


def layout(report, root, run):
    source = None
    names = ("gds", "precheck", "gl_test")
    try:
        gds = read_json(root / "gds.json")
        require(gds is not None, "no gds.yaml run at this SHA")
        require(gds["head_sha"] == report.sha and gds["path"] == ".github/workflows/gds.yaml"
                and gds["repository"]["full_name"] == run["repository"]["full_name"],
                "GDS workflow, repository or commit mismatch")
        source = gds
        jobs = read_json(root / "gds-jobs.json")
        for job in jobs:
            require(job["run_id"] == gds["id"] and job["head_sha"] == report.sha, "GDS job mismatch")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        for name in names:
            report.row(f"Physical verification / {name}", (f"UNAVAILABLE — {exc}", False), source)
        return
    for name in names:
        outcomes = [j["conclusion"] or j["status"] for j in jobs if j["name"] == name]
        value = outcomes[0] if len(outcomes) == 1 else "UNAVAILABLE — job missing or ambiguous"
        report.row(f"Physical verification / {name}", (value, value == "success"), source)


def render(root, sha):
    report = Report(sha)
    run = read_json(root / "run.json")
    receipt = read_json(root / "evidence-target/target.json")
    require(receipt["sha"] == sha, "submitted SHA differs from target receipt")
    require(receipt["run_id"] == run["id"] and receipt["repository"] == run["repository"]["full_name"]
            and receipt["head_sha"] == run["head_sha"],
            "target receipt belongs to a different workflow run")
    require(run["path"] == ".github/workflows/evidence.yaml" and run["event"] == "workflow_dispatch",
            "unexpected source workflow")
    def check(label, fn, *args):
        report.check(run, label, fn, *args)

    for sim in ("icarus", "verilator"):
        for bench in ("chip", "core"):
            check(f"RTL / {sim} / {bench}", junit, root / f"vl-{sim}/{bench}_{sim}.xml")
    model = root / "model-tests/model.xml"
    check("Model, assembler and firmware (pytest, includes recipes when present)", junit, model)
    check("Programming recipes (model)", junit, model,
          lambda c: "test_recipes" in c.get("classname", "").split("."))
    for mode, targets in (("random", ("cosim", "chip")), ("x", ("chip",))):
        base = root / f"meminit-{mode}"
        label = f"meminit {mode}"
        if mode == "random":
            seed_file = base / "seed.txt"
            seed = seed_file.read_text().strip() if seed_file.is_file() else "unknown"
            label += f" (seed {seed})"
            if not seed.isdecimal():
                report.row("Random power-up seed", ("UNAVAILABLE", False), run)
        for bench in targets:
            check(f"Icarus / {label} / {bench}", junit, base / f"results_meminit_{bench}.xml")
        if mode == "random":
            check(f"Model / {label}", junit, base / "model.xml")

    def step(name):
        jobs = read_json(root / "jobs.json")
        require(all(j["run_id"] == run["id"] and j["head_sha"] == run["head_sha"] for j in jobs),
                "jobs came from another workflow run")
        return step_result(jobs, name)

    check("Icarus / Verilator outcome and clock equivalence", step, "Same outcome and same clock count for every test")
    check("Hand-written mutations / CI", ci_mutations, root)
    for campaign in ("matrix", "auto"):
        check(f"Mutations / {campaign}", mutations, root / "mutation-results/merged", campaign)
    for script in FORMAL:
        name = f"formal/{script}"
        check(name, step, name)
    check("Long RTL/model lockstep", lockstep, root, sha)
    for group in ("test1", "test2", "v5run"):
        check(f"Stranger RTL / {group}", stranger, root / "stranger-verdicts", group)
    for judge in ("apt", "source"):
        for suite in ("independent", "stranger"):
            check(f"sigrok-cli / {judge}, pinned decoders / {suite}", sigrok,
                  root / f"sigrok-{judge}-judging/{suite}.txt", suite == "stranger")
    for suite in ("independent", "stranger"):
        check(f"sigrok-cli / Ubuntu decoders (report only) / {suite}", sigrok,
              root / f"sigrok-apt-judging/ubuntu-{suite}.txt", suite == "stranger", True)
    check("Full dev-container reproduction", reproduce, root / "reproduce-logs/summary.txt")
    layout(report, root, run)

    def producers():
        states = read_json(root / "producers.json")
        names = ("suite", "mutation", "pads", "proofs", "lockstep", "stranger", "reproduce")
        failures = [f"{k} {states.get(k, 'missing')}" for k in names if states.get(k) != "success"]
        return ", ".join([f"{len(names)-len(failures)}/{len(names)} workflows/jobs succeeded", *failures]), not failures

    check("Evidence producers", producers)
    report.lines += ["", f"Dispatch workflow commit: `{run['head_sha']}`. Dates are workflow creation times."]
    report.lines.append(f"The speed-equivalence reference RTL is `{receipt['speed_gold']}`. "
                        f"The v5run stranger attempts come from `{receipt['stranger_fixture']}`.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--sha", required=True, help="expected full submitted SHA")
    parser.add_argument("-o", "--output", type=Path, default=Path("EVIDENCE.md"))
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.sha):
        parser.error("--sha must be a full Git commit SHA")
    try:
        report = render(args.inputs, args.sha)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report = Report(args.sha)
        report.row("Evidence provenance", (f"UNAVAILABLE — {exc}", False), None)
    args.output.write_text("\n".join(report.lines) + "\n")
    return 0 if report.complete else 1


if __name__ == "__main__":
    sys.exit(main())
