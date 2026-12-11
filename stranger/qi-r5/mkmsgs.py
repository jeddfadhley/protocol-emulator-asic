"""Write test message files for run_handin.py: python3 mkmsgs.py OUTDIR [seed]"""
import json
import random
import sys


def n_of(h):
    if h < 0x20:
        return 1
    if h < 0x80:
        return 2 + (h - 0x20) // 16
    if h < 0xE0:
        return 8 + (h - 0x80) // 8
    return 20 + (h - 0xE0) // 4


out = sys.argv[1]
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
hs = [0x03, 0x00, 0x1F, 0x20, 0x2F, 0x30, 0x7F, 0x80, 0x87, 0x88, 0xDF, 0xE0, 0xE3, 0xE4, 0xFF, 0x51]
msgs = []
for h in hs:
    m = [h] + [random.randrange(256) for _ in range(n_of(h))]
    msgs.append({"msg": m, "bits": 8 * len(m)})
msgs[0]["msg"] = [0x03, 0xF6]
json.dump(msgs, open(out + "/all.json", "w"))
json.dump(msgs[:3], open(out + "/small.json", "w"))
rnd = []
for _ in range(10):
    h = random.randrange(256)
    m = [h] + [random.randrange(256) for _ in range(n_of(h))]
    rnd.append({"msg": m, "bits": 8 * len(m)})
json.dump(rnd, open(out + "/rnd.json", "w"))
