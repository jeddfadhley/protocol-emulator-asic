"""Every shipped configuration: tool verdict and oblivious.py reasons (run in sw/: PYTHONPATH=. python3 ../docs/timing-soundness-2026-12-16-oblivious-fix/verdicts.py OUT.json).
before.json is from main 148c3758, after.json from 21ffbbb6."""
import glob, json, os, sys
from pemu import timing
from pemu.oblivious import data_decisions
rows = []
for path in sorted(glob.glob("programs/*.pasm")):
    prog = timing.load_shipped(path)
    for cfg in timing.shipped_cfgs(prog.name):
        r = timing.analyse(prog, cfg)
        rows.append(dict(prog=prog.name, cfg=cfg.text(), writes=bool(r.writes_pins), flagged=bool(r.flagged),
                         complete=bool(r.complete), flags=sorted(f["line"] for f in r.flags),
                         oblivious=[t for _, t in data_decisions(prog, cfg)]))
w = [r for r in rows if r["writes"]]
q = [r for r in w if not r["flagged"]]
print(f"configs {len(rows)}, pin-driving {len(w)}, not flagged {len(q)}, oblivious pass among those {sum(not r['oblivious'] for r in q)}, oblivious pass among all pin-driving {sum(not r['oblivious'] for r in w)}")
json.dump(rows, open(sys.argv[1], "w"), indent=1)
