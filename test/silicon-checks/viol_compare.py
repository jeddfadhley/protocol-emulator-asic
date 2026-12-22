#!/usr/bin/env python3
"""Compare a claim run's cell timing violations with the 11 Dec run's lists
(test/gl-claim-results/timing-checks/<corner>.txt), event for event:
(program, check, time, interval, limit, cell-model line). Scope is compared where
both lines kept it; a line cut by interleaved log output keeps its time and limits.

  python3 viol_compare.py OUT_DIR OLD_LIST CORNER
"""
import collections, glob, gzip, re, sys
out, old, corner = sys.argv[1:4]
key = re.compile(r"Timing violation: (\$\w+ \w+) at (\S+) \(module units\), interval=([\d.e+-]+) limit?=?([\d.e+-]*)")
scope = re.compile(r"scope=(tb\.user_project\.\S+)")
def ev(prog, line):
    m = key.search(line)
    if not m:
        return None
    s = scope.search(line)
    return (prog,) + m.groups(), (s.group(1) if s else None)
new, old_ = collections.Counter(), collections.Counter()
nsc, osc = {}, {}
for f in sorted(glob.glob(f"{out}/viol_{corner}_*.txt.gz")):
    prog = re.search(rf"viol_{corner}_(\w+)\.txt", f).group(1)
    for line in gzip.open(f, "rt"):
        e = ev(prog, line)
        if e is None:
            print("UNPARSED NEW", line.strip()[:120]); continue
        new[e[0]] += 1
        if e[1]: nsc.setdefault(e[0], set()).add(e[1])
for line in open(old):
    prog, _, rest = line.partition(": ")
    e = ev(prog, rest)
    if e is None:
        print("UNPARSED OLD", line.strip()[:120]); continue
    old_[e[0]] += 1
    if e[1]: osc.setdefault(e[0], set()).add(e[1])
only_new, only_old = new - old_, old_ - new
# a cut line loses its scope, so one run may know fewer scopes for a key: only a real
# disagreement (neither set inside the other) counts
scope_diff = [k for k in nsc if k in osc and not (nsc[k] <= osc[k] or osc[k] <= nsc[k])]
print(f"{corner}: {sum(new.values())} events now, {sum(old_.values())} on 11 Dec; "
      f"only now: {sum(only_new.values())}, only 11 Dec: {sum(only_old.values())}, scope differs: {len(scope_diff)}")
for k in list(only_new)[:10]: print("  only now:", k)
for k in list(only_old)[:10]: print("  only 11 Dec:", k)
sys.exit(1 if (only_new or only_old or scope_diff) else 0)
