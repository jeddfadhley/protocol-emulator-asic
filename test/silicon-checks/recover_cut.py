#!/usr/bin/env python3
"""For each cell timing violation whose log line was cut (scope lost) in this run, find the
same event (program, check, time, interval) with its scope in the 11 Dec list, and classify it
by that scope as claim_classify.py does.  python3 recover_cut.py OUT NETLIST OLD_LIST CORNER"""
import collections, glob, gzip, re, sys
out, netlist, old, corner = sys.argv[1:5]
inst = {}
for m in re.finditer(r"^\s*(sg13cmos5l_\w+)\s+(\S+)\s*\((.*?)\);", open(netlist).read(), re.S | re.M):
    inst[m.group(2)] = {p: n.strip() for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", m.group(3))}
k = re.compile(r"Timing violation: (\$\w+ \w+) at (\S+) \(module units\), interval=([\d.e+-]+)")
sc = re.compile(r"scope=(tb\.user_project\.\S+)")
oldsc = collections.defaultdict(set)
for line in open(old):
    prog, _, rest = line.partition(": ")
    m, s = k.search(rest), sc.search(rest)
    if m and s: oldsc[(prog,) + m.groups()].add(s.group(1))
res = collections.Counter()
for f in sorted(glob.glob(f"{out}/viol_{corner}_*.txt.gz")):
    prog = re.search(rf"viol_{corner}_(\w+)\.txt", f).group(1)
    for line in gzip.open(f, "rt"):
        if sc.search(line): continue
        m = k.search(line); key = (prog,) + m.groups()
        t = float(m.group(2))
        qs = {inst.get(s.split(".")[-1], {}).get("Q", "?") for s in oldsc.get(key, ())}
        if t < 2.0: res["power-up (time)"] += 1
        elif qs and all(re.fullmatch(r"\\?u_core\.sync1\[\d+\]", q) for q in qs): res["sync1 (scope from 11 Dec)"] += 1
        else: res[f"UNRESOLVED {key} {qs}"] += 1
print(corner, dict(res))
