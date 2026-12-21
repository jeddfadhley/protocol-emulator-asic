"""Own test: the shortest byte times (all-zero data, fastest rate) against the
slow host, over many phases.  python3 fifo_sweep.py SLOW SEED"""
import random
import sys

import check as C

slow, seed = int(sys.argv[1]), int(sys.argv[2])
rng = random.Random(seed)
ms = [{"tag": 0, "data": [0] * 14} for _ in range(16)]
edges, total = C.play([C.frame_wires(C.digits_of(m), [0, 0]) for m in ms], rng, 0.97, "rand",
                      lambda: rng.randint(1000, 2500), 1)
s = C.samples_of(edges, total)
assert C.decode(s) == ms
ok, got, rep, rule, peak = C.judge(s, ms, slow)
print("ok" if ok and not rep["problems"] and not rule.uses else "FAIL", f"slow={slow} seed={seed}",
      f"peak {peak.level} full {peak.full} clocks, reads {rep['reads']}/{rep['read_limit']}")
