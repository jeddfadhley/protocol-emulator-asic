#!/usr/bin/env python3
"""Classify the cell timing violations and SRAM timing messages of the claim runs
(PREREG.md, 2a): a cell violation is allowed only in the two classes docs/gl-claim.md
names (power-up: before 2 ns; the input synchroniser's first stage u_core.sync1).
Every SRAM timing violation is a failure. Each simulation must load the 4 SRAM shells.

  python3 claim_classify.py OUT_DIR NETLIST CORNER
Writes OUT_DIR/classify_<corner>.md and prints it; exit 1 on any problem.
"""
import collections
import glob
import gzip
import re
import sys

out, netlist, corner = sys.argv[1], sys.argv[2], sys.argv[3]
inst = {}
for m in re.finditer(r"^\s*(sg13cmos5l_\w+)\s+(\S+)\s*\((.*?)\);", open(netlist).read(), re.S | re.M):
    pins = {p: n.strip() for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", m.group(3))}
    inst[m.group(2)] = pins
vre = re.compile(r"Timing violation: (\$\w+(?: \w+)?) at (\S+) .*scope=(\S+)")
lines, bad = [], []
cls, kinds = collections.Counter(), collections.Counter()
for f in sorted(glob.glob(f"{out}/viol_{corner}_*.txt.gz")):
    job = re.search(rf"viol_{corner}_(\w+)\.txt", f).group(1)
    for line in gzip.open(f, "rt"):
        m = vre.search(line)
        if not m:
            # a line cut by interleaved cocotb output (its scope is lost): it can only be
            # allowed by its time (power-up); anything else stays a failure
            t = re.search(r"Timing violation: (\$\w+(?: \w+)?) at (\S+) ", line)
            if t and float(t.group(2)) < 2.0:
                kinds[t.group(1)] += 1
                cls["power-up (before 2 ns), line cut by other log output"] += 1
            else:
                bad.append(f"{job}: unparsed `{line.strip()[:160]}`")
            continue
        kind, t, scope = m.group(1), float(m.group(2)), m.group(3)
        kinds[kind] += 1
        q = inst.get(scope.split(".")[-1], {}).get("Q", "?")
        if t < 2.0:
            cls["power-up (before 2 ns)"] += 1
        elif re.fullmatch(r"\\?u_core\.sync1\[\d+\]", q):
            cls["input synchroniser first stage u_core.sync1"] += 1
        else:
            bad.append(f"{job}: {kind} t={t} {scope} Q={q}")
nsram, loaded = 0, {}
for f in sorted(glob.glob(f"{out}/sram_{corner}_*.txt")):
    job = re.search(rf"sram_{corner}_(\w+)\.txt", f).group(1)
    txt = open(f).read().splitlines()
    loaded[job] = sum("SRAM timing loaded" in s for s in txt)
    v = [s for s in txt if "SRAM timing violation" in s]
    nsram += len(v)
    bad += [f"{job}: {s.strip()[:200]}" for s in v[:20]]
    if loaded[job] != 4:
        bad.append(f"{job}: {loaded[job]} SRAM shells loaded (need 4)")
lines.append(f"### Corner {corner}: timing checks")
lines.append(f"- simulations with the 4 timed SRAM shells loaded: {sum(1 for v in loaded.values() if v == 4)} of {len(loaded)}")
lines.append(f"- SRAM timing violations: {nsram}")
lines.append(f"- cell timing violations: {sum(kinds.values())} (" + ", ".join(f"{k}: {v}" for k, v in kinds.most_common()) + ")")
for k, v in cls.most_common():
    lines.append(f"  - allowed, {k}: {v}")
for b in bad[:40]:
    lines.append(f"  - NOT ALLOWED: {b}")
lines.append("**verdict: " + ("FAIL" if bad else "ok") + "**")
open(f"{out}/classify_{corner}.md", "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if bad else 0)
