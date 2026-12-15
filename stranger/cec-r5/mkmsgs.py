"""Write a random MSGS.json for run_handin.py: python3 mkmsgs.py OUT SEED N"""
import json
import random
import sys

out, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
r = random.Random(seed)
ms = [{"src": 4, "dst": 15, "data": [0x82, 0x10, 0x00]}, {"src": 0, "dst": 5, "data": []}]
while len(ms) < n:
    s = r.randrange(16)
    d = r.choice([x for x in range(16) if x != s])
    ms.append({"src": s, "dst": d, "data": [r.randrange(256) for _ in range(r.choice([0, 1, 2, 15, r.randrange(16)]))]})
json.dump([{"msg": m, "bits": 8 + 8 * len(m["data"])} for m in ms[:n]], open(out, "w"))
