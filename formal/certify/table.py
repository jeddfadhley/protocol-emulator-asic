"""Markdown table of a certify run's JSON results (formal/certify/RULES-2026-12-16.md).

    python3 formal/certify/table.py DIR        # DIR holds <job>.json, controls/, controls/forced/
"""
import glob
import json
import os
import sys


def rows(d):
    out = []
    for p in sorted(glob.glob(os.path.join(d, "*.json"))):
        r = json.load(open(p))
        if "verdict" in r:
            out.append(r)
    return out


def fmt(r):
    k = r.get("k") if r.get("verdict") == "PASS" else "-"
    drop = len(r.get("dropped_helpers") or [])
    return (f"| `{r['program']}` | {r['tool_cfg']} | **{'CERTIFIED' if r['certified'] else 'NOT CERTIFIED'}** | "
            f"{r['verdict']} | {k} | {drop} | {r.get('cover', '-')} | {r.get('solver_seconds', '-')} |")


def main(d):
    acc = rows(d)
    ctl = rows(os.path.join(d, "controls")) + rows(os.path.join(d, "controls", "forced"))
    head = ("| Program | Tool configuration | Result | Verdict | k (half clocks) | Helpers dropped | Cover | Solver s |\n"
            "|---|---|---|---|---:|---:|---|---:|")
    n = sum(r["certified"] for r in acc)
    print(f"**{n} of {len(acc)} accepted (program, configuration) pairs certified.**\n")
    bad = [r for r in acc if not r["certified"]]
    if bad:
        print("Not certified:\n")
        for r in bad:
            print(f"- `{r['program']}`: {r['verdict']}: {r.get('why', '')}")
        print()
    print(head)
    for r in acc:
        print(fmt(r))
    print("\nControls:\n")
    print("| Control | Forced | Verdict | Why |\n|---|---|---|---|")
    for r in ctl:
        forced = r.get("tool") != "accepted" and r["verdict"] != "NOT ACCEPTED"
        print(f"| `{r['program']}` | {'yes' if forced else 'no'} | "
              f"{r['verdict']} | {r.get('why', '')[:160]} |")


if __name__ == "__main__":
    main(sys.argv[1])
