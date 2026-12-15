"""Judge every stranger attempt and tabulate the results.

    python3 stranger/collect.py                    # every stranger/*/attempt.py
    python3 stranger/collect.py ir_rc5 cec ...     # or just these
    python3 stranger/collect.py --ci <run-id>      # also read the real
                                                   # sigrok-cli verdicts of that
                                                   # sigrok.yaml run (gh run view)
    python3 stranger/collect.py --test 2 [--ci <run-id>]
                                                   # stranger test 2: the ten of
                                                   # draw2.txt, seeded by
                                                   # beacon2.txt, into results2/
    python3 stranger/collect.py --test 4 [--ci <run-id>]
                                                   # round 3 (ROUND3.md): round3.txt,
                                                   # seeded by beacon-round3.txt,
                                                   # into results-round3/
    python3 stranger/collect.py --test 5 [--ci <run-id>]
                                                   # round 4 (ROUND4.md): round4.txt,
                                                   # attempts in <decoder>-r4/, seeded
                                                   # by beacon-round4.txt, into
                                                   # results-round4/
    python3 stranger/collect.py --test 3 [--ci <run-id>]
                                                   # the catalogue sweep (SWEEP.md):
                                                   # sweep.txt, seeded by
                                                   # beacon-sweep.txt, into results-sweep/
Options: --out DIR (default stranger/results, or stranger/results2 with
--test 2), --timeout SECONDS per attempt (default 3600).

Each attempt runs through stranger/judge.py (the same judge() call, in its
own process, with a timeout), so the verdict here is the judge's. On top of
the judge it records:
  - the messages expected, how many the decoder showed in order, and the
    warning/error annotations;
  - the size of every program the attempt loads into PEMU (instructions,
    per load) and of every .pasm file in the attempt's directory;
  - with --ci, each sigrok-cli judge's verdict and any annotation
    difference from the stand-in, from the workflow's log.
If stranger/beacon.txt holds the drawn randomness, it also redraws the 10
protocols (draw.py) and lists drawn protocols that have no attempt.

Writes OUT/results.md (a table for stranger/README.md and the write-up),
OUT/results.json (everything) and OUT/<protocol>.log (the judge's output).
The "judges" column is mechanical; the published grade (pass with host
help, partial, does not fit, and the reason) is set by hand from the
attempt's NOTES.md and the transcript, as rule 6 says.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIP = {"results", "__pycache__"}


def attempts():
    return sorted(os.path.basename(os.path.dirname(p))
                  for p in glob.glob(os.path.join(HERE, "*", "attempt.py"))
                  if os.path.basename(os.path.dirname(p)) not in SKIP)


def beacon_draw(test=1):
    """(randomness, drawn protocols, problem) from stranger/beacon.txt (test 1)
    or stranger/beacon2.txt (test 2: the pool minus drawn1.txt)."""
    name = {1: "beacon.txt", 2: "beacon2.txt", 3: "beacon-sweep.txt",
            4: "beacon-round3.txt", 5: "beacon-round4.txt"}[test]
    path = os.path.join(HERE, name)
    if not os.path.exists(path):
        return None, [], f"no stranger/{name}: the judge seeds with 'dry-run'"
    words = open(path).read().split()
    rnd = words[0] if words else ""
    if not re.fullmatch(r"[0-9a-f]{64}", rnd):
        return rnd, [], (f"stranger/{name} starts with {rnd!r}, not 64 lowercase hex "
                         "digits: the judge would seed with that word")
    sys.path.insert(0, HERE)
    if test in (3, 4, 5):                  # the sweep, rounds 3, 4: no draw, every name listed
        import judge
        names = (judge.sweep_names() if test == 3 else judge.round3_names() if test == 4
                 else [n + judge.ROUND4_SUFFIX for n in judge.round4_names()])
        wrong = [p for p in names if judge.beacon_for(p) != rnd]
        if wrong:
            return rnd, names, f"the judge would not seed {', '.join(wrong)} with {name}"
        return rnd, names, None
    import draw
    if test == 1:
        return rnd, draw.draw(rnd, draw.pool()), None
    drawn = draw.draw(rnd, draw.pool(draw.names_in(os.path.join(HERE, "drawn1.txt"))))
    import judge
    wrong = [p for p in drawn if judge.beacon_for(p) != rnd]
    if wrong:
        return rnd, drawn, (f"draw2.txt does not list {', '.join(wrong)}: the judge would not "
                            "seed them with beacon2.txt")
    return rnd, drawn, None


# ----- one attempt, in a child process -----

def one(proto, out_json):
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(ROOT, "sw"))
    import judge as J
    from pemu import host, hostapi

    loads = []
    real = host.load_writes

    def load_writes(engine, program, origin=0):
        loads.append({"engine": engine, "origin": origin, "instructions": len(program),
                      "name": getattr(program, "name", None)})
        return real(engine, program, origin)

    host.load_writes = hostapi.load_writes = load_writes
    with tempfile.TemporaryDirectory() as tmp:
        exp = J.Export(tmp)
        ok = J.judge(proto, exp)
    entry = exp[0] if exp else {}
    res = {"protocol": proto, "standin_pass": bool(ok), "loaded": bool(exp),
           "loads": loads}
    if exp:
        ann = entry["annotation"]
        got = [r[4] for r in entry["standin"] if r[3] == ann]
        bad = [r for r in entry["standin"]
               if "warn" in r[3].lower() or "error" in r[3].lower()]
        want = entry["want"]
        k = 0                                   # expected texts shown, in order
        for t in got:
            if k < len(want) and t == want[k]:
                k += 1
        res.update({"decoder": entry["P"].split(":")[0], "sigrok_cli_P": entry["P"],
                    "annotation": ann, "clocks": entry["samples"],
                    "samplerate": entry["samplerate_given"], "want": want, "got": got,
                    "in_order": k, "problems": bad,
                    "crashed": len(want) == 1 and want[0].startswith(f"<{proto}: scenario raised")})
    with open(out_json, "w") as f:
        json.dump(res, f, indent=1)


def pasm_sizes(proto):
    sys.path.insert(0, os.path.join(ROOT, "sw"))
    from pemu.asm import assemble_file
    out = {}
    for p in sorted(glob.glob(os.path.join(HERE, proto, "**", "*.pasm"), recursive=True)):
        try:
            out[os.path.relpath(p, os.path.join(HERE, proto))] = len(assemble_file(p))
        except Exception as e:                  # noqa: BLE001  (reported, not fatal)
            out[os.path.relpath(p, os.path.join(HERE, proto))] = f"does not assemble: {e}"
    return out


def run_one(proto, outdir, timeout):
    log = os.path.join(outdir, f"{proto}.log")
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "r.json")
        try:
            p = subprocess.run([sys.executable, os.path.abspath(__file__), "--one", proto, js],
                               capture_output=True, text=True, timeout=timeout, cwd=ROOT)
            text, rc = p.stdout + p.stderr, p.returncode
        except subprocess.TimeoutExpired as e:
            text, rc = (e.stdout or b"").decode(errors="replace") + \
                f"\n(timed out after {timeout} s)\n", "timeout"
        with open(log, "w") as f:
            f.write(text)
        if os.path.exists(js):
            res = json.load(open(js))
        else:
            res = {"protocol": proto, "standin_pass": False, "loaded": False, "loads": [],
                   "error": f"judge did not finish (exit {rc}); see {proto}.log"}
    res["verdict_line"] = next((ln for ln in text.splitlines()
                                if ln.startswith(f"{proto}: ")), "")
    res["pasm"] = pasm_sizes(proto)
    res["notes"] = os.path.exists(os.path.join(HERE, proto, "NOTES.md"))
    return res


# ----- the real sigrok-cli verdicts from a sigrok.yaml run -----

VERDICT = re.compile(r"\*\*(\S+)\*\* \(stranger verdict\): stand-in (PASS|FAIL), "
                     r"sigrok-cli (PASS|FAIL)")
DIFFERS = re.compile(r"\*\*(\S+)\*\* differs: (.*)")


def ci_verdicts(run_id):
    """{protocol: {judge: {"verdict", "differs"}}} from `gh run view --log`.
    A judge is a (job, step) of sigrok.yaml that ran compare on the stranger
    manifest."""
    log = subprocess.run(["gh", "run", "view", str(run_id), "--log"], capture_output=True,
                         text=True, check=True, cwd=ROOT).stdout
    out, diffs = {}, []
    for line in log.splitlines():
        parts = line.split("\t", 2)
        if len(parts) < 3:
            continue
        job, step, rest = parts
        judge = f"{job}: {step}"
        m = VERDICT.search(rest)
        if m:
            out.setdefault(m.group(1), {}).setdefault(judge, {})["verdict"] = m.group(3)
        m = DIFFERS.search(rest)
        if m:
            diffs.append((m.group(1), judge, m.group(2)))
    # the same step also compares the independent checks: keep only the
    # differences of attempts that got a stranger verdict from that judge
    for name, judge, text in diffs:
        if judge in out.get(name, {}):
            out[name][judge]["differs"] = text
    return out


# ----- the table -----

def judges_cell(r, ci):
    std = "PASS" if r["standin_pass"] else "FAIL"
    if ci is None:
        return f"stand-in {std}; sigrok-cli not read"
    mine = ci.get(r["protocol"])
    if not mine:
        return f"stand-in {std}; **not in the sigrok-cli run**"
    cells = [f"stand-in {std}"]
    for judge, v in sorted(mine.items()):
        job = judge.split(":")[0]
        short = ("Ubuntu decoders (report only)" if "report only" in judge else
                 {"apt": "Ubuntu sigrok-cli", "source": "sigrok-cli 0.7.2"}.get(job, judge))
        cells.append(f"{short} {v.get('verdict', '?')}" + (" (anns differ)" if "differs" in v else ""))
    return "; ".join(cells)


def table(results, ci, missing, beacon_problem, rnd):
    lines = []
    if beacon_problem:
        lines += [f"> **Not the real run:** {beacon_problem}.", ""]
    elif rnd:
        lines += [f"Seeded with the drand randomness `{rnd}`.", ""]
    lines += ["| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | "
              ".pasm (instructions) | clocks | NOTES.md |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        if not r.get("loaded"):
            lines.append(f"| `{r['protocol']}` | FAIL: {r.get('error') or 'attempt.py does not load'}"
                         " | - | - | - | - | - | - | " + ("yes" if r["notes"] else "no") + " |")
            continue
        shown = f"{r['in_order']}/{len(r['want'])}" if not r["crashed"] else "attempt raised"
        loads = ", ".join(str(x["instructions"]) for x in r["loads"]) or "-"
        pasm = ", ".join(f"{k}: {v}" for k, v in r["pasm"].items()) or "-"
        lines.append(f"| `{r['protocol']}` | {judges_cell(r, ci)} | {shown} | "
                     f"{len(r['got']) - r['in_order']} | {len(r['problems'])} | "
                     f"{loads} | {pasm} | {r['clocks']} | {'yes' if r['notes'] else 'no'} |")
    for m in missing:
        lines.append(f"| `{m}` | no attempt.py | - | - | - | - | - | - | - |")
    lines += ["", "*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); "
              "the Ubuntu-decoders run is report only. *messages shown*: expected texts "
              "the stand-in's decoder showed, in order; *other texts*: the other texts "
              "of that class it showed. The grade and its reason are "
              "set by hand from NOTES.md and the transcript."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("protocols", nargs="*")
    ap.add_argument("--test", type=int, choices=[1, 2, 3, 4, 5], default=1,
                    help="1, 2: stranger tests 1 and 2; 3: the catalogue sweep; 4: round 3; "
                         "5: round 4")
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--ci", metavar="RUN_ID")
    a = ap.parse_args(argv)
    a.out = a.out or os.path.join(HERE, {1: "results", 2: "results2", 3: "results-sweep",
                                          4: "results-round3", 5: "results-round4"}[a.test])
    rnd, drawn, beacon_problem = beacon_draw(a.test)
    if beacon_problem:
        print("warning:", beacon_problem, file=sys.stderr)
    if a.test in (2, 3, 4, 5) and not a.protocols:
        protos = [p for p in drawn if os.path.exists(os.path.join(HERE, p, "attempt.py"))]
    else:
        protos = a.protocols or attempts()
    os.makedirs(a.out, exist_ok=True)
    results = []
    for p in protos:
        r = run_one(p, a.out, a.timeout)
        print(r["verdict_line"] or f"{p}: FAIL ({r.get('error')})")
        results.append(r)
    missing = [d for d in drawn if d not in protos] if not a.protocols else []
    extra = [p for p in protos if drawn and p not in drawn and p != "example_uart"]
    ci = ci_verdicts(a.ci) if a.ci else None
    summary = {"beacon": rnd, "beacon_problem": beacon_problem, "drawn": drawn,
               "missing": missing, "not_drawn": extra, "ci_run": a.ci, "ci": ci,
               "results": results}
    with open(os.path.join(a.out, "results.json"), "w") as f:
        json.dump(summary, f, indent=1)
    md = table(results, ci, missing, beacon_problem, rnd)
    if extra:
        md += f"\nAttempts for protocols that were not drawn: {', '.join(extra)}.\n"
    with open(os.path.join(a.out, "results.md"), "w") as f:
        f.write(md)
    print(md)
    # nonzero if a drawn protocol has no attempt or a judge could not run
    return 1 if missing or any("error" in r for r in results) else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        one(sys.argv[2], sys.argv[3])
    else:
        sys.exit(main())
