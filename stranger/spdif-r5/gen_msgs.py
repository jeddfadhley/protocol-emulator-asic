"""Random test messages in run_handin.py's MSGS.json format.
    python3 stranger/spdif/gen_msgs.py SEED OUT.json [N_MSGS] [MIN MAX frames]"""
import json
import random
import sys

seed, out = int(sys.argv[1]), sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
lo, hi = (int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (1, 40)
rng = random.Random(seed)
items = []
specials = [0, 0xFFFFFF, 0x7FFFFF, 0x800000, 1, 0xAAAAAA, 0x555555]
for _ in range(n):
    k = rng.randint(lo, hi)
    fr = [[rng.choice(specials) if rng.random() < 0.2 else rng.randrange(1 << 24) for _ in range(2)]
          for _ in range(k)]
    m = {"validity": rng.randint(0, 1), "frames": fr}
    items.append({"msg": m, "bits": 48 * k + 1})
json.dump(items, open(out, "w"))
print(sum(len(i["msg"]["frames"]) for i in items), "frames")
