"""Write a test MSGS.json: python3 mkmsgs.py OUT.json SEED"""
import json
import random
import sys

r = random.Random(int(sys.argv[2]))
ms = [[0x00, 0xFF, 0x55, 0x41], [0], [255], [0xAA] * 32, [r.randrange(256) for _ in range(32)]]
ms += [[r.randrange(256) for _ in range(r.randint(1, 32))] for _ in range(8)]
json.dump([{"msg": m, "bits": 8 * len(m)} for m in ms], open(sys.argv[1], "w"))
