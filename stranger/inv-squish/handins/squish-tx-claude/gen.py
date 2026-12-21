"""Write test message files msgs1.json (edge cases) and msgs2.json, msgs3.json (random)."""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
r = random.Random(1)


def dump(name, ms):
    json.dump([{"msg": m, "bits": 8 * len(m)} for m in ms], open(os.path.join(HERE, name), "w"))


ms = [[240], [180], [0], [255], [0] * 16, [255] * 16, [0x55] * 16, [0xAA, 0x0F, 0xF0, 0x33],
      [176, 0, 255], [7], [0xF0] * 16, [0x0F] * 16, [0x80], [0x01], [0xFE], [0x7F]]
dump("msgs1.json", ms)
dump("msgs2.json", [[r.randrange(256) for _ in range(r.choice([1, 16, r.randint(1, 16)]))]
                    for _ in range(16)])
dump("msgs3.json", [[r.randrange(256) for _ in range(r.randint(1, 16))] for _ in range(8)])
