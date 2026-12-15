"""Write test message files for run_tx.py into .tmp/ (m1: fixed edge cases,
m2..m9: random sets of 8-16 messages of 1-16 bytes)."""
import json
import os
import random

os.makedirs(".tmp", exist_ok=True)


def mk(ms):
    return [{"msg": m, "bits": 8 * len(m)} for m in ms]


json.dump(mk([[60, 167], [0], [255] * 16, [15, 240, 1, 128, 127], [0] * 16, [165],
              [0xA5, 0x4B], list(range(16)), [255]]), open(".tmp/m1.json", "w"))
for s in range(2, 10):
    r = random.Random(s)
    ms = [[r.randrange(256) for _ in range(r.randint(1, 16))] for _ in range(r.randint(8, 16))]
    json.dump(mk(ms), open(f".tmp/m{s}.json", "w"))
