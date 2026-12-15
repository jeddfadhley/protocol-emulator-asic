"""Write a test MSGS.json: python3 stranger/lfast/genmsgs.py OUT.json [seed] [count]"""
import json
import random
import sys

r = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
count = int(sys.argv[3]) if len(sys.argv) > 3 else 40
L = [1, 4, 8, 12, 16, 32, 36, 64]
msgs = [{"ch": 5, "cts": 1, "data": [0, 255, 18, 52]}]
for i in range(count):
    n = L[i % 8] if i < 16 else r.choice(L)
    d = [r.randrange(256) for _ in range(n)]
    if i == 3:
        d = [255] * n
    if i == 4:
        d = [0] * n
    if i == 5:
        d = [0xFF] * n
    if i == 6:
        d = [0x55] * n
    msgs.append({"ch": r.randrange(8), "cts": r.randrange(2), "data": d})
json.dump([{"msg": m, "bits": 8 * len(m["data"]) + 4} for m in msgs], open(sys.argv[1], "w"))
