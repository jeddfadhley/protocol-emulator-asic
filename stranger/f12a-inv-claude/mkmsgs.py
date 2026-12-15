"""Write test message files (run_tx.py format) next to this script."""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))


def mk(name, msgs):
    with open(os.path.join(HERE, name), "w") as f:
        json.dump([{"msg": m, "bits": 16 * len(m)} for m in msgs], f)


mk("m_ex.json", [[513]])
mk("m_a.json", [[513], [0, 65535, 7, 12], [65535] * 4, [0], [0] * 4,
                [43690, 21845, 1, 2], [65535], [12345, 54321]])
r = random.Random(7)
for k in range(8):
    ms = [[r.choice([0, 65535, r.randrange(65536)]) for _ in range(r.randint(1, 4))]
          for _ in range(r.randint(8, 16))]
    mk(f"m_r{k}.json", ms)
mk("m_max.json", [[65535] * 4] * 16)
