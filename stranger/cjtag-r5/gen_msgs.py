"""Write random test messages: python3 gen_msgs.py SEED OUT.json [COUNT]"""
import json
import random
import sys

seed, out = int(sys.argv[1]), sys.argv[2]
count = int(sys.argv[3]) if len(sys.argv) > 3 else 16
rng = random.Random(seed)
msgs = []
edge = [(1, 2), (1, 32), (0, 1), (0, 128), (0, 16), (0, 17), (1, 16), (0, 127)]
for i in range(count):
    if seed == 0 and i < len(edge):
        ir, n = edge[i]
    else:
        ir = rng.randint(0, 1)
        n = rng.randint(2, 32) if ir else rng.randint(1, 128)
    v = rng.choice([0, (1 << n) - 1, rng.getrandbits(n)])
    msgs.append({"msg": {"ir": ir, "len": n, "tdi": v}, "bits": n + 8})
json.dump(msgs, open(out, "w"))
