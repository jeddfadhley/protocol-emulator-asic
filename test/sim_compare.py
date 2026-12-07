# SPDX-License-Identifier: Apache-2.0
"""Compare two cocotb runs of the same tests on different simulators.

    python test/sim_compare.py A_results.xml A.log B_results.xml B.log [--md]

Every test must have the same outcome (pass / fail / skip) and the same
simulated time, which (the clock is fixed) means the same number of clocks.
The coverage lines the co-simulation logs (counts of opcodes, stalls, DMA
moves, ...) must match too. Prints a table (Markdown with --md) and exits 1
on any difference.
"""

import re
import sys
import xml.etree.ElementTree as ET


def outcomes(xml_path):
    res = {}
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            out = "FAIL"
        elif tc.find("skipped") is not None:
            out = "skip"
        else:
            out = "pass"
        res[tc.get("name")] = (out, round(float(tc.get("sim_time_ns", 0)), 1), float(tc.get("time", 0)))
    return res


def coverage_lines(log_path):
    """The co-simulation's coverage summaries, timestamps and paths removed."""
    lines = []
    for line in open(log_path, errors="replace"):
        m = re.search(r"((?:\d+ seeds x \d+ cycles, |directed |feature )coverage: .*)", line)
        if m:
            lines.append(m.group(1).strip())
    return lines


def main(argv):
    md = "--md" in argv
    a_xml, a_log, b_xml, b_log = [x for x in argv if x != "--md"][:4]
    a, b = outcomes(a_xml), outcomes(b_xml)
    diffs = 0
    if md:
        print("| test | Icarus | Verilator | clocks (20 ns) | Icarus s | Verilator s | speedup |")
        print("|---|---|---|---:|---:|---:|---:|")
    ta = tb = 0.0
    for name in sorted(set(a) | set(b)):
        oa, sa, wa = a.get(name, ("missing", 0, 0))
        ob, sb, wb = b.get(name, ("missing", 0, 0))
        same = oa == ob and sa == sb
        diffs += not same
        ta += wa
        tb += wb
        clocks = f"{int(sa // 20):,}" if sa == sb else f"**{int(sa // 20):,} vs {int(sb // 20):,}**"
        mark = "" if same else " **DIFF**"
        sp = f"{wa / wb:.1f}x" if wb else "-"
        if md:
            print(f"| {name}{mark} | {oa} | {ob} | {clocks} | {wa:.1f} | {wb:.1f} | {sp} |")
        elif not same:
            print(f"DIFF {name}: {oa} {sa} ns vs {ob} {sb} ns")
    ca, cb = coverage_lines(a_log), coverage_lines(b_log)
    if ca != cb:
        diffs += 1
        print(f"\nDIFF coverage lines:\n  A: {ca}\n  B: {cb}")
    n = len(set(a) | set(b))
    same_n = n - sum(1 for k in set(a) | set(b) if a.get(k, (0, 0))[:2] != b.get(k, (0, 0))[:2])
    sp = f"{ta / tb:.1f}x" if tb else "-"
    print(f"\n**{same_n}/{n} tests: same outcome and same clock count; "
          f"{len(ca)} coverage line(s) {'identical' if ca == cb else 'DIFFERENT'}. "
          f"Test wall time {ta:.0f} s vs {tb:.0f} s ({sp}).**")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
