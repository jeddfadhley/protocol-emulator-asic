"""Which invariant groups does each program need? Induction step only, at k = 6,
with all groups and with each group left out in turn. A diagnosis, not a verdict.

    cd formal && python3 niall2/ablate.py OUT prog [prog ...]"""
import os, re, subprocess, sys
ALL = "pop,idle,cfg,unused,annul,pc".split(",")
out, progs = sys.argv[1], sys.argv[2:]
for p in progs:
    row = []
    for leave in [None] + ALL:
        g = ",".join(x for x in ALL if x != leave)
        r = subprocess.run([sys.executable, "niall2/cti.py", p, "--gen", "gen2", "--out", os.path.join(out, leave or "all"), "-k", "6"],
                           env=dict(os.environ, NIALL2_SET=g), capture_output=True, text=True).stdout
        st = re.search(r"k=6: (\w+)", r)
        f = re.search(r"failed: (.*)", r)
        row.append(f"{'all' if leave is None else 'no ' + leave}: {st.group(1) if st else '?'}" + (f" {f.group(1)}" if st and st.group(1) == "FAILED" else ""))
    print(p, "|", " | ".join(row), flush=True)
