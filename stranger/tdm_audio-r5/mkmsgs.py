"""Write a random MSGS.json for run_handin.py: python3 mkmsgs.py OUT.json SEED"""
import json
import random
import sys

r = random.Random(int(sys.argv[2]))


def frame():
    return [r.randint(-32768, 32767) for _ in range(16)]


msgs = [[[0, -1, 32767, -32768, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]]]
for _ in range(10):
    msgs.append([frame() for _ in range(r.randint(1, 6))])
msgs.append([[-32768] * 16, [32767] * 16, [0] * 16, [-1] * 16, [0x5555] * 16, [-0x5556] * 16])
json.dump([{"msg": m, "bits": 256 * len(m)} for m in msgs], open(sys.argv[1], "w"))
