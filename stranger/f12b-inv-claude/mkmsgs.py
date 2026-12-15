"""Write test message files: python3 stranger/f12b/mkmsgs.py OUT.json [seed|fixed]"""
import json
import random
import sys

out, mode = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "fixed"
if mode == "fixed":
    msgs = [[2748, 5], [0], [4095] * 8, [1, 2, 3, 4, 5, 6, 7, 8], [4095], [0, 0, 0],
            [2048, 1, 1365, 2730, 3000], [0] * 8, [4095, 0, 4095, 0, 4095, 0, 4095]]
else:
    rng = random.Random(int(mode))
    msgs = []
    for _ in range(rng.randint(8, 16)):
        c = rng.randint(1, 8)
        msgs.append([rng.choice([0, 4095, rng.randrange(4096)]) for _ in range(c)])
json.dump([{"msg": m, "bits": 12 * len(m)} for m in msgs], open(out, "w"))
