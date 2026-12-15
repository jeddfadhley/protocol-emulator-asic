"""Writes test message files: python3 mkmsgs.py OUT.json SEED [COUNT]"""
import json
import random
import sys

out, seed = sys.argv[1], int(sys.argv[2])
count = int(sys.argv[3]) if len(sys.argv) > 3 else 16
rng = random.Random(seed)
msgs = [{"addr": 5, "data": [27]}, {"addr": 0, "data": []}, {"addr": 15, "data": [255] * 15},
        {"addr": 0, "data": [0] * 15}]
while len(msgs) < count:
    n = rng.randint(0, 15)
    msgs.append({"addr": rng.randint(0, 15), "data": [rng.randint(0, 255) for _ in range(n)]})
msgs = msgs[:count]
if seed % 2:
    rng.shuffle(msgs)
json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in msgs], open(out, "w"))
