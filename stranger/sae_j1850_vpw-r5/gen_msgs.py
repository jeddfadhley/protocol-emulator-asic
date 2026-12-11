"""Write a test MSGS.json: python3 gen_msgs.py OUT.json SEED COUNT"""
import json
import random
import sys

r = random.Random(int(sys.argv[2]))
msgs = [[0x68, 0x6A, 0xF1, 0x09, 0x02], [0, 0, 0, 0], [255] * 11,
        [0xAA, 0x55, 0xFF, 0x00, 0x01, 0x80, 0x7F, 0xFE, 0x33, 0xCC, 0x5A]]
msgs += [[r.randrange(256) for _ in range(r.randint(4, 11))] for _ in range(int(sys.argv[3]))]
json.dump([{"msg": m, "bits": 8 * len(m)} for m in msgs], open(sys.argv[1], "w"))
