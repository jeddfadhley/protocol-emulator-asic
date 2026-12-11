"""Write a test MSGS.json for run_handin.py: python3 make_msgs.py OUT.json [seed]"""
import json
import random
import sys

out = sys.argv[1]
r = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 5)
ms = [{"id": 0xF824, "channel": 1, "rolling": 0x5A, "flags": 8, "data": [3, 2, 1, 0, 4, 5, 0]}]
for n in [1, 12, 4, 8, 3, 11, 2]:
    ms.append({"id": r.randrange(65536), "channel": r.randrange(16), "rolling": r.randrange(256),
               "flags": r.randrange(16), "data": [r.randrange(16) for _ in range(n)]})
ms.append({"id": 0xFFFF, "channel": 15, "rolling": 255, "flags": 15, "data": [15] * 12})
ms.append({"id": 0, "channel": 0, "rolling": 0, "flags": 0, "data": [0]})
json.dump([{"msg": m, "bits": 32 + 4 * len(m["data"])} for m in ms], open(out, "w"))
