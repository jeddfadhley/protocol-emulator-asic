"""Make a MSGS.json for run_handin.py: python3 gen_msgs.py SEED COUNT OUT.json"""
import json
import random
import sys

rng = random.Random(int(sys.argv[1]))
out = [("IR", 2, 0), ("IR", 2, 3), ("IR", 64, 2**64 - 1), ("DR", 1, 0), ("DR", 1, 1),
       ("DR", 256, 2**256 - 1), ("DR", 16, 0xA5A5), ("DR", 17, 0x1ABCD), ("IR", 6, 9),
       ("DR", 32, 0xDEADBEEF), ("IR", 15, 0x5555), ("DR", 255, rng.getrandbits(255)),
       ("IR", 64, rng.getrandbits(64)), ("DR", 256, rng.getrandbits(256))]
for _ in range(int(sys.argv[2])):
    r = rng.choice(["IR", "DR"])
    n = rng.randint(2, 64) if r == "IR" else rng.randint(1, 256)
    out.append((r, n, rng.getrandbits(n)))
if int(sys.argv[1]) % 2:
    rng.shuffle(out)
json.dump([{"msg": {"reg": r, "bits": n, "tdi": v}, "bits": n + 10} for r, n, v in out],
          open(sys.argv[3], "w"))
